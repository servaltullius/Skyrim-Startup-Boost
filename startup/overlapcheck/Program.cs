using Mutagen.Bethesda;
using Mutagen.Bethesda.Plugins;
using Mutagen.Bethesda.Plugins.Analysis;
using System.Diagnostics;
using System.Text.Json;
using System.Buffers.Binary;
using System.Security.Cryptography;

#if RECORD_VIEW
if (args.SequenceEqual(["--self-test"])) {
    Projection.Tests();
    return;
}
var view=new Projection();
#endif
var timer=Stopwatch.StartNew();
var inputs=JsonSerializer.Deserialize<string[]>(Console.In.ReadToEnd()) ?? throw new InvalidDataException();
if(inputs.Length==0) throw new InvalidDataException("no inputs");
var keys=new Dictionary<FormKey, Seen>();
var labels=new Dictionary<string, Bucket>();
var counts=new Bucket();
var files=new HashSet<ModKey>();
using var fingerprint=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
long bytes=0,headers=0,groups=0,physical=0,unmapped=0,tagShifts=0,duplicatesInFile=0;
int index=0;
foreach(var name in inputs) {
    index++;
    var path=ModPath.FromPath(name);
    if(!files.Add(path.ModKey))throw new InvalidDataException("duplicate plugin");
    using var guard=new FileStream(name,FileMode.Open,FileAccess.Read,FileShare.Read);
    if(guard.Length<42 || guard.Length>int.MaxValue)throw new InvalidDataException("plugin length");
    var data=File.ReadAllBytes(name);
    bytes+=data.LongLength;
    fingerprint.AppendData(SHA256.HashData(data));
    if(!data.AsSpan(0,4).SequenceEqual("TES4"u8))throw new InvalidDataException("plugin header");
    int local=0;
    var bounds=new Stack<int>();
    bounds.Push(data.Length);
    for(int pos=0;pos<data.Length;) {
        while(pos==bounds.Peek())bounds.Pop();
        if(bounds.Peek()-pos<24)throw new InvalidDataException("short header");
        int len=BinaryPrimitives.ReadInt32LittleEndian(data.AsSpan(pos+4));
        if(len<0||len>bounds.Peek()-pos)throw new InvalidDataException("bad length");
        if(data.AsSpan(pos,4).SequenceEqual("GRUP"u8)){
            if(len<24)throw new InvalidDataException("short GRUP");
            bounds.Push(pos+len);
            pos+=24;
            groups++;
            continue;
        }
        if(len>bounds.Peek()-pos-24)throw new InvalidDataException("short data");
        if(pos==0)headers+=24L+len;
        else local++;
        pos+=24+len;
    }
    physical+=local;
    var markers=RecordLocator.GetLocations(path,GameRelease.SkyrimSE,null).ListedRecords.Values;
    int seen=0;
    long last=-1;
    foreach(var marker in markers) {
        var offset=checked((int)marker.Location.Min);
        var size=checked((int)(marker.Location.Max-marker.Location.Min+1));
        if(offset<=last || offset==0 || size<24 || offset>data.Length-size ||
           BinaryPrimitives.ReadInt32LittleEndian(data.AsSpan(offset+4))!=size-24)
            throw new InvalidDataException("mismatched record span");
        last=marker.Location.Max;
        seen++;
        var label=marker.Record.ToString();
        if(!labels.TryGetValue(label,out var stats))labels.Add(label,stats=new Bucket());
        bool compressed=(BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(offset+8))&0x40000)!=0;
        if(compressed&&size<29)throw new InvalidDataException("compressed payload");
        var raw=compressed?checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(offset+24))):size-24;
        var next=new Seen(index,label,size,raw,compressed);
        counts.Add(next);
        stats.Add(next);
        if(marker.FormKey.IsNull){unmapped++;continue;}
#if RECORD_VIEW
        if(label=="REFR")view.Observe(marker.FormKey,index,data,offset,size);
#endif
        if(keys.TryGetValue(marker.FormKey,out var previous)){
            if(previous.File==index)duplicatesInFile++;
            if(previous.Kind!=label)tagShifts++;
            counts.Earlier(previous);
            labels[previous.Kind].Earlier(previous);
        }
        keys[marker.FormKey]=next;
    }
    if(local!=seen)throw new InvalidDataException($"input {index} has {local} headers and {seen} markers");
}
if(physical!=counts.Records || counts.Records-keys.Count-unmapped!=counts.Superseded ||
   headers+24L*groups+counts.Bytes!=bytes)throw new InvalidDataException("cross-check failed");
Console.WriteLine(JsonSerializer.Serialize(new {
#if RECORD_VIEW
    projection=view.Report(tagShifts,duplicatesInFile,unmapped),
#endif
    version=typeof(RecordLocator).Assembly.GetName().Version?.ToString(),plugins=files.Count,
    bytes,headers,groups,physical,unmapped,tagShifts,duplicatesInFile,distinct=keys.Count,counts,
    digest=Convert.ToHexString(fingerprint.GetHashAndReset()),seconds=timer.Elapsed.TotalSeconds,
    byType=labels.OrderByDescending(q=>q.Value.EarlierBytes).ThenBy(q=>q.Key,StringComparer.Ordinal)
               .ToDictionary(q=>q.Key,q=>q.Value)
}));
record struct Seen(int File,string Kind,int Bytes,int Raw,bool Compressed);
class Bucket{
    public long Records {get;private set;}
    public long Bytes {get;private set;}
    public long UnpackedPayload {get;private set;}
    public long Compressed {get;private set;}
    public long Superseded {get;private set;}
    public long EarlierBytes {get;private set;}
    public long EarlierPayload {get;private set;}
    public long EarlierCompressed {get;private set;}
    public void Add(Seen r){
        Records++; Bytes+=r.Bytes; UnpackedPayload+=r.Raw;
        if(r.Compressed)Compressed++;
    }
    public void Earlier(Seen r){
        Superseded++; EarlierBytes+=r.Bytes; EarlierPayload+=r.Raw;
        if(r.Compressed)EarlierCompressed++;
    }
}
