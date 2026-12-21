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
    public readonly bool KeptOrganizer;
    public bool RecommendStock {get{return Core!=null && Core.Runtime=="1.7.104";}}
    readonly string receipt,receiptHash;
    // An interrupted five-file install is not the four-file configuration.
    // The latter is recorded only after inspecting the installed files.
    string StockReceipt() {
        return "SSB-USVFS-ONLY-1\n"+SetupIO.FileHash(Exe)+"\n"+String.Join("\n",
            Pins.Selected.Where(n=>n!="ModOrganizer.exe").OrderBy(n=>n,StringComparer.Ordinal)
            .Select(n=>n+" "+Pins.Trial[n]+" "+SetupIO.FileHash(Path.Combine(Path.GetDirectoryName(receipt),n))));
    }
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
        receipt=Path.Combine(root,"SkyrimStartupBoost.backup-v1","usvfs-only.restore");
        var note=new StringBuilder();
        var state=new StringBuilder();
        var families=new HashSet<string>();
        try {Boost.Idle();}catch(Exception e){Busy=e.Message;}
        try {
            SetupIO.Need(ini!=null && profile!=null,T("인스턴스와 프로필을 선택하세요.","Choose an instance and profile."));
            Core=new CoreInstall(new Instance(Exe,ini),profile);
            CoreError=Core.Problem;
            state.AppendLine(Core.Stamp+" "+Core.Runtime);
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
            receiptHash=SetupIO.Exists(receipt)?SetupIO.FileHash(receipt):null;
            state.AppendLine(receiptHash??"-");
            if(receiptHash!=null && OptionError==null)UndoOptions=true;
            KeptOrganizer=count==4 && Mo==0 && Us==4 && receiptHash!=null &&
                receiptHash==SetupIO.Digest(SetupIO.Utf.GetBytes(StockReceipt()));
            if(receiptHash!=null && !KeptOrganizer)
                OptionError=T("공용 설치 기록과 파일이 다릅니다. 백업을 확인하세요.","Shared files differ from the install record. Check backups.");
            else if(count>0 && count<5 && !KeptOrganizer)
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
            Log=InspectLog(path,Core.InstalledAt,note,out warning,Core.Runtime);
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
    static string InspectLog(string path,DateTime since,StringBuilder note,out bool warning,string runtime=null) {
        warning=false;
        var pending=T("확인 전 · SKSE로 메뉴까지 실행한 뒤 다시 확인하세요.","Pending · launch SKSE to the menu, then refresh.");
        try {
            if(!File.Exists(path) || File.GetLastWriteTimeUtc(path)<since)return pending;
            var stamp=File.GetLastWriteTime(path).ToString("MM-dd HH:mm")+" · ";
            var data=ReadReport(path);
            int start=data.LastIndexOf("ActiveStartupSuite v",StringComparison.Ordinal);
            // The installer and core are pinned together. Never report a
            // previous release as a successful launch of the installed pair.
            string build=Regex.Escape(Pins.Release.Split(' ')[0].Replace('.','-'));
            string versions=runtime==null?"(?:1-2-3-[45]|"+build+")":build;
            if(start<0 || !Regex.IsMatch(data.Substring(start),"^ActiveStartupSuite v"+versions+@"(\s|$)"))return pending;
            var last=data.Substring(start);
            var init=Regex.Match(last,@"SUITE_INIT1 disabled=(\d+) pid=(\d+)\b");
            if(!init.Success)return pending;
            if(init.Groups[1].Value!="0"){warning=true;return stamp+T("실행 설정에서 본체가 꺼져 있습니다.","Disabled at runtime.");}
            bool menu=Regex.IsMatch(last.Substring(init.Index),@"SUITE_MENU1 pid="+init.Groups[2].Value+@"\b");
            note.AppendLine().AppendLine(T("최근 실행 기록 · 프로필 공용 ","Last shared game log · ")+stamp+
                (menu?T("메뉴 도달","Menu reached"):T("메뉴 미확인","No menu marker")));
            int active=0,conversions=0,errors=0,missed=0;
            var routes=new HashSet<string>();
            bool kid=last.Contains("KID_INDEX installed=true audit=false") &&
                Regex.IsMatch(last,@"KID_DONE .*accepted=[1-9]\d* missed=0 fallback=0 disable=0\b");
            if(kid)note.AppendLine(T("KID    키워드 인덱스 작동 확인","KID    keyword index verified"));
            if(Regex.IsMatch(last,@"KID_DONE .*(missed|disable)=[1-9]|callback_failed=1|\[E\]"))errors++;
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
                if(!routes.Add((text?"TEXT ":"MOD ")+get("feature")))errors++;
                if(used){if(text)conversions++;else active++;}
                if(why=="hook")missed++;
                var result=bad?T("오류 · 로그 보존","Error · keep logs"):used?T("가속 사용","Used"):
                    status=="verified"?T("비교만 완료","Comparison only"):why=="missing"?T("대상 없음","Not installed"):
                    status=="unused"?T("조건에 맞는 호출 없음","No eligible calls"):
                    status=="unavailable"?T("연결 조건 불충족","Incompatible import"):
                    why=="runtime"?T("이 게임 버전은 기본 처리","Original path on this game version"):
                    why=="memory"?T("메모리 여유 부족 · 기본 처리","Insufficient memory · original path"):
                    why=="worker"?T("작업 시작 실패 · 기본 처리","Worker failed · original path"):
                    why=="unready"?T("준비되지 않음 · 기본 처리","Not ready · original path"):
                    why=="hook"?T("연결 실패 · 기본 처리","Connection failed · original path"):
                    why=="unsupported_or_unready"?T("미지원 또는 준비 안 됨 · 기본 처리","Unsupported or not ready · original path"):
                    why=="unsupported"?T("미지원 · 기본 처리","Unsupported · original path"):
                    status=="native"?T("기본 처리","Original path"):T("사용 미확인","Unconfirmed");
                note.AppendLine((text?"TEXT ":"")+get("feature")+(text?"":" / "+get("route"))+"    "+result+
                    "    "+status+(text?" · restored="+get("restored"):" · "+why)+"    used="+get("used")+" different="+get("different"));
            }
            note.AppendLine(T("기록 없는 기능은 판단할 수 없습니다. TEXT는 일부 문자 변환만 표시합니다.",
                "Unreported features are unknown. TEXT covers select conversions only."));
            // The loader has no PID. Require one start, the same date, runtime
            // and near-identical time. Never count rows from a previous session.
            var common=new HashSet<string>();
            var seen=new HashSet<string>();
            try {
                var loader=Path.Combine(Path.GetDirectoryName(path),"ActiveStartupSuite.Loader.log");
                if(File.Exists(loader) && File.GetLastWriteTimeUtc(loader)>=since) {
                    var data2=ReadReport(loader);
                    var a=Regex.Match(data.Substring(0,start),@"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\][^\r\n]*\z");
                    var starts=Regex.Matches(data2,@"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\] FasterSaveAndStartupLoading [^\r\n]*?runtime (\d+\.\d+\.\d+\.\d+)(?: \(0x[0-9a-fA-F]+\))?,");
                    if(a.Success && starts.Count==1 && (runtime==null || starts[0].Groups[2].Value==runtime+".0") &&
                       Math.Abs((TimeSpan.Parse(a.Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture)-
                           TimeSpan.Parse(starts[0].Groups[1].Value,System.Globalization.CultureInfo.InvariantCulture)).TotalSeconds)<1 &&
                       File.GetLastWriteTime(path).Date==File.GetLastWriteTime(loader).Date) {
                        note.AppendLine(T("공통 가속 · 시작 시각을 대조한 Loader 기록 ","Common acceleration · time-matched Loader log ")+starts[0].Groups[1].Value);
                        foreach(string row in data2.Substring(starts[0].Index).Split('\n')) {
                            if(Regex.IsMatch(row,@"\b(MISMATCHES|pageErrors|iatTamper) [1-9]"))errors++;
                            var m=Regex.Match(row,@"\[(PluginFileMap|BSStringPoolFast|DynamicCastCache)\] SUMMARY at kDataLoaded: (on|off),.*checks (\d+), MISMATCHES (\d+)\b");
                            if(!m.Success)continue;
                            string id=m.Groups[1].Value;
                            bool bad=!seen.Add(id) || m.Groups[4].Value!="0" || Regex.IsMatch(row,@"(pageErrors|iatTamper) [1-9]");
                            bool used=!bad && m.Groups[2].Value=="on" && m.Groups[3].Value!="0" &&
                                Regex.IsMatch(row,id=="PluginFileMap"?@"\breads [1-9]\d*\b":@"\bhits ~?[1-9]\d*\b");
                            if(bad)errors++;
                            if(used)common.Add(id);
                            note.AppendLine(id+"    "+(bad?T("비교 오류","Error"):used?T("작동 확인","Verified"):T("미확인","Unconfirmed"))+
                                "    checks="+m.Groups[3].Value+" different="+m.Groups[4].Value);
                        }
                    }
                }
            } catch(Exception){common.Clear();seen.Clear();}
            if(seen.Count<3)note.AppendLine(T("공통 가속 기록이 부족합니다. 같은 실행의 Loader 로그를 확인하세요.",
                "Incomplete common counts. Check the Loader log from this launch."));
            if(errors>0){warning=true;return stamp+T("오류 또는 비교 차이 · 저장을 멈추고 상세 결과를 확인하세요.","Difference or error · stop saving and check details.");}
            if(!menu)return stamp+T("메뉴 미확인 · 게임을 종료한 뒤 다시 확인하세요.","No menu marker · refresh after exit.");
            if(kid)active++;
            string count=seen.Count==0?T("미확인","?"):common.Count+"/3";
            return stamp+T("메뉴 도달 · 공통 "+count+" · 모드 전용 "+active+" · 문자 변환 "+conversions,
                     "Menu · common "+count+" · mod-specific "+active+" · text "+conversions)+
                   (missed>0?T(" · 연결 실패 "+missed," · failed "+missed):"");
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
                    if(next.receiptHash!=null) {
                        SetupIO.Need(SetupIO.FileHash(next.receipt)==next.receiptHash,
                            T("설치 기록이 변경됐습니다. 다시 확인하세요.","Install record changed. Refresh."));
                        if(next.KeptOrganizer)File.Delete(next.receipt);
                        else File.Move(next.receipt,next.receipt+"."+Guid.NewGuid().ToString("N")+".previous");
                    }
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
                bool forceRefresh=action=="install-all" && options && next.RecommendStock;
                SetupIO.Need((action=="install" || forceRefresh) && next.CanStart(options),T("대상을 다시 확인하세요.","Recheck the target."));
                bool created=core.CanInstall;
                if(created)core.Install();
                if(options) {
                    try {
                        bool keep=next.RecommendStock && !forceRefresh;
                        boost.Apply(true,keep);
                        if(keep) {
                            try {SetupIO.Write(next.receipt,SetupIO.Utf.GetBytes(next.StockReceipt()));}
                            catch {boost.Apply(false);throw;}
                        }
                    }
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
