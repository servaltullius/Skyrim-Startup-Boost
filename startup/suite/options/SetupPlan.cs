using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

public sealed class SetupPlan {
    public readonly string Exe,Ini,Profile;
    public readonly CoreInstall Core;
    public readonly RunResults Report=new RunResults();
    public readonly int Mo,Us;
    public readonly string CoreError,OptionError,Busy,Stamp,Details,Log;
    public readonly string Facts; // The part of Details that never holds a path or a name: file hashes and parsed records.
    public readonly bool UndoOptions;
    public readonly bool KeptOrganizer;
    public readonly bool OldOrganizer; // ModOrganizer.exe is the boosted one of an earlier release.
    public readonly bool OwnIcon; // ModOrganizer.exe is the supported or the boosted program with a changed icon.
    public readonly List<string> Supported; // Null when the profile was not read.
    public bool RecommendStock {get{return Core!=null && Core.Runtime=="1.7.104";}}
    readonly string receipt,receiptHash;
    // An interrupted five-file install is not the four-file configuration.
    // The latter is recorded only after inspecting the installed files.
    string StockReceipt(string organizer) {
        return "SSB-USVFS-ONLY-1\n"+organizer+"\n"+String.Join("\n",
            Pins.Selected.Where(n=>n!="ModOrganizer.exe").OrderBy(n=>n,StringComparer.Ordinal)
            .Select(n=>n+" "+Pins.Trial[n]+" "+SetupIO.FileHash(Path.Combine(Path.GetDirectoryName(receipt),n))));
    }
    // A new icon changes the hash of ModOrganizer.exe but not the program, which Inspect has already checked.
    bool KeptReceipt() {
        var organizer=Regex.Match(File.ReadAllText(receipt),"\n([A-F0-9]{64})\n");
        return organizer.Success && receiptHash==SetupIO.Digest(SetupIO.Utf.GetBytes(StockReceipt(organizer.Groups[1].Value)));
    }
    public readonly bool LogWarning,BackupProblem;
    public readonly string[] FileIssues=new string[2];
    public bool OfferOptions {get{return OptionError==null && Mo+Us==0;}}
    public bool OfferUpdate {get{return OptionError==null && OldOrganizer;}} // Such a boost is complete, or OptionError says so.
    public bool CanStart(bool withOptions) {
        bool offer=OfferOptions || OfferUpdate;
        return Busy==null && Core!=null && (Mo+Us==0 || OptionError==null)
            && (Core.CanInstall || (Core.Active && withOptions && offer))
            && (!withOptions || offer);
    }
    static string T(string ko,string en){return SetupIO.T(ko,en);}
    public SetupPlan(string exe,string ini,string profile) {
        Exe=SetupIO.Safe(exe); Ini=ini; Profile=profile;
        var boost=new Boost(Exe);
        var root=Path.GetDirectoryName(Exe);
        receipt=Path.Combine(root,"SkyrimStartupBoost.backup-v1","usvfs-only.restore");
        var note=new StringBuilder();
        var facts=new StringBuilder();
        var state=new StringBuilder();
        try {Boost.Idle();}catch(Exception e){Busy=e.Message;}
        try {
            SetupIO.Need(ini!=null && profile!=null,T("인스턴스와 프로필을 선택하세요.","Choose an instance and profile."));
            Core=new CoreInstall(new Instance(Exe,ini),profile);
            CoreError=Core.Problem;
            state.AppendLine(Core.Stamp+" "+Core.Runtime);
        } catch(Exception e){CoreError=e.Message;}
        if(CoreError!=null)note.AppendLine(CoreError);
        if(Core!=null && Core.Roots!=null)Supported=RunResults.Find(Core.Roots,Core.Runtime);
        if(Core!=null)foreach(string program in Core.Programs){note.AppendLine(program);facts.AppendLine(program);}
        foreach(var n in Pins.Selected) {
            int group=n=="ModOrganizer.exe"?0:1;
            try {
                string file=Path.Combine(root,n);
                string h=SetupIO.FileHash(file);
                string backup=Path.Combine(root,"SkyrimStartupBoost.backup-v1",n);
                SetupIO.Safe(backup);
                string saved=SetupIO.Exists(backup)?SetupIO.FileHash(backup):null;
                state.AppendLine(n+" "+h+" "+saved);
                string boosted=Boost.Boosted(n,file,h);
                bool applied=boosted!=null,old=applied && boosted!=Pins.Trial[n];
                if(applied){if(n=="ModOrganizer.exe")Mo++;else Us++;}
                if(old)OldOrganizer=true;
                string label,original=applied?null:Boost.Original(n,file,h);
                if(applied || original!=null) {
                    label=!applied?Pins.OriginalNames[original]:old?T("적용 (이전판)","Applied (an earlier release)"):T("적용","Applied");
                    if(h!=(original??boosted)){label+=T(" (아이콘 등 변경)"," (edited, such as its icon)");OwnIcon=true;}
                } else {
                    string version=System.Diagnostics.FileVersionInfo.GetVersionInfo(file).FileVersion;
                    label=T("미지원","Unsupported")+" ("+(String.IsNullOrWhiteSpace(version)?T("버전 정보 없음","no version"):version)+")";
                }
                note.AppendLine(n+"    "+label+"    "+h);
                facts.AppendLine(n+"    "+label+"    "+h);
                if(!applied && original==null)
                    FileIssues[group]=T("지원 원본과 다름 · ","Unsupported original · ")+n;
                if((applied && saved==null) || (saved!=null && Boost.Original(n,backup,saved)==null)) {
                    BackupProblem=true;
                    throw new IOException(T("원본 백업 누락 또는 손상 · ","Missing or invalid backup · ")+n);
                }
            } catch(Exception e){FileIssues[group]=OptionError=e.Message;note.AppendLine(e.Message);}
        }
        try {
            int count=boost.Inspect();
            if(OptionError==null)UndoOptions=count>0;
            receiptHash=SetupIO.Exists(receipt)?SetupIO.FileHash(receipt):null;
            state.AppendLine(receiptHash??"-");
            if(receiptHash!=null && OptionError==null)UndoOptions=true;
            KeptOrganizer=count==4 && Mo==0 && Us==4 && receiptHash!=null && KeptReceipt();
            if(receiptHash!=null && !KeptOrganizer)
                OptionError=T("공용 설치 기록과 파일이 다릅니다. 백업을 확인하세요.","Shared files differ from the install record. Check backups.");
            else if(count>0 && count<5 && !KeptOrganizer)
                OptionError=T("MO2 가속이 일부만 적용됨 · 먼저 되돌리세요.","The MO2 boost is only partly installed · undo it first.");
            if(OptionError==null)boost.CanInstall();
        } catch(Exception e){OptionError=OptionError??e.Message;note.AppendLine(e.Message);}
        if(OptionError!=null)note.AppendLine(OptionError);
        if(BackupProblem)note.AppendLine(T("게임을 실행하지 마세요. 백업 폴더를 보존하고 배포자에게 같은 버전의 원본 복구를 요청하세요.",
            "Do not start the game. Preserve the backup folder and ask your pack maintainer to restore the same originals."));
        if(Busy!=null)note.AppendLine(Busy);
        Stamp=state.ToString();
        Log=Core!=null && Core.Enabled && !Core.Active?T("게임 가속의 상태를 확인하세요.","Check the game boost first."):
            T("확인 전 · 게임 가속을 켠 뒤 SKSE로 메뉴까지 실행하세요.","Pending · turn on the game boost, then launch SKSE to the menu.");
        if(Core!=null && Core.Active) {
            bool warning;
            var launch=new StringBuilder();
            Log=ReadLaunch(LogPath,Core.InstalledAt,launch,out warning,Core.Runtime,Report);
            LogWarning=warning;
            note.Append(launch);facts.Append(launch);
        }
        Details=note.ToString();
        Facts=facts.ToString();
    }
    public static string Pending {get{return T("확인 전 · SKSE로 메뉴까지 실행한 뒤 다시 확인하세요.","Pending · launch SKSE to the menu, then check again.");}}
    public static string LogPath {get{return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
        @"My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log");}}
    public static string ReadLog(string path,DateTime since,StringBuilder note) {
        bool warning;
        return InspectLog(path,since,note,out warning);
    }
    static string ReadReport(string path) {
        // The system Documents directory can be redirected to a synced volume. Logs are read-only.
        using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)){
            SetupIO.Need(file.Length<=16777216,"Unexpected log size");
            using(var reader=new StreamReader(file,SetupIO.Utf))return reader.ReadToEnd();
        }
    }
    static string InspectLog(string path,DateTime since,StringBuilder note,out bool warning,string runtime=null) {
        return ReadLaunch(path,since,note,out warning,runtime,new RunResults());
    }
    // From the core's first line to the menu line of the same process. 0 when either time is missing or damaged.
    static double MenuSeconds(string log,string pid) {
        const string time=@"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\][^\r\n]*\b";
        var from=Regex.Match(log,time+"SUITE_INIT1 disabled=0 pid="+pid+@"\b");
        if(!from.Success)return 0;
        var to=new Regex(time+"SUITE_MENU1 pid="+pid+@"\b").Match(log,from.Index+from.Length);
        TimeSpan a,b;
        var culture=System.Globalization.CultureInfo.InvariantCulture;
        if(!to.Success || !TimeSpan.TryParse(from.Groups[1].Value,culture,out a) || !TimeSpan.TryParse(to.Groups[1].Value,culture,out b))return 0;
        return (b<a?b-a+TimeSpan.FromDays(1):b-a).TotalSeconds; // The log has no date.
    }
    public static string ReadLaunch(string path,DateTime since,StringBuilder note,out bool warning,string runtime,RunResults report) {
        warning=false;
        report.Reset();
        var pending=Pending;
        try {
            if(!File.Exists(path) || File.GetLastWriteTimeUtc(path)<since)return pending;
            var stamp=File.GetLastWriteTime(path).ToString("MM-dd HH:mm")+" · ";
            var data=ReadReport(path);
            // Disabled launches write this single line before SKSE creates its banner or PID.
            if(data.Trim()=="SUITE_INIT1 disabled=1"){
                warning=true;
                return stamp+T("기록에서 게임 가속이 꺼져 있음 · 실행한 프로필과 INI를 확인하세요.",
                    "The record says the game boost was off. Check the profile and the INI.");
            }
            int start=data.LastIndexOf("ActiveStartupSuite v",StringComparison.Ordinal);
            // The installer and core are pinned together. Never report a
            // previous release as a successful launch of the installed pair.
            string build=Regex.Escape(Pins.Release.Split(' ')[0].Replace('.','-'));
            string versions=runtime==null?"(?:1-2-3-(?:[45689]|1[1-5])|"+build+")":build;
            if(start<0 || !Regex.IsMatch(data.Substring(start),"^ActiveStartupSuite v"+versions+@"(\s|$)"))return pending;
            var last=data.Substring(start);
            var game=Regex.Match(last,@"\bSUITE_RUNTIME version=([0-9.]+)\b");
            var init=Regex.Match(last,@"SUITE_INIT1 disabled=(\d+) pid=(\d+)\b");
            // Only 1.7.104 names its version, always before this line. A record without it is from another version.
            if(runtime!=null && (game.Success?game.Groups[1].Value!=runtime:init.Success && runtime=="1.7.104"))
                return T("다른 게임 버전의 기록 · 해당 프로필로 실행 후 다시 확인하세요.",
                    "Different game version. Launch the selected profile and refresh.");
            if(!init.Success)return pending;
            if(init.Groups[1].Value!="0"){warning=true;return stamp+T("실행 설정에서 게임 가속이 꺼져 있습니다.","Disabled at runtime.");}
            bool menu=Regex.IsMatch(last.Substring(init.Index),@"SUITE_MENU1 pid="+init.Groups[2].Value+@"\b");
            note.AppendLine().AppendLine(T("최근 실행 기록 · 프로필 공용 ","Last shared game log · ")+stamp+
                (menu?T("메뉴 도달","Menu reached"):T("메뉴 미확인","No menu marker")));
            // Exclude older launches and refuse a second initialization under one header.
            if(Regex.Matches(last,@"\bSUITE_INIT1\b").Count!=1){
                warning=true;return stamp+T("실행 기록이 겹칩니다. 게임 종료 후 다시 확인하세요.","Mixed launches. Close the game and refresh.");
            }
            int errors=Regex.IsMatch(last,@"KID_DONE .*(missed|disable)=[1-9]|callback_failed=1|\[E\]")?1:0;
            int suiteErrors=errors;
            // The loader has no PID. Require one start, the same date, runtime
            // and near-identical time. Never count rows from a previous session.
            var common=new HashSet<string>();
            var seen=new HashSet<string>();
            bool matched=false; // The loader log is from this launch.
            try {
                var loader=Path.Combine(Path.GetDirectoryName(path),"ActiveStartupSuite.Loader.log");
                if(File.Exists(loader) && File.GetLastWriteTimeUtc(loader)>=since) {
                    var data2=ReadReport(loader);
                    var a=Regex.Match(data.Substring(0,start),@"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\][^\r\n]*\z");
                    var starts=Regex.Matches(data2,@"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\] FasterSaveAndStartupLoading [^\r\n]*?runtime (\d+\.\d+\.\d+\.\d+)(?: \(0x[0-9a-fA-F]+\))?,");
                    if(a.Success && starts.Count==1 &&
                       Math.Abs((TimeSpan.Parse(a.Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture)-
                           TimeSpan.Parse(starts[0].Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture)).TotalSeconds)<1 &&
                       File.GetLastWriteTime(path).Date==File.GetLastWriteTime(loader).Date) {
                        if(runtime!=null && starts[0].Groups[2].Value!=runtime+".0") {
                            note.AppendLine(T("다른 게임 버전의 공용 로그입니다.","Shared log from a different runtime."));
                            return T("다른 게임 버전의 기록 · 해당 프로필로 실행 후 다시 확인하세요.",
                                "Different game version. Launch the selected profile and refresh.");
                        }
                        matched=true;
                        note.AppendLine(T("공통 가속 · 시작 시각을 대조한 Loader 기록 ","Common acceleration · time-matched Loader log ")+starts[0].Groups[1].Value);
                        foreach(string row in data2.Substring(starts[0].Index).Split('\n')) {
                            if(Regex.IsMatch(row,@"\b(MISMATCHES |pageErrors |iatTamper |mismatches=|anomalies=)[1-9]"))errors++;
                            var m=Regex.Match(row,@"\[(PluginFileMap|BSStringPoolFast|DynamicCastCache)\] SUMMARY at kDataLoaded: (on|off|OFF),.*checks (\d+), MISMATCHES (\d+)\b");
                            if(!m.Success)continue;
                            string id=m.Groups[1].Value;
                            bool bad=!seen.Add(id) || m.Groups[4].Value!="0" || Regex.IsMatch(row,@"(pageErrors|iatTamper) [1-9]");
                            bool used=!bad && m.Groups[2].Value=="on" && m.Groups[3].Value!="0" &&
                                Regex.IsMatch(row,id=="PluginFileMap"?@"\breads [1-9]\d*\b":@"\bhits ~?[1-9]\d*\b");
                            if(bad){common.Remove(id);errors++;}
                            if(used)common.Add(id);
                            note.AppendLine(id+"    "+(bad?T("비교 오류","Error"):used?T("작동 확인","Verified"):T("미확인","Unconfirmed"))+
                                "    checks="+m.Groups[3].Value+" different="+m.Groups[4].Value);
                        }
                        var taken=Regex.Match(data2.Substring(starts[0].Index),@"\[PluginFileMap\] import slot '\w+' is already hooked by ([^\r\n]+?) \(e\.g\.");
                        if(taken.Success && !seen.Contains("PluginFileMap")) {
                            string name=taken.Groups[1].Value;
                            report.Reader=Regex.IsMatch(name,@"\A[\w .+&'()-]{1,80}\.dll\z",RegexOptions.IgnoreCase)?name:T("다른 플러그인","another plugin");
                            note.AppendLine("PluginFileMap    "+T("맡김","Left to")+"    "+report.Reader);
                        }
                    }
                }
            } catch(Exception){common.Clear();seen.Clear();report.Reader=null;}
            // The core writes this line once and then does not start the loader. A loader log of the same launch contradicts it.
            int left=Regex.Matches(last,@"\bSUITE_MODULE1 module=DataLoader skipped_legacy=1\b").Count;
            report.Original=left==1 && !matched;
            if(left>0 && !report.Original) {
                common.Clear();seen.Clear();report.Reader=null;
                note.AppendLine(T("공통 가속 기록이 서로 맞지 않습니다.","The common acceleration records contradict each other."));
            }
            if(report.Original)note.AppendLine(T("공통 가속    ","Common acceleration    ")+RunResults.LeftToOriginal);
            else if(seen.Count+(report.Reader==null?0:1)<3)note.AppendLine(T("공통 가속 기록이 부족합니다. 같은 실행의 Loader 로그를 확인하세요.",
                "Incomplete common counts. Check the Loader log from this launch."));
            bool commonError=errors>suiteErrors;
            foreach(string row in last.Substring(init.Index).Split('\n'))
                if(row.Contains("SUITE_COMPAT ") || row.Contains("SUITE_TEXT "))report.AddRecord(row,note);
            report.Complete(last.Substring(init.Index),init.Groups[2].Value,note,last);
            errors+=report.Failures;
            note.AppendLine(T("기록 없는 기능은 판단할 수 없습니다. TEXT는 일부 문자 변환만 표시합니다.",
                "Unreported features are unknown. TEXT covers select conversions only."));
            report.Stamp=stamp.Substring(0,11);
            report.Menu=menu;
            if(menu)report.Seconds=MenuSeconds(last,init.Groups[2].Value);
            report.CommonCount=common.Count;
            report.Common=report.Original?RunResults.LeftToOriginal:seen.Count==0?T("미확인","?"):seen.Count+(report.Reader==null?0:1)<3?
                T(common.Count+"개 확인 · 일부 미확인",common.Count+" confirmed · incomplete"):common.Count+"/3";
            report.Warning=errors>0;
            if(errors>0){
                warning=true;
                report.WarningSource=commonError || report.Rows.Any(x=>x.Common && x.Failed)?T("공통 가속 오류","Common acceleration error"):
                    report.Failures>0?T("모드 처리 오류","Mod processing error"):T("게임 가속 기록 오류","Game boost log error");
                note.AppendLine(report.WarningSource);
                return stamp+T("오류 또는 비교 차이 · 저장을 멈추고 기록 보기를 확인하세요.","Difference or error · stop saving and check the record.");
            }
            if(!menu)return stamp+T("메뉴 미확인 · 게임을 종료한 뒤 다시 확인하세요.","No menu marker · refresh after exit.");
            int active=report.Active,conversions=report.Conversions,missed=report.Hooks;
            string count=report.CommonLabel;
            return stamp+T("메뉴 도달 · 공통 "+count+" · 모드 전용 "+active+" · 추가 연동 "+report.Extras+" · 문자 변환 "+conversions,
                     "Menu · common "+count+" · dedicated "+active+" · added "+report.Extras+" · text "+conversions)+
                   (missed>0?T(" · 연결 실패 "+missed," · failed "+missed):"");
        } catch(Exception){return T("로그를 읽을 수 없습니다. 게임 종료 후 다시 확인하세요.","Log unreadable. Close the game and refresh.");}
    }
    public static string OldClash {get{return T("RC 14까지는 FasterSaveAndStartupLoading 2.1.0과 Modex를 함께 켜면 메뉴 전에 게임이 꺼질 수 있습니다. 둘 다 쓴다면 FasterSaveAndStartupLoading을 끄세요.",
        "Up to RC 14, the game can close before the menu if FasterSaveAndStartupLoading 2.1.0 and Modex are both on. If you use both, turn off FasterSaveAndStartupLoading.");}}
    public string Execute(string action,bool options) {
        using(var mutex=new Mutex(false,@"Local\ActiveStartupSuite-USVFS-2P1")) {
            try {SetupIO.Need(mutex.WaitOne(0),T("다른 작업이 진행 중입니다.","Another operation is in progress."));}
            catch(AbandonedMutexException){}
            try {
                Boost.Idle();
                var next=new SetupPlan(Exe,Ini,Profile);
                SetupIO.Need(Stamp==next.Stamp,T("대상 파일이 바뀌었습니다. 다시 확인하세요.","Files changed. Refresh the preview."));
                var boost=new Boost(Exe);
                var core=next.Core;
                if(action=="restore-options" && next.UndoOptions) {
                    boost.Apply(false);
                    if(next.receiptHash!=null) {
                        SetupIO.Need(SetupIO.FileHash(next.receipt)==next.receiptHash,
                            T("설치 기록이 변경됐습니다. 다시 확인하세요.","Install record changed. Refresh."));
                        if(next.KeptOrganizer)File.Delete(next.receipt);
                        else File.Move(next.receipt,next.receipt+"."+Guid.NewGuid().ToString("N")+".previous");
                    }
                    return T("MO2와 USVFS 파일을 원본으로 복구했습니다.","The original MO2 and USVFS files are back.");
                }
                if(action=="restore-core" && core!=null && core.Undo) {
                    core.Restore();
                    if(core.SkipPrevious)return T("설치 기록을 정리했습니다. 이전판은 바꾸지 않았으니 MO2에서 확인하세요.",
                        "The install record is closed. The previous version was left alone, so check it in MO2.");
                    return (core.Shared || !core.OwnFolder ?
                        T("프로필의 모드 목록을 복구했습니다. 모드 폴더는 그대로 두었습니다.","The mod list is restored. The mod folder stays in place."):
                        T("프로필의 모드 목록과 모드 폴더를 설치 전 상태로 복구했습니다.","The mod list and the mod folder are back to how they were."))+
                        (core.Clashes?" "+OldClash:"");
                }
                bool forceRefresh=action=="install-all" && options && next.RecommendStock;
                SetupIO.Need((action=="install" || forceRefresh) && next.CanStart(options),T("대상을 다시 확인하세요.","Recheck the target."));
                bool created=core.CanInstall;
                if(created)core.Install();
                if(options) {
                    try {
                        bool keep=next.RecommendStock && !forceRefresh && !next.OfferUpdate;
                        boost.Apply(true,keep);
                        if(keep) {
                            try {SetupIO.Write(next.receipt,SetupIO.Utf.GetBytes(next.StockReceipt(SetupIO.FileHash(Exe))));}
                            catch {boost.Apply(false);throw;}
                        }
                    }
                    catch(Exception fault) {
                        if(created) {
                            var now=new CoreInstall(new Instance(Exe,Ini),Profile);
                            SetupIO.Need(now.Undo && now.Exact,T("게임 가속을 되돌려야 합니다 · ","The game boost needs to be undone · ")+fault.Message);
                            now.Restore();
                        }
                        throw;
                    }
                }
                if(options && next.OfferUpdate)return T("다음에 MO2를 열 때부터 새 ModOrganizer.exe를 씁니다. 더 할 일은 없습니다.",
                    "The new ModOrganizer.exe runs from the next time you open MO2. Nothing else to do.");
                return T("파일을 적용했습니다. 아래 결과를 확인하세요.","Changes written. Review the checks below.");
            } finally {mutex.ReleaseMutex();}
        }
    }
}
