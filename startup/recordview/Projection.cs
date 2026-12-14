using System.Buffers.Binary;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using Mutagen.Bethesda.Plugins;

// Offline comparison of immutable fields only. Never construct game objects, resolve
// runtime addresses, or apply plugin edits here. A repeated FormKey rejects the whole chain.
sealed class Projection
{
    // The embedded form remains in its source file's namespace. Keep the source
    // ordinal and offset; neither the raw form nor offset is a live game handle.
    readonly record struct Cursor(int Source, int Offset, int Length);
    [StructLayout(LayoutKind.Sequential)]
    readonly record struct Value(int Source, int Offset, uint Own, uint Base, uint HasScale,
        uint Scale, uint A, uint B, uint C, uint D, uint E, uint F);
    readonly Dictionary<FormKey,int> first=new();
    readonly List<Cursor> list=[];
    readonly Dictionary<int,byte[]> sources=new();
    long samples, repeatedKeys, chainMembers, plainLayout, zeroFlags, plainScaled;

    static uint Word(ReadOnlySpan<byte> s,int start) =>
        BinaryPrimitives.ReadUInt32LittleEndian(s.Slice(start,4));

    // A deliberately narrow walker for NAME, optional XSCL and DATA only.
    // Any other field, size, order, record flag or missing identifier is outside the test.
    static bool Decode(ReadOnlySpan<byte> raw, Cursor cursor, out Value v, bool checkFlags=true) {
        v=default;
        if(raw.Length is not (64 or 74) || !raw[..4].SequenceEqual("REFR"u8) ||
           Word(raw,4)!=raw.Length-24 || (checkFlags && Word(raw,8)!=0) ||
           Word(raw,12)==0 || cursor.Length!=raw.Length)return false;
        var rest=raw[24..];
        uint target=0, scale=0;
        bool hasScale=false;
        int phase=0;
        while(!rest.IsEmpty) {
            if(rest.Length<6)return false;
            var tag=rest[..4];
            int count=BinaryPrimitives.ReadUInt16LittleEndian(rest[4..]);
            rest=rest[6..];
            if(count>rest.Length)return false;
            var field=rest[..count];
            rest=rest[count..];
            if(phase==0 && tag.SequenceEqual("NAME"u8) && count==4) {
                target=Word(field,0);
                if(target==0)return false;
                phase=1;
            } else if(phase==1 && tag.SequenceEqual("XSCL"u8) && count==4) {
                scale=Word(field,0);
                hasScale=true;
                phase=2;
            } else if(phase is 1 or 2 && tag.SequenceEqual("DATA"u8) && count==24 && rest.IsEmpty) {
                v=new(cursor.Source,cursor.Offset,Word(raw,12),target,hasScale?1u:0u,scale,
                   Word(field,0),Word(field,4),Word(field,8),Word(field,12),Word(field,16),Word(field,20));
                return true;
            } else return false;
        }
        return false;
    }

    // A second, direct reconstruction at fixed offsets checks every emitted field.
    static bool RoundTrip(ReadOnlySpan<byte> raw, Cursor cursor, Value v) {
        if(v.Source!=cursor.Source || v.Offset!=cursor.Offset ||
           v.HasScale>1 || raw.Length!=64+v.HasScale*10 ||
           Word(raw,12)!=v.Own || Word(raw,30)!=v.Base)return false;
        if(v.HasScale==1 ? Word(raw,40)!=v.Scale : v.Scale!=0)return false;
        var tail=raw[^24..];
        Span<uint> fields=stackalloc uint[]{v.A,v.B,v.C,v.D,v.E,v.F};
        return MemoryMarshal.AsBytes(fields).SequenceEqual(tail);
    }

    public void Observe(FormKey key,int index,byte[] data,int offset,int size) {
        samples++;
        var row=new Cursor(index,offset,size);
        var s=data.AsSpan(offset,size);
        if(Word(s,8)==0)zeroFlags++;
        bool eligible=Decode(s,row,out var item,false);
        if(eligible) {
            plainLayout++;
            if(item.HasScale!=0)plainScaled++;
        }
        if(first.TryGetValue(key,out int previous)) {
            if(previous!=-2) {
                repeatedKeys++;
                chainMembers++;
                if(previous>=0)list[previous]=default;
                first[key]=-2;
            }
            chainMembers++;
            return;
        }
        if(eligible && Word(s,8)==0) {
            if(!RoundTrip(s,row,item)) throw new InvalidDataException("field round trip");
            sources.TryAdd(index,data);
            first.Add(key,list.Count);
            list.Add(row);
        } else first.Add(key,-1);
    }

    static double Milli(long t)=>Stopwatch.GetElapsedTime(t).TotalMilliseconds;

    static ulong Fold(ulong x, in Value v) {
        unchecked {
            ulong a=(uint)v.Source+(ulong)(uint)v.Offset+v.Own+v.Base+v.HasScale+v.Scale;
            ulong b=v.A+(ulong)v.B+v.C+v.D+v.E+v.F;
            return (x*0x100000001b3UL) ^ (a+(b<<11));
        }
    }

    static ulong Live(Cursor[] rows,byte[][] map) {
        ulong acc=0;
        foreach(ref readonly var q in rows.AsSpan()) {
            if(!Decode(map[q.Source].AsSpan(q.Offset,q.Length),q,out var v))
                throw new InvalidDataException("projection changed");
            acc=Fold(acc,v);
        }
        return acc;
    }

    static ulong Flat(Value[] rows) {
        ulong acc=0;
        foreach(ref readonly var q in rows.AsSpan())acc=Fold(acc,q);
        return acc;
    }

    public object Report(long shifts,long duplicates,long unmapped) {
        if(!BitConverter.IsLittleEndian || shifts!=0 || duplicates!=0 || unmapped!=0 ||
           samples-first.Count!=chainMembers-repeatedKeys)throw new InvalidDataException("unsupported keys");
        var rows=list.Where(x=>x.Length!=0).ToArray();
        if(rows.Length==0)throw new InvalidDataException("no eligible data");
        var map=new byte[sources.Keys.Max()+1][];
        foreach(var pair in sources)map[pair.Key]=pair.Value;
        var compiled=new Value[rows.Length];
        long t=Stopwatch.GetTimestamp();
        for(int i=0;i<rows.Length;i++){
            var q=rows[i];
            if(!Decode(map[q.Source].AsSpan(q.Offset,q.Length),q,out compiled[i]))
                throw new InvalidDataException("coverage");
        }
        double compileMs=Milli(t);
        int scaled=0;
        for(int i=0;i<rows.Length;i++) {
            var q=rows[i];
            if(!RoundTrip(map[q.Source].AsSpan(q.Offset,q.Length),q,compiled[i]))
                throw new InvalidDataException("field mismatch");
            if(compiled[i].HasScale!=0)scaled++;
        }
        ulong expected=Live(rows,map);
        if(Flat(compiled)!=expected)throw new InvalidDataException("checksum");
        var expectedDigest=SHA256.HashData(MemoryMarshal.AsBytes(compiled.AsSpan()));
        var timing=new List<object>();
        for(int round=0;round<10;round++) {
            double parseMs=0,flatMs=0;
            for(int j=0;j<2;j++) {
                var direct=(round+j)%2==0;
                long start=Stopwatch.GetTimestamp();
                ulong value=direct?Live(rows,map):Flat(compiled);
                double ms=Milli(start);
                if(value!=expected)throw new InvalidDataException("result mismatch");
                if(direct)parseMs=ms;else flatMs=ms;
            }
            long timer=Stopwatch.GetTimestamp();
            var digest=SHA256.HashData(MemoryMarshal.AsBytes(compiled.AsSpan()));
            double shaMs=Milli(timer);
            if(!digest.SequenceEqual(expectedDigest))throw new InvalidDataException("data changed");
            timing.Add(new {parseMs,flatMs,shaMs});
        }
        return new { samples,distinct=first.Count,repeatedKeys,chainMembers,plainLayout,plainScaled,
            zeroFlags, eligible=rows.Length,scaled, fallback=samples-rows.Length,verified=rows.Length,
            sources=sources.Count,bytes=MemoryMarshal.AsBytes(compiled.AsSpan()).Length,
            compileMs,digest=Convert.ToHexString(expectedDigest),timing };
    }

    public static void Tests(){
        static byte[] Fixture(bool scaled) {
            var f=new byte[scaled?74:64];
            "REFR"u8.CopyTo(f);
            f[4]=(byte)(f.Length-24);
            f[12]=42;
            "NAME"u8.CopyTo(f.AsSpan(24)); f[28]=4; f[30]=17;
            if(scaled) {
                "XSCL"u8.CopyTo(f.AsSpan(34)); f[38]=4;
                f[42]=128; f[43]=63;
            }
            int pos=f.Length-30;
            "DATA"u8.CopyTo(f.AsSpan(pos)); f[pos+4]=24;
            for(int i=pos+6;i<f.Length;i++)f[i]=(byte)(i%23);
            return f;
        }
        foreach(bool scaled in new[]{false,true}){
            var f=Fixture(scaled);
            var cursor=new Cursor(3,99,f.Length);
            if(!Decode(f,cursor,out var v) || !RoundTrip(f,cursor,v) ||
                (v.HasScale==1)!=scaled || v.Own!=42 || v.Base!=17) throw new InvalidDataException("fixture");
            foreach(int pos in new[]{0,4,8,24,28,34,38,f.Length-30,f.Length-26}){
                var bad=(byte[])f.Clone();
                bad[pos]^=0x7f;
                if(Decode(bad,cursor,out _))throw new InvalidDataException("accepted damaged layout");
            }
            for(int n=0;n<f.Length;n++)
                if(Decode(f.AsSpan(0,n),new(3,99,n),out _))throw new InvalidDataException("partial record");
            f[^1]^=1;
            if(RoundTrip(f,cursor,v))throw new InvalidDataException("undetected payload change");
        }
        var view=new Projection();
        var key=new FormKey(ModKey.FromNameAndExtension("demo.esm"),42);
        var src=Fixture(false);
        view.Observe(key,1,src,0,src.Length);
        var flag=Fixture(true);flag[8]=1;
        view.Observe(key,2,flag,0,flag.Length);
        view.Observe(key,3,src,0,src.Length);
        if(view.list.Any(x=>x.Length!=0) || view.repeatedKeys!=1 || view.chainMembers!=3)
            throw new InvalidDataException("did not remove complete chain");
        Console.WriteLine("OK: fixed layouts, lengths, tags, flags, input changes, three-source override");
    }
}
