// Installer for the Full archive. C# 5, .NET Framework 4.8, no network access.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

public static class SetupIO {
    public static bool Korean = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName=="ko" ||
                                CultureInfo.CurrentCulture.TwoLetterISOLanguageName=="ko";
    public static string T(string ko,string en) { return Korean?ko:en; }
    internal static readonly UTF8Encoding Utf = new UTF8Encoding(false,true);
    internal static void Need(bool condition,string text) { if(!condition) throw new IOException(text); }
    internal static string Digest(byte[] data) {
        using(var hash=SHA256.Create()) return BitConverter.ToString(hash.ComputeHash(data)).Replace("-","");
    }
    internal static string FileHash(string path) { Safe(path); return Boost.Hash(path); }
    internal static string Leaf(string s) {
        Need(!String.IsNullOrEmpty(s) && s==s.Trim() && !s.EndsWith(".") &&
             s.IndexOfAny(Path.GetInvalidFileNameChars())<0 && Path.GetFileName(s)==s &&
             !Regex.IsMatch(s,@"^(con|aux|prn|nul|com[0-9]|lpt[0-9])(\.|$)",RegexOptions.IgnoreCase),
             T("이름을 확인할 수 없습니다. MO2에서 폴더를 확인하세요.","Invalid folder name. Check the MO2 folders."));
        return s;
    }
    internal static bool Same(string a,string b) { return String.Equals(a,b,StringComparison.OrdinalIgnoreCase); }
    internal static bool Exists(string p) {
        try {
            if ((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)
                throw new IOException(T("연결 폴더·파일은 변경하지 않습니다. ","Linked folders or files are unsupported. ")+Path.GetFileName(p));
            return true;
        } catch(FileNotFoundException){return false;} catch(DirectoryNotFoundException){return false;}
    }
    internal static string Safe(string path) {
        Need(!String.IsNullOrWhiteSpace(path) && Regex.IsMatch(path,@"^[a-zA-Z]:[\\/]") &&
             path.IndexOf(':',2)<0 && !path.Contains("\0") &&
             new DriveInfo(Path.GetPathRoot(path)).DriveType==DriveType.Fixed,
             T("로컬 디스크의 절대 경로가 필요합니다.","Select an absolute path on a local disk."));
        string full=Path.GetFullPath(path).TrimEnd('\\');
        Need(full.Length>3 && full.Length<248, T("경로가 너무 길거나 드라이브 루트입니다.","Path too long or at drive root."));
        for(string p=full;p!=null;p=Path.GetDirectoryName(p)) Exists(p);
        return full;
    }
    internal static string Read(string file) {
        Safe(file);
        Need(new FileInfo(file).Length<=16777216,T("설정 파일이 너무 큽니다.","Unexpected configuration size."));
        return Utf.GetString(File.ReadAllBytes(file));
    }
    internal static void Write(string file,byte[] data) {
        Safe(file);
        using(var output=new FileStream(file,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
            output.Write(data,0,data.Length);
            output.Flush(true);
        }
        Need(Boost.Hash(file)==Digest(data),"Write verification failed: "+Path.GetFileName(file));
    }
    internal static string Decode(string value) {
        if(value.Length>=2 && value[0]=='"' && value.EndsWith("\"")) value=value.Substring(1,value.Length-2);
        bool bytes=value.StartsWith("@ByteArray(") && value.EndsWith(")");
        if(bytes) value=value.Substring(11,value.Length-12);
        var data=new List<byte>();
        var s=new StringBuilder();
        for(int i=0;i<value.Length;i++) {
            char c=value[i];
            if(c=='\\' && i+1<value.Length) {
                char next=value[i+1];
                if(next=='x') {
                    int cp=0,count=0;
                    while(i+2+count<value.Length && count<(bytes?2:4) && Uri.IsHexDigit(value[i+2+count]))
                        cp=cp*16+Convert.ToInt32(value[i+2+count++].ToString(),16);
                    Need(count>0,"Invalid Qt escape");
                    i+=count+1;
                    if(bytes) {data.Add((byte)cp);continue;}
                    c=(char)cp;
                } else if(next=='\\' || next=='"') {c=next;i++;}
                else throw new IOException(T("MO2 경로 인코딩을 확인하세요.","Unrecognized MO2 path encoding."));
            }
            if(bytes) data.AddRange(Utf.GetBytes(c.ToString())); else s.Append(c);
        }
        return bytes?Utf.GetString(data.ToArray()):s.ToString();
    }
}

// Read the same instance directories as MO2. Never change ModOrganizer.ini or selected_profile.
public sealed class Instance {
    public string Ini,Root,Mods,Profiles,Overwrite,Game,Selected,Exe,IniHash;
    public string[] Names;
    public override string ToString() {return Ini;}
    static string T(string kr,string en){return SetupIO.T(kr,en);}
    public static string[] Find(string exe) {
        exe=SetupIO.Safe(exe);
        SetupIO.Need(SetupIO.Same(Path.GetFileName(exe),"ModOrganizer.exe") && File.Exists(exe),
                     T("ModOrganizer.exe를 선택하세요.","Select ModOrganizer.exe."));
        string folder=Path.GetDirectoryName(exe);
        string local=Path.Combine(folder,"ModOrganizer.ini");
        if(SetupIO.Exists(local)) return new[]{local};
        var result=new List<string>();
        string global=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ModOrganizer");
        if(Directory.Exists(global) && !File.Exists(Path.Combine(folder,"portable.txt")))
            foreach(string dir in Directory.GetDirectories(SetupIO.Safe(global))) {
                var file=Path.Combine(dir,"ModOrganizer.ini");
                try { if(File.Exists(file) && Parse(file,"General","gameName")=="Skyrim Special Edition")result.Add(file); }
                catch(IOException) {}
            }
        return result.OrderBy(x=>x).ToArray();
    }
    static string Parse(string path,string group,string key) {
        string result=null, current="";
        foreach(string row in SetupIO.Read(path).TrimStart('\uFEFF').Split('\n')) {
            string line=row.Trim();
            if(line.StartsWith("[") && line.EndsWith("]"))current=line.Substring(1,line.Length-2);
            int eq=line.IndexOf('=');
            if(current!=group || eq<1 || line.Substring(0,eq).Trim()!=key) continue;
            SetupIO.Need(result==null,"Duplicate MO2 setting: "+key);
            result=SetupIO.Decode(line.Substring(eq+1).Trim());
        }
        return result??"";
    }
    static string Config(string ini,string key,string fallback,string basePath) {
        var s=Parse(ini,"Settings",key);
        if(s=="")s=fallback;
        return SetupIO.Safe(s.Replace("%BASE_DIR%",basePath));
    }
    public Instance(string exe,string ini) {
        Exe=SetupIO.Safe(exe);
        Ini=SetupIO.Safe(ini);
        SetupIO.Need(Find(Exe).Any(p=>SetupIO.Same(p,Ini)),T("MO2 인스턴스를 다시 선택하세요.","Select the instance again."));
        IniHash=SetupIO.FileHash(Ini);
        SetupIO.Need(Parse(Ini,"General","gameName")=="Skyrim Special Edition",
            T("Skyrim Special Edition 인스턴스가 아닙니다.","Choose a Skyrim Special Edition instance."));
        var home=Path.GetDirectoryName(Ini);
        Root=Config(Ini,"base_directory",home,home);
        Mods=Config(Ini,"mod_directory",@"%BASE_DIR%\mods",Root);
        Profiles=Config(Ini,"profiles_directory",@"%BASE_DIR%\profiles",Root);
        Overwrite=Config(Ini,"overwrite_directory",@"%BASE_DIR%\overwrite",Root);
        Game=Parse(Ini,"General","gamePath");
        Selected=Parse(Ini,"General","selected_profile");
        SetupIO.Need(Directory.Exists(Mods) && Directory.Exists(Profiles) && !SetupIO.Same(Mods,Profiles)
            && !SetupIO.Same(Mods,Overwrite) && !SetupIO.Same(Mods,Path.GetDirectoryName(exe)),
            T("MO2의 모드·프로필 폴더 설정을 확인하세요.","Check MO2's mods and profiles directories."));
        Names=Directory.EnumerateDirectories(Profiles).Where(p=>File.Exists(Path.Combine(p,"modlist.txt")))
            .Select(p=>Path.GetFileName(p)).OrderBy(x=>x).ToArray();
        SetupIO.Need(SetupIO.FileHash(Ini)==IniHash,T("MO2 설정이 변경됐습니다. 다시 확인하세요.","MO2 settings changed. Check again."));
    }
}

public sealed class ProfileList {
    public readonly string FileName;
    readonly string text;
    public readonly Dictionary<string,char> Flags=new Dictionary<string,char>(StringComparer.OrdinalIgnoreCase);
    public readonly List<string> Active=new List<string>();
    public ProfileList(string file,string data) {
        FileName=file; text=data;
        foreach(string line in data.TrimStart('\uFEFF').Split('\n')) {
            string l=line.TrimEnd('\r');
            if(l.Length==0 || l[0]=='#')continue;
            SetupIO.Need(l.Length>1 && "+-*".IndexOf(l[0])>=0 && !l.Substring(1).Contains('\r'),
                         "Unknown modlist.txt format");
            if(l[0]=='*')continue; // unmanaged DLC labels need not be valid directory names
            string name=SetupIO.Leaf(l.Substring(1));
            SetupIO.Need(!Flags.ContainsKey(name),"Duplicate entry in modlist.txt: "+name);
            Flags.Add(name,l[0]);
            if(l[0]=='+')Active.Add(name);
        }
    }
    public char Flag(string name) {char c;return name!=null && Flags.TryGetValue(name,out c)?c:' ';}
    public string Toggle(string name,char to) {
        string prefix=text.StartsWith("\uFEFF",StringComparison.Ordinal)?"\uFEFF":"";
        string data=text.Substring(prefix.Length);
        string pattern=@"(?im)^[+-]"+Regex.Escape(name)+@"(?=\r?$)";
        if(Flag(name)==' ') {
            if(to==' ')return text;
            int add=0;
            while(add<data.Length && data[add]=='#') {
                int end=data.IndexOf('\n',add);
                if(end<0)break;
                add=end+1;
            }
            return prefix+data.Insert(add,to+name+(data.Contains("\r\n")?"\r\n":"\n"));
        }
        SetupIO.Need(Flag(name)!='*',"Foreign mod entry");
        var rx=new Regex(pattern+(to==' '?@"(?:\r?\n|$)":""),RegexOptions.CultureInvariant);
        SetupIO.Need(rx.Matches(data).Count==1,"Ambiguous mod entry");
        return prefix+rx.Replace(data,m=>to==' '?"":to+m.Value.Substring(1),1);
    }
    public string Activate(string previous) {
        string s=previous==null?text:Toggle(previous,'-');
        return new ProfileList(FileName,s).Toggle(CoreInstall.Name,'+');
    }
}

public sealed class CoreInstall {
    public const string Name="Skyrim Startup Boost - SKSE 1.2.4.0 RC 17";
    const string Dll=@"SKSE\Plugins\ActiveStartupSuite.dll",Ini=@"SKSE\Plugins\ActiveStartupSuite.ini";
    public readonly Instance Instance;
    public string Profile,Folder,List,Destination,Journal,Previous,Problem,Runtime;
    public bool Present,Enabled,Undo,Interrupted,OwnFolder,Shared,Exact,Relocated,Changed,SkipPrevious,Disabled;
    bool OtherProvider;
    public string Before,After,Current,Stamp,PreviousPair,Manual;
    public readonly List<string> Roots; // Every folder that provides files to this profile. Read only.
    public readonly List<string> Programs=new List<string>(); // The game and SKSE files with their hashes, without paths.
    public DateTime InstalledAt;
    static string T(string kr,string en){return SetupIO.T(kr,en);}
    static void Need(bool ok,string kr,string en){SetupIO.Need(ok,T(kr,en));}
    static string Hash(string s){return SetupIO.Digest(SetupIO.Utf.GetBytes(s));}
    static string Pair(string dir) {
        var dll=Path.Combine(dir,Dll);
        var ini=Path.Combine(dir,Ini);
        if(!SetupIO.Exists(dll) && !SetupIO.Exists(ini))return null;
        Need(File.Exists(dll)&&File.Exists(ini),"DLL과 INI 제공자가 다릅니다. MO2의 Data 탭을 확인하세요.",
             "DLL and INI have different providers. Check MO2's Data tab.");
        return SetupIO.FileHash(dll)+" "+SetupIO.FileHash(ini);
    }
    static bool VerifiedFolder(string dir) {
        if(!SetupIO.Exists(dir))return false;
        foreach(var kv in FullPins.Files) {
            string file=Path.Combine(dir,kv.Key);
            Need(File.Exists(file) && SetupIO.FileHash(file)==kv.Value,
                 "게임 가속 파일 변경 또는 누락 · "+Path.GetFileName(file),
                 "Changed or missing Boost file · "+Path.GetFileName(file));
        }
        foreach(string file in AllFiles(dir)) {
            var relative=file.Substring(dir.Length+1).Replace('\\','/');
            Need(FullPins.Files.ContainsKey(relative) || SetupIO.Same(relative,"meta.ini"),
                 "같은 이름의 모드에 추가 파일이 있습니다. MO2에서 확인하세요.",
                 "Extra files in the Boost folder. Inspect them in MO2.");
        }
        return true;
    }
    static string SkseVersion(string file) {
        var v=FileVersionInfo.GetVersionInfo(file);
        if(String.IsNullOrWhiteSpace(v.FileVersion))return T("버전 정보 없음","no version");
        return v.FileMinorPart+"."+v.FileBuildPart+"."+v.FilePrivatePart; // SKSE writes 0, 2, 0, 20 for 2.0.20.
    }
    static string GameVersion(string file) {
        // SKSE reads this text as well. The numeric field of Steam 1.5.97 says 1.0.0.0.
        var v=Regex.Match(FileVersionInfo.GetVersionInfo(file).ProductVersion??"",@"^\s*([0-9]{1,5}(?:\.[0-9]{1,5}){2})(?:\.[0-9]{1,5})?\s*$");
        return v.Success?v.Groups[1].Value:null;
    }
    static string GameProblem(string version,bool korean) {
        var supported=FullPins.Games.Values.Select(v=>v[0]).ToArray();
        if(version==null)return korean?"SkyrimSE.exe에서 게임 버전을 읽지 못했습니다. 파일이 손상됐는지 확인하세요."
            :"SkyrimSE.exe has no readable game version. Check whether the file is damaged.";
        if(supported.Contains(version))return korean?"SkyrimSE.exe는 "+version+"이지만 Steam 원본과 다릅니다. Steam판이면 원본 파일로 바꾸세요. GOG판은 지원하지 않습니다."
            :"SkyrimSE.exe is "+version+" but not the Steam original. Restore the original file. GOG is not supported.";
        var list=String.Join(", ",supported);
        return korean?"MO2에 연결된 게임은 "+version+"입니다. Steam "+list+"만 지원합니다."
            :"The game in MO2 is "+version+". Only Steam "+list+" are supported.";
    }
    static IEnumerable<string> AllFiles(string root) {
        foreach(string file in Directory.GetFiles(root))yield return SetupIO.Safe(file);
        foreach(string sub in Directory.GetDirectories(root))
            foreach(string file in AllFiles(SetupIO.Safe(sub)))yield return file;
    }
    void CheckDependencies(Instance target,List<string> roots, List<string> rootBuilder,out string runtime) {
        string game=SetupIO.Safe(target.Game);
        var image=Path.Combine(game,"SkyrimSE.exe");
        Need(File.Exists(image),"MO2 게임 경로에서 SkyrimSE.exe를 찾지 못했습니다.","Check the game path in MO2.");
        string gameHash=SetupIO.FileHash(image);
        string[] pins;
        bool known=FullPins.Games.TryGetValue(gameHash,out pins);
        string gameVersion=known?pins[0]:GameVersion(image);
        Programs.Add("SkyrimSE.exe    "+(known?"Steam "+gameVersion:T("미지원","Unsupported")+" ("+(gameVersion??T("버전 정보 없음","no version"))+")")+"    "+gameHash);
        Need(known,GameProblem(gameVersion,true),GameProblem(gameVersion,false));
        runtime=pins[0];
        var actual=new List<string>(rootBuilder);
        actual.Add(game);
        // List both files before stopping, so that a copied record always shows which one differs.
        string problem=null,problemEn=null;
        // After the game version and its Address Library, pins has the version, loader and DLL of each SKSE, the recommended one first.
        // The files are compared with the SKSE that is installed. Any other version gets the answer for the recommended one.
        string dll="skse64_"+runtime.Replace('.','_')+".dll";
        var found=new[]{dll,"skse64_loader.exe"}.SelectMany(n=>actual.Select(dir=>Path.Combine(dir,n))).FirstOrDefault(p=>File.Exists(p));
        int at=found==null?3:Math.Max(3,Array.IndexOf(pins,SkseVersion(found),3));
        string skse=pins[at];
        foreach(var pair in new[]{new[]{ "skse64_loader.exe",pins[at+1]},new[]{ dll,pins[at+2]}}) {
            var copies=actual.Select(dir=>Path.Combine(dir,pair[0])).Where(p=>File.Exists(p)).ToArray();
            if(copies.Length==0) {
                Programs.Add(pair[0]+"    "+T("없음","Missing"));
                problem=problem??pair[0]+" 파일이 없습니다. SKSE "+skse+" 파일을 게임 폴더에 넣으세요.";
                problemEn=problemEn??pair[0]+" is missing. Put the files of SKSE "+skse+" in the game folder.";
            }
            foreach(string copy in copies) {
                string hash=SetupIO.FileHash(copy), version=SkseVersion(copy);
                // The loader only starts the game with SKSE. Modpacks ship their own, so its version is what counts.
                bool same=hash==pair[1], fits=same || pair[0]=="skse64_loader.exe" && version==skse;
                Programs.Add(pair[0]+"    SKSE "+version+(same?"":fits?T(" (공식 파일과 다름)"," (not the official file)"):T(" (미지원)"," (unsupported)"))+"    "+hash);
                if(fits)continue;
                problem=problem??pair[0]+" 파일이 SKSE "+skse+"의 공식 파일과 다릅니다"+(version==skse?"":"(지금 "+version+")")+". 공식 파일로 바꾸세요.";
                problemEn=problemEn??pair[0]+" is not the official file of SKSE "+skse+(version==skse?"":" (now "+version+")")+". Replace it with the official one.";
            }
        }
        Need(problem==null,problem,problemEn);
        var data=Path.Combine(game,"Data");
        roots.Add(data);
        Need(Pair(data)==null,"게임 Data에 별도의 Boost가 있습니다. 먼저 확인하세요.",
             "Another copy of Boost is present in the game Data folder.");
        var lib=roots.Select(dir=>Path.Combine(dir,@"SKSE\Plugins",pins[1])).FirstOrDefault(p=>File.Exists(p));
        Need(lib!=null && SetupIO.FileHash(lib)==pins[2],"Address Library 파일 확인 필요 · "+pins[1],
             "Check Address Library · "+pins[1]);
        Need(roots.Any(p=>File.Exists(Path.Combine(p,@"Scripts\SKSE.pex"))),
             "SKSE의 Scripts 폴더도 설치하세요.","Install the scripts bundled with SKSE.");
        var vc=FileVersionInfo.GetVersionInfo(Path.Combine(Environment.SystemDirectory,"msvcp140.dll"));
        Need(vc.FileMajorPart==14 && vc.FileMinorPart>=50 && File.Exists(Path.Combine(Environment.SystemDirectory,"msvcp140_atomic_wait.dll")),
             "VC++ x64 14.50 이상을 설치하세요.","Install VC++ x64 14.50 or newer.");
    }
    string Location {get{return Hash((List+"\n"+Destination).ToUpperInvariant());}}
    string Ticket(bool created,string before,string after,string prior,string origin=null) {
        string body=String.Join("\n",new[]{"SSB-RC17-1",origin??Location,created?"1":"0",
            prior??"",Convert.ToBase64String(SetupIO.Utf.GetBytes(before)),Convert.ToBase64String(SetupIO.Utf.GetBytes(after)),PreviousPair??""});
        return body+"\n"+Hash(body);
    }
    void ReadTicket() {
        string[] parts=SetupIO.Read(Journal).Split('\n');
        Need(parts.Length==8,"복구 기록이 손상됐습니다.","Recovery record is damaged.");
        PreviousPair=parts[6];
        Previous=parts[3]==""?null:SetupIO.Leaf(parts[3]);
        OwnFolder=parts[2]=="1";
        Before=SetupIO.Utf.GetString(Convert.FromBase64String(parts[4]));
        After=SetupIO.Utf.GetString(Convert.FromBase64String(parts[5]));
        var old=new ProfileList(List,Before);
        Need(Regex.IsMatch(parts[1],"^[A-F0-9]{64}$") &&
             Ticket(OwnFolder,Before,After,Previous,parts[1])==String.Join("\n",parts) &&
             (Previous==null || (FullPins.Previous.Contains(PreviousPair) && old.Flag(Previous)=='+' && !SetupIO.Same(Previous,Name))) &&
             old.Flag(Name)!='+' && old.Activate(Previous)==After,
             "복구 기록이 이 프로필과 일치하지 않습니다. 원본을 확인하세요.",
             "The recovery record does not match this profile. Check your backup.");
        Relocated=parts[1]!=Location;
        InstalledAt=File.GetLastWriteTimeUtc(Journal);
        Undo=true;
    }
    public CoreInstall(Instance i,string profile) {
        Instance=i;
        Profile=SetupIO.Leaf(profile);
        Need(i.Names.Contains(profile),"프로필을 확인하세요.","Check the selected profile.");
        Folder=SetupIO.Safe(Path.Combine(i.Profiles,profile));
        List=SetupIO.Safe(Path.Combine(Folder,"modlist.txt"));
        Destination=SetupIO.Safe(Path.Combine(i.Mods,Name));
        Journal=SetupIO.Safe(Path.Combine(Folder,"SkyrimStartupBoost-1240.restore"));
        Current=SetupIO.Read(List);
        var list=new ProfileList(List,Current);
        if(SetupIO.Exists(Journal))ReadTicket();
        try {Present=VerifiedFolder(Destination);}
        catch(IOException e) {
            if(!Undo)throw;
            Changed=true;Problem=e.Message;
        }
        Enabled=list.Flag(Name)=='+';
        Stamp=Hash(i.IniHash+"\n"+List+"\n"+Hash(Current)+"\n"+Present+"\n"+(Undo?SetupIO.FileHash(Journal):"-"));
        try {
            var roots=Roots=new List<string>{i.Overwrite};
            var rb=new List<string>();
            OtherProvider=true;
            Need(Pair(i.Overwrite)==null,"Overwrite에 별도 Boost 파일이 있습니다. 제공자를 확인하세요.",
                 "A copy of Boost is in Overwrite. Check the file provider.");
            foreach(var name in list.Active) {
                if(SetupIO.Same(name,Name))continue;
                var dir=Path.Combine(i.Mods,name);
                if(!SetupIO.Exists(dir))continue;
                var pair=Pair(dir);
                if(pair!=null) {
                    if(!Undo && !Enabled && Previous==null && !Present &&
                       pair==FullPins.Files[Dll.Replace('\\','/')]+" "+FullPins.Files[Ini.Replace('\\','/')]) {
                        Manual=name;
                        Present=Enabled=true;
                        continue;
                    }
                    Need(!Undo && !Enabled && Previous==null && FullPins.Previous.Contains(pair),
                         "다른 Boost 파일 또는 사용자 설정을 확인하세요. "+name,
                         "Check for another Boost or a customized configuration. "+name);
                    // Never disable a mod that also contains unrelated game content.
                    foreach(string file in AllFiles(dir)) {
                        var rel=file.Substring(dir.Length+1);
                        Need(SetupIO.Same(rel,Dll)||SetupIO.Same(rel,Ini)||SetupIO.Same(rel,"meta.ini")||
                             rel.StartsWith(@"Docs\ActiveStartupSuite\",StringComparison.OrdinalIgnoreCase),
                             "다른 파일이 섞인 모드는 직접 확인하세요. "+name,
                             "This mod also contains other files. Inspect it in MO2. "+name);
                    }
                    Previous=name;
                    PreviousPair=pair;
                }
                roots.Add(dir);
                if(Directory.Exists(Path.Combine(dir,"Root")))rb.Add(Path.Combine(dir,"Root"));
            }
            OtherProvider=false;
            if(!Undo && Manual==null) {
                Before=Current;
                After=list.Activate(Previous);
                OwnFolder=!Present;
            }
            Need(!Enabled || Present || Changed,"활성화된 모드의 파일이 없습니다.","The enabled mod is missing.");
            CheckDependencies(i,roots,rb,out Runtime);
        } catch(Exception e) {Problem=Problem??e.Message;}
        Disabled=Undo && Present && list.Flag(Name)=='-';
        Interrupted=Undo && !Disabled && (!Present || !Enabled);
        Exact=Undo && Current==After;
        SkipPrevious=Undo && Previous!=null && (list.Flag(Name)==' ' || !CanEnablePrevious(list));
        Stamp=Hash(Stamp+"\n"+Previous+"\n"+PreviousPair+"\n"+Manual+"\n"+SkipPrevious+"\n"+Changed);
        if(Present && !Undo)InstalledAt=File.GetLastWriteTimeUtc(Path.Combine(Manual==null?Destination:Path.Combine(i.Mods,Manual),Dll));
    }
    public bool CanInstall {get{return Problem==null && !Undo && !Enabled;}}
    public bool Active {get{return Present && Enabled && Problem==null;}}
    void SetList(string from,string to) {
        Boost.Idle();
        Need(SetupIO.FileHash(Instance.Ini)==Instance.IniHash && SetupIO.Read(List)==from,
             "설정이 바뀌었습니다. 다시 확인하세요.","Configuration changed. Check again.");
        if(from==to)return;
        string temp=List+"."+Guid.NewGuid().ToString("N")+".tmp";
        string prior=temp+".previous";
        SetupIO.Write(temp,SetupIO.Utf.GetBytes(to));
        try {
            Boost.Idle();
            Need(SetupIO.Read(List)==from,"프로필이 변경됐습니다.","Profile changed.");
            File.Replace(temp,List,prior);
            if(SetupIO.Read(prior)!=from) {
                if(SetupIO.Read(List)==to) File.Replace(prior,List,null);
                throw new IOException(T("프로필이 변경됐습니다.","Profile changed."));
            }
            Need(SetupIO.Read(List)==to,"프로필 쓰기를 확인할 수 없습니다.","Profile write verification failed.");
            File.Delete(prior);
        } finally { if(File.Exists(temp) && SetupIO.Read(temp)==to)File.Delete(temp); }
    }
    void InstallFolder() {
        var stage=SetupIO.Safe(Path.Combine(Directory.GetParent(Instance.Mods).FullName,".boost-"+Guid.NewGuid().ToString("N")));
        Need(!SetupIO.Exists(stage),"임시 폴더 충돌","Staging folder exists.");
        using(var body=typeof(CoreInstall).Assembly.GetManifestResourceStream("Core.zip")) {
            using(var archive=new ZipArchive(body,ZipArchiveMode.Read)) {
                Need(archive.Entries.Count==FullPins.Files.Count,"본체 파일 수가 다릅니다.","Wrong payload count.");
                foreach(var item in archive.Entries) {
                    string digest;
                    Need(FullPins.Files.TryGetValue(item.FullName,out digest),"본체 경로가 다릅니다.","Unknown payload file.");
                    string target=Path.Combine(stage,item.FullName);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using(var f=item.Open())
                    using(var data=new MemoryStream()) {
                        f.CopyTo(data);
                        Need(SetupIO.Digest(data.ToArray())==digest,"본체 검증 실패","Core verification failed.");
                        SetupIO.Write(target,data.ToArray());
                    }
                }
            }
        }
        Need(VerifiedFolder(stage),"임시 파일 확인 실패","Staging verification failed.");
        Boost.Idle();
        Directory.Move(stage,Destination);
    }
    public void Install() {
        Need(CanInstall,"게임 가속의 상태를 다시 확인하세요.","Check the game boost first.");
        Boost.Idle();
        Need(SetupIO.Read(List)==Current && !SetupIO.Exists(Journal) && SetupIO.FileHash(Instance.Ini)==Instance.IniHash,
             "프로필이 변경됐습니다.","Profile changed.");
        string receipt=Ticket(OwnFolder,Before,After,Previous);
        string staged=SetupIO.Safe(Journal+".new-"+Guid.NewGuid().ToString("N"));
        SetupIO.Write(staged,SetupIO.Utf.GetBytes(receipt));
        File.Move(staged,Journal);
        bool created=false;
        try {
            if(OwnFolder) {InstallFolder();created=true;}
            Need(VerifiedFolder(Destination),"게임 가속 모드 폴더가 없습니다.","The game boost mod folder is missing.");
            SetList(Before,After);
            var current=new CoreInstall(Instance,Profile);
            Need(current.Active && current.Undo && current.Exact,
                 "적용 확인 실패 · "+current.Problem,"Install verification failed · "+current.Problem);
        } catch {
            if(SetupIO.Read(List)==After)SetList(After,Before);
            if(SetupIO.Read(List)==Before) {
                if(created)Retire();
                if(SetupIO.Read(Journal)==receipt)File.Delete(Journal);
            }
            throw;
        }
    }
    bool UsedElsewhere() {
        if(!SetupIO.Same(Instance.Mods,Path.Combine(Path.GetDirectoryName(Instance.Ini),"mods")) ||
           !SetupIO.Same(Instance.Profiles,Path.Combine(Path.GetDirectoryName(Instance.Ini),"profiles")))
            return true; // other instances can use a redirected store
        foreach(var sub in Directory.GetDirectories(Instance.Profiles)) {
            string other=Path.Combine(SetupIO.Safe(sub),"modlist.txt");
            if(!SetupIO.Same(other,List) && File.Exists(other) &&
               new ProfileList(other,SetupIO.Read(other)).Flag(Name)=='+')return true;
        }
        return false;
    }
    // What Restore will do with the mod folder, for the preview.
    public bool KeepsFolder() {
        try {
            return Relocated || Changed || !OwnFolder || !Present || new ProfileList(List,Current).Flag(Name)==' ' || UsedElsewhere();
        } catch(Exception){return true;} // Restore keeps the folder on any error too.
    }
    void Retire() {
        if(Relocated || Changed){Shared=true;return;}
        if(!OwnFolder || !VerifiedFolder(Destination))return;
        if(UsedElsewhere()){Shared=true;return;}
        var saved=Directory.GetParent(Instance.Mods).FullName;
        var store=SetupIO.Safe(Path.Combine(saved,"SkyrimStartupBoost.backup-v1","Core"));
        Directory.CreateDirectory(store);
        Boost.Idle();
        Directory.Move(Destination,Path.Combine(store,Guid.NewGuid().ToString("N")));
    }
    // Undo turns the previous version on again. Every one before RC 15 can close the game with FasterSaveAndStartupLoading 2.1.0 and Modex.
    public bool Clashes {get{return Previous!=null && !FullPins.Sound.Contains(PreviousPair);}}
    bool CanEnablePrevious(ProfileList list) {
        if(OtherProvider || list.Flag(Previous)!='-')return false;
        try {
            var old=SetupIO.Safe(Path.Combine(Instance.Mods,Previous));
            return Pair(old)==PreviousPair && AllFiles(old).All(p=>{
                var rel=p.Substring(old.Length+1);
                return SetupIO.Same(rel,Dll)||SetupIO.Same(rel,Ini)||SetupIO.Same(rel,"meta.ini")||
                       rel.StartsWith(@"Docs\ActiveStartupSuite\",StringComparison.OrdinalIgnoreCase);
            });
        } catch(IOException){return false;} catch(UnauthorizedAccessException){return false;}
    }
    public void Restore() {
        Need(Undo,"도우미 설치 기록이 없습니다.","No installation record.");
        Boost.Idle();
        ReadTicket();
        var before=new ProfileList(List,Before);
        var list=new ProfileList(List,Current);
        // A copied receipt is evidence of a previous install, never ownership of a shared folder.
        // Preserve manual removal and never re-enable an unverified older version.
        bool found=list.Flag(Name)!=' ';
        string next=found?list.Toggle(Name,before.Flag(Name)):Current;
        if(Previous!=null && !SkipPrevious && found && Current!=Before) {
            Need(CanEnablePrevious(list),"이전판 파일이 바뀌었습니다. 다시 확인하세요.","Previous version changed. Refresh.");
            next=new ProfileList(List,next).Toggle(Previous,'+');
        } else if(Previous!=null && list.Flag(Previous)!='+')SkipPrevious=true;
        if(!found)Shared=true;
        SetList(Current,next);
        try {if(found)Retire();}
        catch {Shared=true;} // a disabled, preserved folder is safer than removing shared content
        Need(SetupIO.Read(List)==next,"복구 후 확인 실패","Restore verification failed.");
        File.Move(Journal,Journal+"."+Guid.NewGuid().ToString("N")+".done");
    }
}
