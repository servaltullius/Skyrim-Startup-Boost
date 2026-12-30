using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

// A result is evidence from one launch, never an inference from an installed DLL.
// Keep the text converter separate even when the dedicated route did not run.
public sealed class RunResults {
    public enum State { Error, Off, Partial, Incomplete, Used, Idle, Compared, Timed, Unknown, Missing }
    public sealed class Entry {
        public readonly string Id,Name;
        public string Task;
        public State Status=State.Unknown;
        public State? TextStatus;
        public string Reason,TextReason,Cause;
        internal string Route,Record;
        public long Uses,Checks,TextUses;
        public bool Reported;
        public readonly bool Extra,Common; // Common: it serves the game itself, not one mod of the list.
        public Entry(string id,string name,string task,bool extra=false,bool common=false) {
            Id=id;Name=name;Task=task;Extra=extra;Common=common;
            Reason=common?T("기록 없음","No record"):T("전용 처리 기록 없음","No dedicated record");
        }
        public bool Important {get{return Status!=State.Missing && Status!=State.Unknown ||
            TextStatus.HasValue && TextStatus!=State.Idle;}}
        public bool ExpectedSkip {get{return Status==State.Off &&
            (Cause=="runtime" || Cause=="runtime_or_existing" || Cause=="absent_runtime_or_existing" || Cause=="legacy");}}
        // The mod loaded, but this version or some of its paths are not supported. It stays that way on every
        // launch and the mod works as usual, so there is nothing for the user to check.
        public bool Unsupported {get{return (Status==State.Off || Status==State.Partial) &&
            (Cause=="unsupported" || Cause=="unsupported_path" || Cause=="no_unique_expression");}}
        // Another thread used the same routine, so the core handed the rest back to the mod. Nothing went wrong.
        public bool Shared {get{return (Status==State.Off || Status==State.Partial) && Cause=="other_thread";}}
        public bool NeedsReview {get{return Failed || Status==State.Incomplete || TextStatus==State.Incomplete ||
            !Common && !Unsupported && !Shared && (Status==State.Partial || Status==State.Off && !ExpectedSkip || TextStatus==State.Off);}}
        public bool Failed {get{return Status==State.Error || TextStatus==State.Error;}}
        public string Evidence {
            get {
                if(Status==State.Used)return Task+"  ·  "+Times(Uses);
                if(Status==State.Partial)return Task+"  ·  "+Times(Uses);
                if(Status==State.Timed)return Task;
                if(Status==State.Compared)return Task+"  ·  "+T("비교 ","checked ")+Times(Checks);
                return Reason;
            }
        }
        public string TextLabel {
            get {return !TextStatus.HasValue?"—":TextStatus==State.Used?Times(TextUses):Caption(TextStatus.Value);}
        }
        public string Guidance {
            get {
                if(Failed)return T("저장을 멈추고 기록과 게임 로그를 보관하세요.","Stop saving. Keep the record and the game logs.");
                if(Common && Status==State.Off)return Cause=="runtime"?T("이 게임 버전에는 필요 없는 가속입니다. 할 일은 없습니다.",
                    "This game version does not need it. This needs no action."):T("원래 방식으로 처리했습니다. 이상이 아니며 할 일은 없습니다.",
                    "It was done the original way. This is normal and needs no action.");
                if(Common && Status==State.Unknown)return T("설정에서 껐거나 메인 메뉴까지 가지 않은 실행입니다.",
                    "It is off in the INI, or this launch did not reach the main menu.");
                if(Status==State.Off && TextStatus==State.Used)
                    return T("전용 가속은 적용되지 않았고 문자 변환만 작동했습니다.","Only text conversion ran. Dedicated acceleration was not applied.");
                if(Shared)return T("다른 작업이 같은 처리를 함께 써서 나머지는 모드의 원래 방식으로 처리했습니다. 이상이 아니며 할 일은 없습니다.",
                    "Another thread used the same routine, so the mod's own code did the rest. This is normal and needs no action.");
                if(Status==State.Partial)return Unsupported?T("일부 작업만 가속하고 나머지는 모드의 원래 방식으로 처리했습니다. 이상이 아니며 할 일은 없습니다.",
                    "Some work was accelerated and the rest used the mod's own code. This is normal and needs no action."):
                    T("일부 작업만 가속했습니다. ","Only some work was accelerated. ")+Reason+T(". 다른 프로그램을 닫고 다음 실행에서 확인하세요.",". Close other programs and check the next run.");
                if(Unsupported)return T("이 버전은 가속하지 않으므로 모드의 원래 방식으로 처리했습니다. 이상이 아니며 할 일은 없습니다.",
                    "This version is not accelerated, so the mod used its own code. This is normal and needs no action.");
                if(Status==State.Off) {
                    if(Cause=="legacy")return T("기존 플러그인과 중복되지 않도록 이 기능을 건너뛰었습니다.",
                        "Skipped to avoid duplicating an existing plugin.");
                    if(Cause=="runtime_or_existing" || Cause=="absent_runtime_or_existing")
                        return T("게임 버전 제한 또는 기존 처리와의 중복으로 건너뛰었습니다. 재설치할 필요가 없습니다.",
                            "Skipped due to the game version or an existing route. No reinstall needed.");
                    if(Cause=="runtime")return T("이 게임 버전에서는 가속하지 않습니다. 이 모드를 쓴다면 SKSE 로그에서 모드가 로드됐는지 확인하세요. 재설치할 필요가 없습니다.",
                        "Not accelerated on this game version. If you use this mod, check the SKSE log to see whether it loaded. No reinstall is needed.");
                    if(Cause=="loaded_first")return T("모드가 Boost보다 먼저 로드되어 시작할 때의 6초 대기가 그대로 남았습니다. 모드가 게임의 Data 폴더에 있다면 MO2에 설치하세요. 모드는 정상 작동합니다.",
                        "The mod loaded before Boost, so its 6 second wait at startup is still there. If it is in the Data folder of the game, install it through MO2. The mod itself works.");
                    if(Cause=="memory" || Cause=="unready" || Cause=="worker")
                        return T("이번에는 원래 처리를 사용했습니다. 다른 프로그램을 닫고 다음 실행에서 확인하세요.",
                            "Used the original function. Close other programs and check the next run.");
                    return T("원래 처리를 사용했습니다. 게임과 모드 버전을 확인하세요.",
                        "Used the original function. Check game and mod versions.");
                }
                if(Status==State.Incomplete || Status==State.Unknown)
                    return Reason+T(" · 모드 활성화와 실행 시각을 확인하세요."," · Check the enabled mod and log time.");
                if(Status==State.Missing)return T("실행 중 모드가 감지되지 않았습니다. 사용 중이라면 MO2와 SKSE 로그를 확인하세요.",
                    "Mod not detected during this run. If enabled, check MO2 and the SKSE log.");
                if(Status==State.Idle && Id=="FolderLists")return T("CRDW처럼 폴더를 직접 읽는 모드가 있으면 게임은 읽지 않습니다. 설정을 바꿀 필요가 없습니다.",
                    "The game does not read the folders itself beside a mod like CRDW, which does it instead. No change is needed.");
                if(Status==State.Idle)return T("이번 실행에는 처리할 작업이 없었습니다. 설정을 바꿀 필요가 없습니다.",
                    "There was no eligible work in this run. No change is needed.");
                if(Status==State.Compared)return T("원본과 비교만 했습니다. 실제 가속 사용 횟수에는 포함하지 않습니다.",
                    "Compared with the original only. No accelerated work was counted.");
                if(Status==State.Timed)return T("가속하지 않고 걸린 시간만 쟀습니다. 진단 설정에서만 나오며 할 일은 없습니다.",
                    "Only timed, not accelerated. This appears only with the diagnostic setting and needs no action.");
                if(TextStatus==State.Idle)return T("전용 가속은 정상 작동했습니다. 별도 문자 변환이 필요한 작업은 없었습니다.",
                    "Dedicated acceleration ran. No eligible text conversion was needed.");
                if(TextStatus==State.Off || TextStatus==State.Incomplete)
                    return T("가속은 작동했고 문자 변환만 빠졌습니다. 원인은 기록 보기에 있습니다.",
                        "It was accelerated, except for text conversion. Show record has the reason.");
                return T("실제 처리 횟수입니다. 횟수로 단축 시간을 알 수는 없습니다.",
                    "Counted work during startup. Counts do not measure time saved.");
            }
        }
    }
    // The mods that Docs/RC17.md lists and the file each one is recognized by. RDF also needs PGLite.
    // SkyPatcher is left out: one exact DLL build is accelerated, so finding the file says little.
    public static readonly string[][] Targets={
        new[]{"Modex","Modex.dll"},new[]{"KID","po3_KeywordItemDistributor.dll"},new[]{"Photo Mode","po3_PhotoMode.dll"},
        new[]{"CRDW","CRDW.dll"},new[]{"PGLite","PGLite.dll"},new[]{"SKSE Menu Framework","SKSEMenuFramework.dll"},
        new[]{"Wheeler","wheeler.dll"},new[]{"Open Animation Replacer","OpenAnimationReplacer.dll"},
        new[]{"Compass Navigation","CompassNavigationOverhaul.dll"},new[]{"Faster Cell Lookup","FasterCellLookup.dll"},
        new[]{"RDF","RaceSwapper.dll","PGLite.dll"}
    };
    // The core leaves Compass Navigation alone on 1.7.104, so finding its file there promises nothing.
    public static List<string> Find(IEnumerable<string> roots,string runtime) {
        var folders=roots.Select(x=>Path.Combine(x,@"SKSE\Plugins")).Where(Directory.Exists).ToList();
        return Targets.Where(t=>!(runtime=="1.7.104" && t[0]=="Compass Navigation") &&
            t.Skip(1).All(dll=>folders.Any(x=>File.Exists(Path.Combine(x,dll))))).Select(t=>t[0]).ToList();
    }
    static string T(string ko,string en){return SetupIO.T(ko,en);}
    public static string Times(long n){return n.ToString("N0",System.Globalization.CultureInfo.InvariantCulture)+T("회","");}
    public static string Caption(State state) {
        switch(state) {
        case State.Used:return T("가속 사용","Active");
        case State.Idle:return T("대상 없음","No work");
        case State.Missing:return T("모드 미감지","Not detected");
        case State.Off:return T("미적용","Not applied");
        case State.Partial:return T("일부 적용","Partial");
        case State.Compared:return T("비교만","Compared only");
        case State.Timed:return T("시간만 측정","Timed only");
        case State.Error:return T("오류","Error");
        case State.Incomplete:return T("확인 필요","Check log");
        default:return T("확인 불가","Unknown");
        }
    }
    readonly List<Entry> items=new List<Entry>();
    public IEnumerable<Entry> Rows { get {
        return items.OrderBy(x=>x.Failed?-1:x.TextStatus==State.Off || x.TextStatus==State.Incomplete?
            (int)State.Incomplete:(int)x.Status).ThenBy(x=>x.Extra);
    }}
    public string Stamp,Common,WarningSource;
    public int Extras {get{return items.Count(x=>x.Extra && x.Status==State.Used);}}
    public int ReviewCount {get{return items.Count(x=>x.NeedsReview);}}
    // The clipboard includes older and supplementary routes, built only from
    // known names, localized status strings, parsed counts and the checked file name in Reader.
    // Never copy raw log lines.
    public string Diagnostics() {
        if(Stamp==null)return "";
        var lines=new StringBuilder();
        if(Warning)lines.AppendLine(WarningSource);
        if(Original)lines.AppendLine(T("공통 가속","Common")+"    "+LeftToOriginal);
        if(Reader!=null)lines.AppendLine(T("파일 읽기","File reads")+"    "+T("맡김","Left to")+"    "+Reader);
        foreach(var item in Rows) {
            lines.Append(item.Name+"    "+Caption(item.Status)+"    "+item.Evidence);
            if(item.TextStatus.HasValue)lines.Append("    TEXT "+item.TextLabel);
            lines.AppendLine();
        }
        return lines.ToString();
    }
    public bool Menu,Warning;
    public int Active {get{return items.Count(x=>!x.Extra && !x.Common && x.Status==State.Used);}}
    public List<string> CommonWork {get{return items.Where(x=>x.Common && x.Status==State.Used).Select(x=>x.Task).ToList();}}
    public int Conversions {get{return items.Count(x=>x.TextStatus==State.Used);}}
    public int Failures,Hooks;
    public int CommonCount; // The features of the loader with proof of work, 0 to 3. Common says the same as text.
    // With the core's own common features. The window, the record and the copied text all show this.
    public string CommonLabel { get {
        int own=CommonWork.Count,all=CommonCount+own;
        return own==0?Common:CommonDone?all.ToString():T(all+"개 확인 · 일부 미확인",all+" confirmed · incomplete");
    }}
    public string Reader; // The plugin that replaced the game's file reads first. The core leaves them to it on every launch.
    public bool Original; // The mod that the loader is based on is installed too. The core leaves all three to it on every launch.
    public static string LeftToOriginal {get{return T("원본 모드에 맡김","left to the original mod");}}
    public bool CommonDone {get{return Original || CommonCount==3 || CommonCount==2 && Reader!=null;}}
    public bool Worked {get{return CommonCount>0 || Conversions>0 || items.Any(x=>x.Status==State.Used || x.Status==State.Partial);}}
    public bool OnlyCompared {get{return !Worked && items.Any(x=>x.Status==State.Compared);}}
    public double Seconds; // From the core's first log line to the main menu. 0 when unknown.
    public RunResults(){Reset();}
    internal void Reset(){
        items.Clear();
        Stamp=Common=WarningSource=Reader=null;
        Menu=Warning=Original=false;
        Failures=Hooks=CommonCount=0;
        Seconds=0;
        items.Add(new Entry("Modex","Modex",T("셀 목록","Cell lists")));
        items.Add(new Entry("KID","KID",T("플러그인 필터","Plugin filter")));
        items.Add(new Entry("PhotoMode","Photo Mode",T("이미지 준비","Image preparation")));
        items.Add(new Entry("CRDW","CRDW",T("파일 검색","File search")));
        items.Add(new Entry("PGLite","PGLite",T("경로 판정","Path matching")));
        items.Add(new Entry("MenuFonts","SKSE Menu Framework",T("메뉴 글꼴","Menu fonts")));
        items.Add(new Entry("Wheeler","Wheeler",T("아이콘","Icons")));
        items.Add(new Entry("OARRefresh",T("OAR · 정렬","OAR · sort"),T("목록 정렬","List sorting")));
        items.Add(new Entry("OARNames",T("OAR · 이름","OAR · names"),T("이름 검색","Name matching")));
        items.Add(new Entry("FolderLists",T("폴더 목록","Folder lists"),T("폴더 목록 읽기","folder lists"),common:true));
        items.Add(new Entry("MissingFiles",T("없는 파일","Missing files"),T("없는 파일 확인","missing file checks"),common:true));
        items.Add(new Entry("SteamInput",T("Steam 입력","Steam Input"),T("Steam 입력 시작","Steam Input start"),common:true));
        items.Add(new Entry("AddressLists",T("주소 목록","Address lists"),T("주소 목록 메모리","address list memory"),common:true));
        items.Add(new Entry("PluginMemory",T("모드 메모리","Mod memory"),T("모드 메모리","mod memory"),common:true));
    }
    static string Explain(string why) {
        switch(why) {
        case "missing":return T("모드가 로드되지 않음","Mod not detected");
        case "no_eligible_input":case "unused":return T("조건에 맞는 작업 없음","No eligible work");
        case "runtime":return T("이 게임 버전은 미지원","Unsupported game version");
        case "runtime_or_existing":case "absent_runtime_or_existing":return T("게임 버전 제한 또는 기존 처리 사용","Game version or existing route");
        case "unsupported":case "no_unique_expression":case "build":return T("가속을 지원하지 않는 모드 버전","Mod version without acceleration");
        case "unsupported_path":return T("지원하지 않는 경로","Unsupported path");
        case "unsupported_or_unready":return T("미지원 또는 준비 지연","Unsupported or not ready");
        case "memory":return T("사용 가능한 메모리 부족","Insufficient memory");
        case "worker":return T("작업 시작 실패","Worker failed to start");
        case "unready":return T("준비가 끝나지 않음","Not ready");
        case "changed":return T("원본이 변경됨","Original changed");
        case "game_path":return T("게임 폴더를 확인하지 못함","Game folder not found");
        case "overwrite":return T("MO2의 overwrite 폴더를 확인하지 못함","MO2 overwrite folder not found");
        case "changes":return T("폴더의 변경을 지켜보지 못함","Folder changes cannot be watched");
        case "search":return T("예상과 다른 코드가 폴더를 읽음","Unexpected code read the folders");
        case "caller":return T("예상과 다른 코드가 Steam 입력을 시작함","Unexpected code started Steam Input");
        case "imports":case "hook":case "unavailable":case "notification":return T("가속 기능 연결 실패","Could not connect");
        case "absent_or_unsupported":case "not_loaded_or_unsupported":
            return T("모드 미감지 또는 미지원","Not detected or unsupported");
        default:return null;
        }
    }
    static readonly Dictionary<string,string> routes=new Dictionary<string,string>{
        {"PGLite","PathMatchSpecW"},{"CRDW","FindFirstFileA"},{"Modex","cell_stream"},
        {"Wheeler","svg"},{"PhotoMode","wic"},{"MenuFonts","swf"},{"OARNames","first_match"},
        {"OARRefresh","sort"},{"KID","plugin_filter"},{"MissingFiles","GetFileAttributesExA"},{"FolderLists","FindFirstFileA"},
        {"SteamInput","SteamInput006"},{"AddressLists","versiondb"},{"PluginMemory","small_blocks"}
    };
    static bool Count(string value,out long n) {
        return long.TryParse(value,System.Globalization.NumberStyles.None,
            System.Globalization.CultureInfo.InvariantCulture,out n);
    }
    public void AddRecord(string line,StringBuilder note) {
        bool text=line.Contains("SUITE_TEXT ");
        var fields=new Dictionary<string,string>();
        bool repeated=false;
        foreach(Match m in Regex.Matches(line,@"\b(feature|route|state|reason|checked|used|different|restored)=(\S+)")){
            string key=m.Groups[1].Value;
            string value=m.Groups[2].Value;
            if(!Regex.IsMatch(value,@"^[a-zA-Z0-9_.-]{1,64}$"))value="?";
            if(fields.ContainsKey(key))repeated=true;
            fields[key]=value;
        }
        Func<string,string> get=k=>fields.ContainsKey(k)?fields[k]:"";
        string id=get("feature"), state=get("state"),why=text?state:get("reason"),route=get("route");
        var item=items.FirstOrDefault(x=>x.Id==id);
        if(item==null){
            if(get("different")!="0" || state=="error" || state=="mismatch" || (text && get("restored")=="0"))Failures++;
            note.AppendLine(T("알 수 없는 기능 기록","Unknown feature record"));return;
        }
        long n,c,d;
        bool counts=Count(get("used"),out n) & Count(get("checked"),out c) & Count(get("different"),out d);
        bool supported=text?(id=="Modex" || id=="KID" || id=="PhotoMode"):
            route==routes[id] || (id=="PhotoMode" && route=="wic_icons");
        bool duplicate=text?item.TextStatus.HasValue:item.Reported;
        bool error=duplicate || repeated || state=="error" || state=="mismatch" || d>0 ||
                   why=="error" || why=="mismatch" || (text && get("restored")=="0");
        string reason=Explain(why);
        State verdict=State.Incomplete;
        if(error) {
            verdict=State.Error;Failures++;
            reason=duplicate?T("중복된 실행 기록","Duplicate record"):d>0?T("원본과 결과가 다름","Result mismatch"):
                T("처리 또는 복구 오류","Processing or restore error");
        } else if(counts && supported && (!text || get("restored")=="1")) {
            // Of the common features only these two check samples. The others count their checks in an audit.
            bool samples=!item.Common || id=="MissingFiles" || id=="FolderLists";
            if(state=="active" && (c>0 || !samples) && n>0 && (text || why=="applied"))verdict=State.Used;
            else if(state=="verified" && c>0 && n==0 && (text || why=="sample" || why=="audit"))verdict=State.Compared;
            else if(!text && state=="active" && n>0 && c>0 && why=="unsupported_path")verdict=State.Partial;
            else if(!text && state=="verified" && n==0 && c>0 && why=="unsupported_path")verdict=State.Off;
            else if(n==0 && c==0) {
                if(text && state=="unused" || !text && state=="native" && why=="no_eligible_input")verdict=State.Idle;
                else if(id=="SteamInput" && state=="native" && why=="timed")verdict=State.Timed;
                else if(text && state=="unavailable")verdict=State.Off;
                else if(!text && state=="native" && why!="") {
                    if(why=="missing")verdict=State.Missing;
                    else if(why!="absent_or_unsupported" && why!="not_loaded_or_unsupported" && reason!=null)verdict=State.Off;
                    if(why=="hook" || why=="imports")Hooks++;
                }
            }
        }
        if(verdict==State.Incomplete)reason=T("기록 형식 또는 수치 확인 필요","Check format or counts");
        if(verdict==State.Used)reason=T("가속 사용","Active");
        if(verdict==State.Timed)reason=Caption(verdict);
        if(verdict==State.Compared)reason=T("원본과 비교만 수행","Comparison only");
        if(text) {
            item.TextStatus=verdict;item.TextUses=n;item.TextReason=reason;
        } else {
            if(id=="PhotoMode")item.Task=route=="wic_icons"?T("시작 아이콘","Startup icons"):T("오버레이","Overlays");
            item.Cause=duplicate || repeated || d>0?null:why;item.Reported=true;item.Status=verdict;item.Uses=n;item.Checks=c;item.Reason=reason;
        }
        // Only normalized identifiers and counters can reach the shareable summary.
        string description=text && verdict==State.Idle?T("문자 변환 대상 없음","No eligible text"):Caption(verdict);
        string record=(text?"TEXT ":"")+id+(text?"":" / "+route)+"    "+description+
            "    "+state+(text?" · restored="+get("restored"):" · "+why)+
            "    used="+get("used")+" different="+get("different")+" checked="+get("checked");
        if(!text){item.Route=route;item.Record=record;}
        note.AppendLine(record);
    }
    static long Number(string line,string key) {
        long n;
        return Count(Regex.Match(line,@"\b"+key+@"=(\S+)").Groups[1].Value,out n)?n:-1;
    }
    void Problem(Entry item) {
        item.Status=State.Error;item.Reason=T("오류 또는 기록 불일치","Error or conflicting records");Failures++;
    }
    // Wheeler has two accelerated steps. SUITE_COMPAT reports the icons that were prepared early, and these
    // records report the color conversion, which also runs when no icon was prepared.
    void Pixels(Func<string,string[]> find,StringBuilder note) {
        var item=items.First(x=>x.Id=="Wheeler");
        var image=find("PIXIMAGE1");var line=find("PIXLINE1");var end=find("PIXEND1");
        if(image.Length+line.Length+end.Length==0 || item.Status==State.Error)return;
        if(image.Length>1 || line.Length>1 || end.Length>1){Problem(item);return;}
        // calls pixels compared fast failed mismatch skip ns
        Func<string[],long[]> read=rows=>{
            var match=rows.Length==0?Match.Empty:Regex.Match(rows[0],@"\bPIX(?:IMAGE|LINE)1((?: \d+){8})\s*$");
            var parts=match.Groups[1].Value.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
            var values=new long[8];
            for(int i=0;i<8;i++)if(parts.Length!=8 || !Count(parts[i],out values[i]))return null;
            return values;
        };
        var icons=read(image);var spans=read(line);
        if(icons==null || spans==null || end.Length==0) {
            if(item.Status!=State.Used){item.Status=State.Incomplete;item.Reason=T("기록 형식 또는 수치 확인 필요","Check format or counts");}
        } else {
            if(icons[4]+icons[5]+spans[4]+spans[5]>0 || !Regex.IsMatch(end[0],@"\bPIXEND1 false \d+\s*$")){Problem(item);return;}
            long fast=icons[3]>0?icons[3]:spans[3],compared=icons[2]+spans[2];
            if(item.Status!=State.Used && item.Status!=State.Partial && item.Status!=State.Missing && item.Status!=State.Incomplete) {
                if(fast>0) {
                    // Keep the reason why the other step did not run, unless the game version leaves it out by design.
                    item.Status=item.Status==State.Off && !item.ExpectedSkip?State.Partial:State.Used;
                    item.Task=T("아이콘 색 변환","Icon colors");item.Uses=fast;item.Checks=compared;
                } else if(compared>0 && item.Status==State.Idle) {
                    item.Status=State.Compared;item.Checks=compared;
                }
            }
            note.AppendLine("Wheeler / pixels    used="+icons[3]+"+"+spans[3]+" different="+(icons[5]+spans[5])+" checked="+compared);
        }
        note.AppendLine("Wheeler    "+Caption(item.Status)+"    "+item.Evidence);
    }
    // The core marks both of these cases with the same reason: a hook that stayed in place, which is an error, and
    // a second thread, after which it only used the original. The result record of the feature tells them apart.
    // IMAGE_RESULT covers the svg and wic routes only, so an error of the wic_icons route of Photo Mode 3 stays.
    void SecondThread(Func<string,string[]> find,StringBuilder note) {
        foreach(var pair in new[]{new[]{"OARNames","OAR_NAMES_RESULT"},new[]{"OARRefresh","OAR_REFRESH_RESULT"},
            new[]{"Modex","MODEX_CELL_RESULT"},new[]{"Wheeler","IMAGE_RESULT"},new[]{"PhotoMode","IMAGE_RESULT"}}) {
            var item=items.First(x=>x.Id==pair[0]);var rows=find(pair[1]);
            if(item.Status!=State.Error || item.Cause!="lifetime" || item.Route!=routes[item.Id] || rows.Length!=1 ||
                Number(rows[0],"other")!=1 || Number(rows[0],"disable")!=0 ||
                pair[1]!="IMAGE_RESULT" && Number(rows[0],"different")!=0)continue;
            item.Status=item.Uses>0?State.Partial:State.Off;item.Cause="other_thread";Failures--;
            item.Reason=T("다른 작업과 겹쳐 원래 방식 사용","Shared with another thread");
            note.Replace(item.Record,item.Id+" / "+item.Route+"    "+Caption(item.Status)+"    "+item.Reason+
                "    used="+item.Uses+" different=0 checked="+item.Checks);
        }
    }
    static void Work(Entry item,long n,bool audit) {
        if(n<0)return;
        item.Status=audit?State.Compared:n>0?State.Used:State.Idle;
        item.Uses=audit?0:n;
        item.Reason=Explain("no_eligible_input");
    }
    static readonly Dictionary<string,string[]> Modules=new Dictionary<string,string[]> {
        {"RaceModelProbe",new[]{"RDF"}},{"KidIndex",new[]{"KID"}},{"CompassWait",new[]{"CNO"}},
        {"SkyPatcherForms",new[]{"SkyPatcher"}},{"FclCompletion",new[]{"FCL"}},
        {"WheelerPixels",new[]{"Wheeler"}},{"ModexCells",new[]{"Modex"}},{"Images",new[]{"PhotoMode"}},
        {"PgRules",new[]{"PGLite"}},{"MenuFaces",new[]{"MenuFonts"}},{"LiveWalk",new[]{"CRDW","FolderLists"}},
        {"OarNameScan",new[]{"OARNames","OARRefresh"}},{"OarProjects",new[]{"OARBatch"}},
        {"MissingFiles",new[]{"MissingFiles"}},{"SteamInput",new[]{"SteamInput"}},
        {"AddressLists",new[]{"AddressLists"}},{"PluginMemory",new[]{"PluginMemory"}}
    };
    // These earlier integrations emit only start/finish records. Registration
    // alone, including exit protection, does not prove any work took place.
    public void Complete(string log,string pid,StringBuilder note,string launch) {
        var records=log.Split('\n').Where(l=>Regex.IsMatch(l,@"\b(KID_INDEX|KID_DONE|KID_FILTER|OAR_BATCH_START|OAR_BATCH|OAR_DONE|RDF_PROBE|RDF_RESULT|FCL_COMPLETION|FCL_DONE|CNO_WAIT|CNO_DONE|FORM1|FORMEND1|StartupForms|PIXIMAGE1|PIXLINE1|OAR_NAMES_RESULT|OAR_REFRESH_RESULT|MODEX_CELL_RESULT|IMAGE_RESULT|PIXEND1) ")).ToList();
        Func<string,string[]> find=key=>records.Where(l=>Regex.IsMatch(l,@"\b"+key+" ")).ToArray();
        SecondThread(find,note);
        Pixels(find,note);
        Action<string,string,string,string,string,string> inspect=(id,name,task,start,end,count)=>{
            bool kid=id=="KID",batch=id=="OARBatch",rdf=id=="RDF";
            var a=find(start);var b=find(end);
            var row=kid?items.First(x=>x.Id=="KID"):new Entry(id,name,task,true);
            if(kid && row.Reported) {
                if(b.Length>0 || a.Any(l=>l.Contains("installed=true")) ||
                   find("KID_FILTER").Any(l=>Number(l,"disable")!=0))Problem(row);
                return;
            }
            if(!kid)items.Add(row);
            if(a.Length>1 || (!batch && b.Length>1)){Problem(row);return;}
            if(a.Length==0){
                if(b.Length>0){row.Status=State.Incomplete;row.Reason=T("시작 기록 없음","Missing start record");}
                return;
            }
            string first=a[0];
            string skipped=Regex.Match(first,@"skipped=(\w+)").Groups[1].Value;
            if(skipped!=""){
                row.Cause=skipped;row.Reason=Explain(skipped)??T("조건 확인 필요","Check requirements");
                if(skipped=="absent"){row.Status=State.Missing;row.Reason=Explain("missing");}
                else if(skipped=="runtime" || skipped=="hook" || skipped=="no_unique_expression")row.Status=State.Off;
                return;
            }
            if(Regex.IsMatch(first,@"\binstalled=(false|0)\b")){
                row.Status=State.Off;row.Reason=Explain("hook");Hooks++;return;
            }
            row.Status=State.Incomplete;row.Reason=T("완료 기록 없음","Missing completion record");
            if(b.Length==0 || records.IndexOf(first)>=records.IndexOf(b[0]) || !Regex.IsMatch(first,@"\binstalled=(true|1)\b"))return;
            bool audit=Regex.IsMatch(first,@"\baudit=(true|1)\b");
            if(id!="CNO" && !audit && !Regex.IsMatch(first,@"\baudit=(false|0)\b"))return;
            if(batch) {
                var done=find("OAR_DONE");
                if(done.Length!=1)return;
                if(Number(done[0],"disable")!=0 || b.Any(l=>Number(l,"different")!=0)){Problem(row);return;}
            } else if(rdf) {
                if(Number(b[0],"different")!=0 || Number(b[0],"invalid")!=0){Problem(row);return;}
                if(Number(b[0],"released")!=Number(b[0],"hits"))return;
            } else if(Number(b[0],"disable")!=0 || kid && Number(b[0],"missed")!=0){Problem(row);return;}
            if(kid) {
                row.Task=T("키워드 인덱스","Keyword index");
                if(Number(b[0],"fallback")!=0) {
                    row.Status=State.Off;row.Reason=T("기본 처리로 복귀","Fell back to original");return;
                }
            }
            long n=Number(b[b.Length-1],count);
            if(n<0)return;
            if(n==0 && Regex.IsMatch(b[0],@"\breason=loaded_first\b")) {
                row.Status=State.Off;row.Cause="loaded_first";row.Reason=T("모드가 먼저 로드됨","The mod loaded first");return;
            }
            if(kid && (Number(b[0],"total")<n || Number(b[0],"candidates")<n)) {
                row.Reason=T("필터 통계가 불완전함","Incomplete filter counters");return;
            }
            Work(row,n,audit);
            if(kid && !audit && n==0 && Number(b[0],"candidates")>0){
                row.Status=State.Incomplete;row.Reason=T("채택된 항목 없음","No accepted items");
            }
        };
        inspect("KID","KID","","KID_INDEX","KID_DONE","accepted");
        inspect("CNO","Compass Navigation",T("대기 생략","Waits skipped"),"CNO_WAIT","CNO_DONE","skipped_waits");
        inspect("FCL","Faster Cell Lookup",T("대기 생략","Waits skipped"),"FCL_COMPLETION","FCL_DONE","skipped");
        inspect("RDF","RDF",T("모델 경로","Model paths"),"RDF_PROBE","RDF_RESULT","hits");
        inspect("OARBatch",T("OAR · 일괄 처리","OAR · batch"),T("중복 작업 생략","Batch skips"),"OAR_BATCH_START","OAR_BATCH","bypassed");
        var sky=new Entry("SkyPatcher","SkyPatcher",T("레코드 검색","Form lookups"),true);
        items.Add(sky);
        var opens=find("FORM1");var closes=find("FORMEND1");
        if(opens.Length>1 || closes.Length>1)Problem(sky);
        else if(opens.Length==1 && closes.Length==1 && Regex.IsMatch(opens[0],@"\bFORM1 "+pid+@" (true|false) \d+")) {
            var match=Regex.Match(closes[0],@"\bFORMEND1 ((?:\d+ ){10})(true|false) \d+ \d+\s*$");
            if(match.Success) {
                var fields=match.Groups[1].Value.Split(' ');
                long n;
                if(fields[7]!="0" || fields[8]!="0" || match.Groups[2].Value!="false")Problem(sky);
                else if(Count(fields[4],out n))Work(sky,n,opens[0].Contains(" true "));
            }
        } else if(opens.Length>0 || closes.Length>0){
            sky.Status=State.Incomplete;sky.Reason=T("실행 기록이 불완전함","Incomplete record");
        } else if(find("StartupForms").Any(l=>l.Contains("StartupForms idle:"))){
            sky.Reason=T("미감지 또는 연결 조건 불충족","Absent or incompatible");
        }
        if(items.Where(x=>x.Id=="OARRefresh" || x.Id=="OARNames").All(x=>x.Status==State.Missing)) {
            var batch=items.First(x=>x.Id=="OARBatch");
            if(batch.Status==State.Unknown) {batch.Status=State.Missing;batch.Reason=Explain("missing");}
        }
        // Runtime exclusions and older plugins can be recorded before SUITE_INIT1.
        foreach(Match marker in Regex.Matches(launch,@"\bSUITE_MODULE1 module=(\w+) (skipped_legacy=1|native=runtime_170104|callback_failed=1)\b")) {
            string module=marker.Groups[1].Value;
            string reason=marker.Groups[2].Value;
            string[] ids;
            if(!Modules.TryGetValue(module,out ids))continue;
            // An older standalone plugin can convert the colors while this core still prepares the icons.
            if(module=="WheelerPixels" && reason=="skipped_legacy=1" && items.First(x=>x.Id=="Wheeler").Reported)continue;
            foreach(var row in items.Where(x=>ids.Contains(x.Id))) {
                if(reason=="callback_failed=1" || row.Status!=State.Unknown)Problem(row);
                else {
                    row.Status=State.Off;
                    row.Cause=reason=="skipped_legacy=1"?"legacy":"runtime";
                    row.Reason=row.Cause=="legacy"?T("기존 플러그인과 중복","Existing plugin"):Explain("runtime");
                }
                if(!row.Extra && (row.Id!="KID" || row.Reported))note.AppendLine(row.Id+"    "+Caption(row.Status)+"    "+row.Evidence);
            }
        }
        foreach(var item in items.Where(x=>x.Extra || (x.Id=="KID" && !x.Reported)))note.AppendLine(item.Id+"    "+Caption(item.Status)+"    "+item.Evidence);
    }
}
