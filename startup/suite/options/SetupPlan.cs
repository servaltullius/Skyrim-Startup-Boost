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
    public readonly int Mo,Us;
    public readonly string CoreError,OptionError,Busy,Stamp,Details,Log;
    public readonly bool UndoOptions;
    public readonly bool LogWarning,BackupProblem;
    public readonly string[] FileIssues=new string[2];
    public bool OfferOptions {get{return OptionError==null && Mo+Us==0;}}
    public bool CanStart(bool withOptions) {
        return Busy==null && Core!=null && (Mo+Us==0 || OptionError==null)
            && (Core.CanInstall || (Core.Active && withOptions && OfferOptions))
            && (!withOptions || OfferOptions);
    }
    static string T(string ko,string en){return SetupIO.T(ko,en);}
    public SetupPlan(string exe,string ini,string profile) {
        Exe=SetupIO.Safe(exe); Ini=ini; Profile=profile;
        var boost=new Boost(Exe);
        var root=Path.GetDirectoryName(Exe);
        var note=new StringBuilder();
        var state=new StringBuilder();
        var families=new HashSet<string>();
        try {Boost.Idle();}catch(Exception e){Busy=e.Message;}
        try {
            SetupIO.Need(ini!=null && profile!=null,T("인스턴스와 프로필을 선택하세요.","Choose an instance and profile."));
            Core=new CoreInstall(new Instance(Exe,ini),profile);
            CoreError=Core.Problem;
            state.AppendLine(Core.Stamp);
        } catch(Exception e){CoreError=e.Message;}
        if(CoreError!=null)note.AppendLine(CoreError);
        foreach(var n in Pins.Selected) {
            int group=n=="ModOrganizer.exe"?0:1;
            try {
                string h=SetupIO.FileHash(Path.Combine(root,n));
                string backup=Path.Combine(root,"SkyrimStartupBoost.backup-v1",n);
                SetupIO.Safe(backup);
                string saved=SetupIO.Exists(backup)?SetupIO.FileHash(backup):null;
                state.AppendLine(n+" "+h+" "+saved);
                bool applied=h==Pins.Trial[n];
                if(applied){if(n=="ModOrganizer.exe")Mo++;else Us++;}
                string label;
                if(!Pins.OriginalNames.TryGetValue(h,out label)) label=applied?T("적용","Applied"):T("미지원","Unsupported");
                note.AppendLine(n+"    "+label+"    "+h);
                if(!applied && !Pins.Originals[n].Contains(h))
                    FileIssues[group]=T("지원 원본과 다름 · ","Unsupported original · ")+n;
                if((applied && saved==null) || (saved!=null && !Pins.Originals[n].Contains(saved))) {
                    BackupProblem=true;
                    throw new IOException(T("원본 백업 누락 또는 손상 · ","Missing or invalid backup · ")+n);
                }
                if(n!="ModOrganizer.exe" && Pins.OriginalNames.TryGetValue(applied?saved??"":h,out label))families.Add(label);
            } catch(Exception e){FileIssues[group]=OptionError=e.Message;note.AppendLine(e.Message);}
        }
        try {
            int count=boost.Inspect();
            if(OptionError==null)UndoOptions=count>0;
            if(count>0 && count<5)
                OptionError=T("일부만 적용됨 · 먼저 공용 파일을 복구하세요.","Partial install · restore shared files first.");
            else if(families.Count!=1)
                OptionError=T("USVFS 원본 버전이 섞여 있습니다.","Mixed USVFS originals.");
            if(OptionError==null)boost.CanInstall();
        } catch(Exception e){OptionError=OptionError??e.Message;note.AppendLine(e.Message);}
        if(OptionError!=null)note.AppendLine(OptionError);
        if(BackupProblem)note.AppendLine(T("게임을 실행하지 마세요. 백업 폴더를 보존하고 배포자에게 같은 버전의 원본 복구를 요청하세요.",
            "Do not start the game. Preserve the backup folder and ask your pack maintainer to restore the same originals."));
        if(Busy!=null)note.AppendLine(Busy);
        Stamp=state.ToString();
        Log=Core!=null && Core.Enabled && !Core.Active?T("본체 상태를 확인하세요.","Check the core first."):
            T("확인 전 · 본체를 켠 뒤 SKSE로 메뉴까지 실행하세요.","Pending · launch SKSE to the menu with the core enabled.");
        if(Core!=null && Core.Active) {
            var path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
                        @"My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log");
            bool warning;
            Log=InspectLog(path,Core.InstalledAt,note,out warning);
            LogWarning=warning;
        }
        Details=note.ToString();
    }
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
    static string InspectLog(string path,DateTime since,StringBuilder note,out bool warning) {
        warning=false;
        var pending=T("확인 전 · SKSE로 메뉴까지 실행한 뒤 다시 확인하세요.","Pending · launch SKSE to the menu, then refresh.");
        try {
            if(!File.Exists(path) || File.GetLastWriteTimeUtc(path)<since)return pending;
            var stamp=File.GetLastWriteTime(path).ToString("MM-dd HH:mm")+" · ";
            var data=ReadReport(path);
            int start=data.LastIndexOf("ActiveStartupSuite v",StringComparison.Ordinal);
            if(start<0 || !Regex.IsMatch(data.Substring(start),@"^ActiveStartupSuite v1-2-3-4(\s|$)"))return pending;
            var last=data.Substring(start);
            var init=Regex.Match(last,@"SUITE_INIT1 disabled=(\d+) pid=(\d+)\b");
            if(!init.Success)return pending;
            if(init.Groups[1].Value!="0"){warning=true;return stamp+T("실행 설정에서 본체가 꺼져 있습니다.","Disabled at runtime.");}
            bool menu=Regex.IsMatch(last.Substring(init.Index),@"SUITE_MENU1 pid="+init.Groups[2].Value+@"\b");
            note.AppendLine().AppendLine(T("최근 실행 기록 · 프로필 공용 ","Last shared game log · ")+stamp+
                (menu?T("메뉴 도달","Menu reached"):T("메뉴 미확인","No menu marker")));
            int active=0,other=0,errors=0;
            foreach(string row in last.Split('\n')) {
                if(!row.Contains("SUITE_COMPAT ") && !row.Contains("SUITE_TEXT "))continue;
                var pairs=Regex.Matches(row,@"\b(feature|route|state|reason|checked|used|different|restored)=([a-zA-Z0-9_.-]+)")
                    .Cast<Match>().GroupBy(m=>m.Groups[1].Value).ToDictionary(g=>g.Key,g=>g.Last().Groups[2].Value);
                Func<string,string> get=k=>pairs.ContainsKey(k)?pairs[k]:"?";
                bool text=row.Contains("SUITE_TEXT ");
                string status=get("state"),why=get("reason");
                bool bad=Regex.IsMatch(why,@"^(error|mismatch)$") || Regex.IsMatch(status,@"^(error|mismatch)$") ||
                    Regex.IsMatch(get("different"),@"^[1-9]") || (text && get("restored")=="0");
                bool used=status=="active" && get("different")=="0" && !bad && Regex.IsMatch(get("used"),@"^[1-9]") &&
                    Regex.IsMatch(get("checked"),@"^[1-9]") && (text?get("restored")=="1":why=="applied");
                if(bad)errors++;
                if(!text){if(used)active++;else other++;}
                var result=bad?T("오류 · 로그 보존","Error · keep logs"):used?T("가속 사용","Used"):
                    status=="verified"?T("비교만 완료","Comparison only"):why=="missing"?T("대상 없음","Not installed"):
                    why=="unsupported"?T("미지원 · 기본 처리","Unsupported · original path"):
                    status=="native"?T("기본 처리","Original path"):T("사용 미확인","Unconfirmed");
                note.AppendLine((text?"TEXT ":"")+get("feature")+(text?"":" / "+get("route"))+"    "+result+
                    "    "+status+(text?" · restored="+get("restored"):" · "+why)+"    used="+get("used")+" different="+get("different"));
            }
            note.AppendLine(T("기록 없는 기능은 판단할 수 없습니다. TEXT는 일부 문자 변환만 표시합니다.",
                "Unreported features are unknown. TEXT covers select conversions only."));
            // The loader log has no PID. Only show a separate summary with a matching start time.
            try {
                var loader=Path.Combine(Path.GetDirectoryName(path),"ActiveStartupSuite.Loader.log");
                if(File.Exists(loader) && File.GetLastWriteTimeUtc(loader)>=since) {
                    var data2=ReadReport(loader);
                    var a=Regex.Match(data,@"\[(\d\d:\d\d:\d\d)\.\d+\].*ActiveStartupSuite v1-2-3-4");
                    var b=Regex.Match(data2,@"\[(\d\d:\d\d:\d\d)\.\d+\] FasterSaveAndStartupLoading");
                    if(a.Success && b.Success && a.Groups[1].Value==b.Groups[1].Value &&
                       File.GetLastWriteTime(path).Date==File.GetLastWriteTime(loader).Date) {
                        note.AppendLine(T("공통 가속 · 별도 Loader 기록 ","Shared acceleration · separate Loader log ")+b.Groups[1].Value);
                        foreach(string row in data2.Split('\n')) {
                            var m=Regex.Match(row,@"\[(PluginFileMap|BSStringPoolFast|DynamicCastCache)\] SUMMARY at kDataLoaded: (on|off),.*checks (\d+), MISMATCHES (\d+)");
                            if(!m.Success)continue;
                            bool bad=m.Groups[4].Value!="0" || Regex.IsMatch(row,@"(pageErrors|iatTamper) [1-9]");
                            if(bad)errors++;
                            note.AppendLine(m.Groups[1].Value+"    "+(bad?T("비교 오류","Error"):
                                m.Groups[2].Value=="on" && m.Groups[3].Value!="0"?T("작동 확인","Verified"):T("미확인","Unconfirmed"))+
                                "    checks="+m.Groups[3].Value+" different="+m.Groups[4].Value);
                        }
                    }
                }
            } catch(Exception){note.AppendLine(T("Loader 로그 읽기 실패","Loader log unavailable"));}
            if(errors>0){warning=true;return stamp+T("오류 또는 비교 차이 · 저장을 멈추고 상세 결과를 확인하세요.","Difference or error · stop saving and check details.");}
            return stamp+(menu?T("메뉴 도달","Menu reached"):T("초기화만 확인","Initialized only"))+
                (active+other==0?T(" · 연동 기록 없음"," · no integration data"):
                T(" · 모드 연동 가속 "+active+"건 / 그 외 "+other+"건"," · mod integrations "+active+" used / "+other+" other"));
        } catch(Exception){return T("로그를 읽을 수 없습니다. 게임 종료 후 다시 확인하세요.","Log unreadable. Close the game and refresh.");}
    }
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
                    return T("공용 파일을 원본으로 복구했습니다.","Restored shared originals.");
                }
                if(action=="restore-core" && core!=null && core.Undo) {
                    core.Restore();
                    if(core.SkipPrevious)return T("본체 기록 정리 완료 · 이전판은 변경하지 않았습니다. MO2에서 확인하세요.",
                        "Core rollback recorded · previous mod left unchanged. Check it in MO2.");
                    return core.Shared || !core.OwnFolder ?
                        T("프로필 복구 완료 · 본체 폴더는 그대로 두었습니다.","Profile restored · core folder left untouched."):
                        T("본체와 프로필을 설치 전 상태로 복구했습니다.","Core and profile restored.");
                }
                SetupIO.Need(action=="install" && next.CanStart(options),T("대상을 다시 확인하세요.","Recheck the target."));
                bool created=core.CanInstall;
                if(created)core.Install();
                if(options) {
                    try {boost.Apply(true);}
                    catch(Exception fault) {
                        if(created) {
                            var now=new CoreInstall(new Instance(Exe,Ini),Profile);
                            SetupIO.Need(now.Undo && now.Exact,T("본체 복구 필요 · ","Core needs recovery · ")+fault.Message);
                            now.Restore();
                        }
                        throw;
                    }
                }
                return T("파일을 적용했습니다. 아래 결과를 확인하세요.","Changes written. Review the checks below.");
            } finally {mutex.ReleaseMutex();}
        }
    }
}
