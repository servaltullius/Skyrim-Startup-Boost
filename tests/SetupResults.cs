// Compile with Framework64 csc /codepage:65001 /r:<Full setup EXE>.
// Run beside that EXE with a new scratch directory as the only argument.
using System;
using System.IO;
using System.Linq;
using System.Text;
using State=RunResults.State;

static class SetupResultsTests {
    // The helper ignores the log of any other core, so the record names the core inside the tested EXE.
    static readonly string Banner="ActiveStartupSuite v"+CoreInstall.Name.Split(' ')[5].Replace('.','-');
    static string log,summary;
    static StringBuilder detail;
    static bool warning;
    static int checks;
    static void Require(bool ok,string why) {
        checks++;
        if(!ok)throw new Exception(why+" / "+summary);
    }
    static RunResults Read(string rows,bool menu=true) {
        var report=new RunResults();
        File.WriteAllText(log,"[10:15:01.001] [1] [I] "+Banner+"\n"+
            "SUITE_INIT1 disabled=0 pid=7401\n"+rows+"\nSUITE_MENU1 pid="+(menu?7401:5)+"\n");
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,detail=new StringBuilder(),out warning,"1.6.1170",report);
        return report;
    }
    static RunResults.Entry Get(this RunResults r,string name){return r.Rows.Single(row=>row.Id==name);}
    // Wheeler converts icon colors apart from the early icons that SUITE_COMPAT counts. Both launches below are real.
    static void Pixels(string idle) {
        const string image="PIXIMAGE1 67 17563648 16 51 0 0 0 6984500",line="PIXLINE1 32390 7180298 1055 31335 0 0 0 2348300",end="PIXEND1 false 0";
        string pixels=image+"\n"+line+"\n"+end+"\n";
        var r=Read(pixels+idle);
        Require(r.Get("Wheeler").Status==State.Used && r.Get("Wheeler").Uses==51 && r.Active==1 && !warning,"Icon colors without early icons");
        Require(r.Diagnostics().Contains("아이콘 색 변환  ·  51회") && detail.ToString().Contains("Wheeler    가속 사용"),"Icon colors in the record");
        r=Read(pixels+idle.Replace("native reason=no_eligible_input checked=0 used=0","active reason=applied checked=61 used=1829"));
        Require(r.Get("Wheeler").Uses==1829 && r.Get("Wheeler").Task=="아이콘" && r.Active==1,"Early icons keep their own count");
        r=Read(pixels+idle.Replace("no_eligible_input","memory"));
        Require(r.Get("Wheeler").Status==State.Partial && r.Get("Wheeler").NeedsReview && r.Get("Wheeler").Guidance.Contains("메모리 부족"),"Early icons skipped for memory");
        r=Read(pixels+idle.Replace("no_eligible_input","runtime"));
        Require(r.Get("Wheeler").Status==State.Used && r.Get("Wheeler").Uses==51 && r.ReviewCount==0 && r.Active==1,"Early icons are left out on 1.5.97");
        r=Read(pixels+idle.Replace("no_eligible_input","unsupported"));
        Require(r.Get("Wheeler").Status==State.Partial && r.ReviewCount==0,"Only the colors are supported");
        r=Read(pixels.Replace(" 16 51 "," 9 0 ").Replace(" 1055 31335 "," 900 0 ")+idle);
        Require(r.Get("Wheeler").Status==State.Compared && r.Active==0,"Only compared");
        r=Read(pixels.Replace(" 16 51 "," 9 0 ")+idle);
        Require(r.Get("Wheeler").Uses==31335,"Few icons, drawn faster");
        r=Read(pixels.Replace(" 16 51 "," 0 0 ").Replace(" 1055 31335 "," 0 0 ")+idle);
        Require(r.Get("Wheeler").Status==State.Idle,"No icons at all");
        foreach(string bad in new[]{pixels.Replace(" 51 0 0 "," 51 0 1 "),pixels.Replace(" 51 0 0 "," 51 1 0 "),pixels.Replace(" 31335 0 0 "," 31335 0 1 "),
                                    pixels.Replace("false 0","true 0"),pixels+image+"\n"}) {
            r=Read(bad+idle);
            Require(warning && r.Get("Wheeler").Failed && r.Active==0,"Wrong icon colors accepted");
        }
        foreach(string bad in new[]{image+"\n"+line+"\n",image+"\n"+end+"\n",pixels.Replace(" 6984500",""),pixels.Replace("17563648","x")}) {
            r=Read(bad+idle);
            Require(!warning && r.Get("Wheeler").Status==State.Incomplete && r.Active==0,"Broken icon record accepted");
        }
        // A record that contradicts itself stays open even when the colors look fine.
        foreach(string bad in new[]{"active reason=missing checked=61 used=1829","native reason=no_eligible_input checked=0 used=3","native reason=? checked=0 used=0"}) {
            r=Read(pixels+idle.Replace("native reason=no_eligible_input checked=0 used=0",bad));
            Require(r.Get("Wheeler").Status==State.Incomplete && r.Active==0,"Contradicting early icon record accepted");
        }
        const string legacy="SUITE_MODULE1 module=WheelerPixels skipped_legacy=1\n";
        r=Read(legacy+idle.Replace("native reason=no_eligible_input checked=0 used=0","active reason=applied checked=61 used=1829"));
        Require(!warning && r.Get("Wheeler").Uses==1829,"An older pixel plugin beside the early icons is not an error");
        Require(Read(idle+"\nSUITE_MODULE1 module=WheelerPixels callback_failed=1").Get("Wheeler").Failed && warning,"A failed pixel module");
    }
    // A second thread sends the rest of the work to the mod's own code. The core reports it like a hook that stayed in place.
    static void SecondThread() {
        const string names="SUITE_COMPAT feature=OARNames route=first_match state=error reason=lifetime checked=16 used=900 different=0",
            end="OAR_NAMES_RESULT loops=121 visits=26721 checked=16 skipped=900 possible=9000 largest=1719 fallback=0 different=0 other=1 disable=0";
        var r=Read(names+"\n"+end);
        Require(!warning && r.ReviewCount==0 && r.Get("OARNames").Status==State.Partial && r.Get("OARNames").Uses==900 &&
            r.Get("OARNames").Guidance.Contains("할 일은 없습니다") && detail.ToString().Contains("다른 작업과 겹쳐"),"A second thread is not an error");
        Require(!detail.ToString().Contains("오류") && !detail.ToString().Contains("lifetime"),"The record still calls a second thread an error");
        r=Read((names+"\n"+end).Replace("used=900","used=0"));
        Require(!warning && r.ReviewCount==0 && r.Get("OARNames").Status==State.Off && r.Active==0,"A second thread before any use");
        r=Read(names.Replace("OARNames route=first_match","OARRefresh route=sort")+"\nOAR_REFRESH_RESULT visits=9 eligible=9 checked=9 different=0 other=1 disable=0");
        Require(!warning && r.ReviewCount==0 && r.Get("OARRefresh").Status==State.Partial,"A second thread in the sort");
        foreach(string bad in new[]{names,names+"\n"+end.Replace("disable=0","disable=5"),names+"\n"+end.Replace("other=1","other=0"),names+"\n"+end+"\n"+end,
                names+"\n"+end.Replace("different=0","different=1"),names.Replace("different=0","different=1")+"\n"+end,names+"\n"+names+"\n"+end,
                names+"\nOAR_NAMES_RESULT busy=1 disable=0",names.Replace("lifetime","error")+"\n"+end,
                names+"\n"+end.Replace(" different=0",""),names+"\n"+end.Replace("different=0","different=x")}) {
            r=Read(bad);
            Require(warning && r.Get("OARNames").Failed && r.ReviewCount==1,"A real problem hidden as a second thread");
        }
        const string cells="MODEX_CELL_RESULT visits=90 eligible=80 used=70 checked=10 records=900 named=800 different=0 other=1 disable=0 sequence=1cc94d810c1d0693",
            pictures="IMAGE_RESULT ready=1 other=1 disable=0";
        foreach(var x in new[]{new[]{"Modex","cell_stream",cells},new[]{"Wheeler","svg",pictures},new[]{"PhotoMode","wic",pictures}}) {
            string row="SUITE_COMPAT feature="+x[0]+" route="+x[1]+" state=error reason=lifetime checked=10 used=70 different=0";
            r=Read(row+"\n"+x[2]);
            Require(!warning && r.ReviewCount==0 && r.Get(x[0]).Shared && r.Get(x[0]).Uses==70,x[0]+" with a second thread");
            foreach(string bad in new[]{row,row+"\n"+x[2].Replace("disable=0","disable=1"),row+"\n"+x[2].Replace("other=1","other=0"),
                    row.Replace("different=0","different=1")+"\n"+x[2],row+"\n"+x[2].Split(' ')[0]+" busy=1 disable=0"})
                Require(Read(bad).Get(x[0]).Failed && warning,x[0]+" hides a real problem");
        }
        // The startup icons of Photo Mode 3 leave their hook earlier. IMAGE_RESULT says nothing about that hook.
        const string early="SUITE_COMPAT feature=PhotoMode route=wic_icons state=error reason=lifetime checked=8 used=60 different=0\n",
            wheel="SUITE_COMPAT feature=Wheeler route=svg state=error reason=lifetime checked=10 used=70 different=0\n";
        r=Read(early+wheel+pictures);
        Require(warning && r.Get("PhotoMode").Failed && r.Get("Wheeler").Shared && r.ReviewCount==1,"A second thread in Wheeler hides a hook that stayed in Photo Mode");
        Require(detail.ToString().Contains("PhotoMode / wic_icons    오류") && !detail.ToString().Contains("Wheeler / svg    오류"),"The record mixes up the two features");
        const string colors="PIXIMAGE1 67 17563648 16 51 0 0 0 6984500\nPIXLINE1 32390 7180298 1055 31335 0 0 0 2348300\nPIXEND1 false 0\n",
            icons="SUITE_COMPAT feature=Wheeler route=svg state=error reason=lifetime checked=0 used=0 different=0\n";
        r=Read(colors+icons+pictures);
        Require(!warning && r.ReviewCount==0 && r.Get("Wheeler").Status==State.Partial && r.Get("Wheeler").Uses==51,"The icon colors still count");
        r=Read(colors+icons.Replace("used=0","used=70")+pictures);
        Require(!warning && r.Get("Wheeler").Shared && r.Get("Wheeler").Uses==70,"Early icons keep their own count beside a second thread");
    }
    // The features that serve the game itself share the row of the common boost. All five rows are from one real launch, without CRDW.
    static void Common(string kid) {
        const string end=" state=active reason=applied ",none=" state=native reason=";
        var rows=new[]{"SUITE_COMPAT feature=AddressLists route=versiondb"+end+"checked=0 used=10283184 different=0",
            "SUITE_COMPAT feature=SteamInput route=SteamInput006"+end+"checked=0 used=3 different=0",
            "SUITE_COMPAT feature=FolderLists route=FindFirstFileA"+end+"checked=158 used=19154 different=0",
            "SUITE_COMPAT feature=MissingFiles route=GetFileAttributesExA"+end+"checked=615 used=383855 different=0",
            "SUITE_COMPAT feature=PluginMemory route=small_blocks"+end+"checked=0 used=19311339 different=0"};
        Func<string,string> row=id=>rows.Single(x=>x.Contains("feature="+id+" "));
        Func<string,string,string> native=(id,why)=>row(id).Substring(0,row(id).IndexOf(end))+none+why+" checked=0 used=0 different=0";
        var r=Read(String.Join("\n",rows)+"\n"+kid);
        Require(!warning && r.ReviewCount==0 && r.Active==1 && r.Extras==0,"The common features are not mods");
        Require(String.Join(",",r.CommonWork)=="폴더 목록 읽기,없는 파일 확인,Steam 입력 시작,주소 목록 메모리,모드 메모리","Common features at work");
        Require(r.Get("MissingFiles").Uses==383855 && r.Diagnostics().Contains("없는 파일 확인  ·  383,855회"),"Their counts in the copied record");
        Require(Read(String.Join("\n",rows)).Worked && r.Worked,"Common features alone are work");
        foreach(var x in new[]{"MissingFiles game_path","MissingFiles overwrite","MissingFiles imports","MissingFiles changes","FolderLists imports","FolderLists search","SteamInput imports","SteamInput caller",
                "AddressLists notification","PluginMemory build","PluginMemory memory"}) {
            var part=x.Split(' ');var e=Read(native(part[0],part[1])).Get(part[0]);
            Require(!warning && e.Status==State.Off && !e.NeedsReview && e.Reason!=null && e.Guidance.Contains("할 일은 없습니다"),"A common feature that stayed off, "+x);
        }
        r=Read(native("SteamInput","runtime"));
        Require(r.ReviewCount==0 && r.Get("SteamInput").ExpectedSkip && r.Get("SteamInput").Guidance.Contains("이 게임 버전에는") && r.Hooks==0,"Steam Input on 1.5.97");
        foreach(var id in new[]{"FolderLists","MissingFiles","SteamInput","AddressLists","PluginMemory"}) {
            Require(Read(native(id,"no_eligible_input")).Get(id).Status==State.Idle,"Nothing to do for "+id);
            Require(Read(native(id,"new_reason")).Get(id).NeedsReview && Read(row(id).Replace("route=","route=x")).Get(id).NeedsReview,"A record that this Setup does not know, "+id);
            r=Read(row(id).Replace("active reason=applied","mismatch reason=comparison").Replace("different=0","different=1"));
            Require(warning && r.Get(id).Failed && r.WarningSource=="공통 가속 오류" && summary.Contains("저장을 멈추고"),"A difference in "+id);
            Require(Read("SUITE_MODULE1 module="+(id=="FolderLists"?"LiveWalk":id)+" callback_failed=1").Get(id).Failed && warning,"A failed "+id);
            r=Read(kid);
            Require(!warning && r.ReviewCount==0 && r.Get(id).Status==State.Unknown && r.Get(id).Guidance.Contains("설정에서 껐거나"),"No record of "+id);
        }
        r=Read(native("SteamInput","timed"));
        Require(r.Get("SteamInput").Status==State.Timed && !r.Get("SteamInput").NeedsReview && !(r.Get("SteamInput").Guidance+r.Diagnostics()+detail).Contains("비교"),"A timed call was not compared");
        Require(Read(native("MissingFiles","timed")).Get("MissingFiles").NeedsReview,"Only Steam Input is timed");
        // The first answers are always checked, so none at all means a broken record.
        Require(Read(row("MissingFiles").Replace("checked=615","checked=0")).Get("MissingFiles").NeedsReview,"Answers that nothing checked");
        Require(Read(row("FolderLists").Replace("checked=158","checked=0")).Get("FolderLists").NeedsReview,"Folders that nothing checked");
        // Beside CRDW the game reads no folder itself, and the core speeds up CRDW instead.
        r=Read(native("FolderLists","no_eligible_input")+"\n"+row("FolderLists").Replace("FolderLists","CRDW"));
        Require(!warning && r.ReviewCount==0 && r.Get("CRDW").Status==State.Used && r.CommonWork.Count==0 && r.Get("FolderLists").Guidance.Contains("CRDW"),"CRDW reads the folders");
        r=Read("SUITE_MODULE1 module=LiveWalk callback_failed=1");
        Require(warning && r.Get("CRDW").Failed && r.Get("FolderLists").Failed,"One module reads the folders for both");
        // The window, the record and the copied text give the same number.
        r=Read(String.Join("\n",rows)+"\n"+kid);
        Require(r.CommonLabel=="5개 확인 · 일부 미확인" && summary.Contains("공통 5개 확인 · 일부 미확인 · 모드 전용 1"),"Without the loader's record: "+summary);
        r.CommonCount=3;r.Common="3/3";
        Require(r.CommonLabel=="8","All eight common features: "+r.CommonLabel);
        r.CommonCount=2;r.Common="2/3";r.Reader="StreamCeilingFix.dll";
        Require(r.CommonLabel=="7","File reads that belong to another plugin: "+r.CommonLabel);
        r=Read(row("MissingFiles").Replace("active reason=applied checked=615 used=383855","verified reason=audit checked=16354 used=0"));
        Require(r.Get("MissingFiles").Status==State.Compared && r.CommonWork.Count==0 && r.OnlyCompared,"An audit is no acceleration");
    }
    // Only a file in SKSE\Plugins counts, from any provider, and RDF needs both of its files.
    static void Supported(string root) {
        Func<string,string,string> mod=(name,file)=>{
            var path=Path.Combine(root,name,file);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllText(path,"");
            return Path.Combine(root,name);
        };
        var modex=mod("Modex",@"SKSE\Plugins\modex.DLL");
        var loose=mod("Loose","KID.dll");
        var race=mod("Race",@"SKSE\Plugins\RaceSwapper.dll");
        var paper=mod("PG",@"SKSE\Plugins\PGLite.dll");
        summary="supported";
        Require(String.Join(",",RunResults.Find(new[]{modex,modex,loose,race,Path.Combine(root,"Gone")},"1.6.1170"))=="Modex","Files of enabled mods");
        Require(String.Join(",",RunResults.Find(new[]{race,paper},"1.6.1170"))=="PGLite,RDF","RDF needs PGLite");
        var compass=mod("CNO",@"SKSE\Plugins\CompassNavigationOverhaul.dll");
        Require(String.Join(",",RunResults.Find(new[]{compass},"1.6.1170"))=="Compass Navigation","Compass on 1.6.1170");
        Require(String.Join(",",RunResults.Find(new[]{compass,race,paper},"1.7.104"))=="PGLite,RDF","Listed a mod that 1.7.104 never accelerates");
        var known=RunResults.Targets.SelectMany(t=>t.Skip(1)).Distinct().Select(dll=>mod("All",@"SKSE\Plugins\"+dll)).Last();
        foreach(var game in new[]{"1.5.97","1.6.1170",null})Require(RunResults.Find(new[]{known},game).Count==RunResults.Targets.Length,"Every supported mod on "+game);
        Require(String.Join(",",RunResults.Find(new[]{known},"1.7.104"))=="Modex,KID,Photo Mode,CRDW,PGLite,SKSE Menu Framework,Wheeler,Open Animation Replacer,Faster Cell Lookup,RDF","Mods that 1.7.104 can accelerate");
        Require(RunResults.Find(new string[0],"1.6.1170").Count==0,"Nothing supported");
    }
    // Another plugin can own the game's file reads before the loader starts. A new launch would not change that.
    static void FileReads(string root,string kid) {
        const string start="[10:15:01.000] FasterSaveAndStartupLoading v1 runtime 1.6.1170.0, start\n",
            strings="[BSStringPoolFast] SUMMARY at kDataLoaded: on, CI 9 (hits 7), checks 5, MISMATCHES 0\n",
            casts="[DynamicCastCache] SUMMARY at kDataLoaded: on, hits ~21, checks 4, MISMATCHES 0\n",
            files="[PluginFileMap] SUMMARY at kDataLoaded: on, reads 3, checks 1, MISMATCHES 0, pageErrors 0, iatTamper 0\n";
        Func<string,string> taken=name=>"[PluginFileMap] import slot 'fread' is already hooked by "+name+" (e.g. SLOPPY/StreamCeilingFix or another plugin): PluginFileMap disabled cleanly to avoid conflict\n";
        Func<string,RunResults> read=rows=>{
            File.WriteAllText(Path.Combine(root,"ActiveStartupSuite.Loader.log"),start+rows);
            return Read(kid);
        };
        var r=read(files+strings+casts);
        Require(!warning && r.Common=="3/3" && r.CommonDone && r.Reader==null,"All common features");
        Require(summary.Contains("공통 3/3 · 모드 전용"),"The summary of an older core: "+summary);
        const string absent="SUITE_COMPAT feature=MissingFiles route=GetFileAttributesExA state=active reason=applied checked=3 used=9 different=0";
        File.WriteAllText(Path.Combine(root,"ActiveStartupSuite.Loader.log"),start+files+strings+casts);
        r=Read(kid+"\n"+absent);
        Require(r.CommonLabel=="4" && summary.Contains("공통 4 · 모드 전용"),"The summary counts the new features too: "+summary);
        r=read(taken("StreamCeilingFix.dll")+strings+casts);
        Require(!warning && r.Common=="2/3" && r.CommonDone && r.Reader=="StreamCeilingFix.dll","File reads of another plugin");
        Require(detail.ToString().Contains("StreamCeilingFix.dll") && !detail.ToString().Contains("부족"),"The record names that plugin");
        Require(r.Diagnostics().Contains("파일 읽기    맡김    StreamCeilingFix.dll"),"The copied record names that plugin");
        r=read(taken("<unknown module>")+strings+casts);
        Require(r.CommonDone && r.Reader=="다른 플러그인" && !detail.ToString().Contains("<unknown"),"Plugin without a name");
        r=read(taken("StreamCeilingFix.dll")+strings);
        Require(!r.CommonDone && r.CommonCount==1 && detail.ToString().Contains("부족"),"Another feature is missing as well");
        r=read(strings+casts);
        Require(!r.CommonDone && r.Reader==null && r.Common.Contains("일부 미확인"),"Missing without a reason");
        r=read(files.Replace(": on,",": OFF,")+strings+casts);
        Require(!r.CommonDone && r.Common=="2/3" && detail.ToString().Contains("PluginFileMap    미확인"),"A feature that switched itself off");
        // The loader modules since 2.1.0 report a difference in another form.
        const string effects="[ActiveEffectCompareFast] [kDataLoaded] calls=9 fast=9 fallback=0 checks=9 mismatches=0 active=1\n",
            forms="[FormArray718BatchReverse] [kDataLoaded] calls=9 batched=8 rotates=7 anomalies=0 active=1 size=8 order=01\n";
        read(files+strings+casts+effects+forms);
        Require(!warning,"New loader modules without a difference");
        foreach(var bad in new[]{effects.Replace("mismatches=0","mismatches=1"),forms.Replace("anomalies=0","anomalies=3")}) {
            read(files+strings+casts+bad);
            Require(warning && summary.Contains("저장을 멈추고"),"New loader module with a difference");
        }
        // The original mod does the common work, and the core leaves it alone. The loader log is then from an older launch.
        const string original="SUITE_MODULE1 module=DataLoader skipped_legacy=1\n";
        File.WriteAllText(Path.Combine(root,"ActiveStartupSuite.Loader.log"),(start+files+strings+casts).Replace("10:15:01.000","09:00:00.000"));
        r=Read(original+kid);
        Require(!warning && r.Original && r.CommonDone && r.CommonCount==0 && summary.Contains("공통 원본 모드에 맡김 · 모드 전용 1"),"The original mod: "+summary);
        Require(detail.ToString().Contains("원본 모드에 맡김") && !detail.ToString().Contains("부족"),"The record says who does the common work");
        Require(r.Diagnostics().Contains("공통 가속    원본 모드에 맡김"),"The copied record says it too");
        r=Read(original+kid+"\n"+absent);
        Require(r.CommonLabel=="1" && r.CommonDone,"The core's own common features still count: "+r.CommonLabel);
        // Records that contradict each other prove neither that mod nor the core's own loader.
        foreach(var rows in new[]{files.Replace(": on,",": OFF,")+strings+casts,files+strings+casts,""}) {
            File.WriteAllText(Path.Combine(root,"ActiveStartupSuite.Loader.log"),start+rows);
            r=Read(original+kid);
            Require(!r.Original && !r.CommonDone && r.CommonCount==0 && detail.ToString().Contains("서로 맞지 않습니다"),"A loader log of the same launch: "+summary);
        }
        File.WriteAllText(Path.Combine(root,"ActiveStartupSuite.Loader.log"),(start+files+strings+casts).Replace("10:15:01.000","09:00:00.000"));
        r=Read(original+original+kid);
        Require(!r.Original && !r.CommonDone,"The line that leaves the common work to that mod appears twice");
        r=Read(original.Replace("skipped_legacy","callback_failed")+kid);
        Require(!r.Original && !r.CommonDone,"A common module that failed is not left to anyone");
        r=Read(kid,false);
        Require(r.Reader==null && !r.Original,"Reused report");
    }
    public static void Main(string[] args){
        if(args.Length!=1 || Directory.Exists(args[0]))throw new ArgumentException("New test directory required");
        SetupIO.Korean=true;
        Directory.CreateDirectory(args[0]);
        log=Path.Combine(args[0],"ActiveStartupSuite.log");
        const string kid="SUITE_COMPAT feature=KID route=plugin_filter state=active reason=applied checked=26 used=2058 different=0";
        const string unused="SUITE_TEXT feature=KID state=unused checked=0 used=0 different=0 restored=1";
        const string work="SUITE_TEXT feature=PhotoMode state=active checked=1 used=17 different=0 restored=1";
        const string off="SUITE_COMPAT feature=PhotoMode route=wic_icons state=native reason=unsupported checked=0 used=0 different=0";
        const string missing="SUITE_COMPAT feature=Wheeler route=svg state=native reason=missing checked=0 used=0 different=0";
        const string none="SUITE_COMPAT feature=CRDW route=FindFirstFileA state=native reason=no_eligible_input checked=0 used=0 different=0";
        const string compare="SUITE_COMPAT feature=MenuFonts route=swf state=verified reason=sample checked=1 used=0 different=0";
        var r=Read(String.Join("\n",unused,work,kid,off,missing,none,compare));
        Require(!warning && r.Menu && r.Active==1 && r.Conversions==1,"Independent counters");
        Require(r.ReviewCount==0 && r.Get("PhotoMode").Unsupported,"An unsupported version is not a task for the user");
        Require(!r.Get("CRDW").NeedsReview && !r.Get("Wheeler").NeedsReview,"Missing or idle not an error");
        var k=r.Get("KID");
        Require(k.Status==State.Used && k.TextStatus==State.Idle && k.Uses==2058 && k.Guidance.Contains("정상 작동"),"Text obscures KID");
        Require(r.Get("PhotoMode").Status==State.Off && r.Get("PhotoMode").TextStatus==State.Used &&
                r.Get("PhotoMode").Guidance.Contains("문자 변환만"),"Text only");
        Require(r.Get("Wheeler").Status==State.Missing && r.Get("CRDW").Status==State.Idle &&
                r.Get("Modex").Status==State.Unknown && r.Get("MenuFonts").Status==State.Compared,"Distinct zero counts");
        Require(r.Rows.First().Id=="PhotoMode","Exceptions first");
        r=Read(none.Replace("native reason=no_eligible_input checked=0 used=0","active reason=unsupported_path checked=1 used=18")+"\n"+kid);
        Require(r.Get("CRDW").Status==State.Partial && r.Active==1,"Partial processing");
        Require(r.ReviewCount==0 && r.Get("CRDW").Uses==18 && r.Get("CRDW").Guidance.Contains("할 일은 없습니다"),"An unsupported path is not a task for the user");
        r=Read(off.Replace("unsupported","memory")+"\n"+kid);
        Require(r.ReviewCount==1 && r.Get("PhotoMode").NeedsReview && r.Rows.First().Id=="PhotoMode" && r.Get("PhotoMode").Guidance.Contains("다른 프로그램"),"First actionable item");
        r=Read(off+"\n"+unused.Replace("KID","PhotoMode").Replace("unused","unavailable"));
        Require(r.ReviewCount==0 && r.Get("PhotoMode").TextStatus==State.Off,"An unsupported version without text conversion");
        r=Read("RDF_PROBE skipped=no_unique_expression\n"+kid);
        Require(r.ReviewCount==0 && r.Get("RDF").Status==State.Off && r.Get("RDF").Unsupported,"An unsupported RDF version");
        foreach(string cause in new[]{"hook","imports","worker","unready","changed","unsupported_or_unready"})
            Require(Read(off.Replace("unsupported",cause)).ReviewCount==1,"Hidden problem "+cause);
        Pixels(missing.Replace("missing","no_eligible_input"));
        SecondThread();
        Common(kid);
        r=Read(kid+"\n"+unused.Replace("unused","unavailable"));
        Require(r.ReviewCount==1 && r.Get("KID").NeedsReview && r.Get("KID").Guidance.Contains("문자 변환만"),"Text-only action");
        Require(r.Get("KID").Status==State.Used && r.Get("KID").TextLabel=="미적용","Text unavailable");
        r=Read(off.Replace("unsupported","memory")+"\n"+kid.Replace("2058","bad"));
        Require(r.ReviewCount==2 && r.Get("PhotoMode").Status==State.Off && r.Get("KID").Status==State.Incomplete,"Both issues visible");
        r=Read(kid+"\n"+unused+"\n[E] x");
        Require(warning && r.Warning && r.WarningSource=="게임 가속 기록 오류" && summary.Contains("저장을 멈추고"),"Global warning");
        foreach(string bad in new[]{kid+"\n"+kid,kid.Replace("different=0","different=1"),kid+" checked=1",kid+"\nKID_FILTER workers=2 criteria=1 disable=1"}) {
            r=Read(bad);
            Require(warning && r.Get("KID").Status==State.Error && r.Active==0,"Invalid or duplicate evidence");
        }
        foreach(string bad in new[]{kid.Replace("checked=26","checked=0"),kid.Replace("used=2058","used=0"),kid.Replace("different=0",""),
                                    kid.Replace("2058","2x"),kid.Replace("plugin_filter","future_filter")}) {
            r=Read(bad);
            Require(r.Get("KID").Status==State.Incomplete && r.Active==0,"Missing or inconsistent evidence");
        }
        r=Read(kid+"\n"+unused.Replace("restored=1","restored=0"));
        Require(warning && r.Get("KID").TextStatus==State.Error && r.Get("KID").Failed,"Text cleanup failed");
        const string start="KID_INDEX installed=true audit=false\n";
        const string done="KID_DONE items=1042 candidates=968 total=2084 accepted=968 missed=0 fallback=0 disable=0";
        r=Read(start+done);
        Require(detail.ToString().Contains("키워드 인덱스  ·  968회"),"Dialog index count");
        Require(r.Get("KID").Uses==968 && r.Active==1,"Legacy index");
        Require(r.Diagnostics().Contains("키워드 인덱스  ·  968회"),"Diagnostic index count");
        r=Read(start.Replace("false","true")+done);
        Require(r.Get("KID").Status==State.Compared && r.Active==0,"Legacy audit");
        Require(detail.ToString().Contains("KID    비교만"),"Audit details");
        r=Read(start+done.Replace("fallback=0","fallback=1"));
        Require(r.Get("KID").Status==State.Off && r.Active==0,"Legacy fallback");
        Require(detail.ToString().Contains("KID    미적용    기본 처리로 복귀"),"Fallback details");
        r=Read(start+done.Replace("accepted=968","accepted=0"));
        Require(detail.ToString().Contains("KID    확인 필요"),"Zero accepted details");
        Require(Read(start+done.Replace("missed=0","missed=1")).Get("KID").Failed && warning,"Legacy missed");
        Require(detail.ToString().Contains("KID    오류"),"Missed details");
        r=Read(start+"FCL_COMPLETION installed=1 audit=0\nCNO_WAIT installed=true\nRDF_PROBE skipped=absent");
        Require(r.Get("KID").Status==State.Incomplete && r.Get("CNO").Status==State.Incomplete &&
            r.Get("FCL").Status==State.Incomplete && r.Get("RDF").Status==State.Missing,"Registered without work");
        r=Read("KID_INDEX skipped=absent_or_unsupported\nOAR_BATCH_START installed=1 audit=0\n"+
            "OAR_BATCH projects=1 bypassed=7 different=0\nOAR_BATCH projects=2 bypassed=12 different=0\n"+
            "OAR_DONE disable=0\nCNO_WAIT installed=true\nCNO_DONE skipped_waits=0 disable=0");
        Require(r.Get("KID").Status==State.Unknown && r.Get("CNO").Status==State.Idle && r.Get("OARBatch").Uses==12,"Cumulative counters");
        Require(r.Extras==1 && r.Active==0 && r.ReviewCount==0 && summary.Contains("모드 전용 0 · 추가 연동 1 · 문자 변환"),"Extra is counted separately: "+summary);
        Require(r.Diagnostics().Contains("OAR · 일괄 처리") && r.Diagnostics().Contains("12회"),"Diagnostic auxiliary count");
        const string first="CNO_WAIT installed=true\nCNO_DONE skipped_waits=0 disable=0 reason=loaded_first";
        r=Read(first);
        Require(!warning && r.Get("CNO").Status==State.Off && r.ReviewCount==1 && r.Get("CNO").Guidance.Contains("MO2에 설치"),"A mod that loads before the core");
        Require(Read(first.Replace("waits=0","waits=1")).Get("CNO").Uses==1 && Read(first.Replace("disable=0","disable=7")).Get("CNO").Failed,"Only a wait that was not skipped");
        r=Read("FORM1 7401 false 26\nFORMEND1 42 20 22 2 20 0 0 0 0 0 false 21 150\nRDF_PROBE installed=1 audit=false\n"+
            "RDF_RESULT calls=18 hits=10 released=10 different=0 invalid=0\nFCL_COMPLETION installed=1 audit=0\nFCL_DONE skipped=1 disable=0");
        Require(r.Get("SkyPatcher").Uses==20 && r.Get("RDF").Uses==10 && r.Get("FCL").Uses==1,"Auxiliary evidence");
        Require(!Read(kid,false).Menu && summary.Contains("메뉴 미확인"),"Menu PID");
        Require(!Read(kid+"\nSUITE_INIT1 disabled=0 pid=7402").Menu && warning,"Mixed runs");
        Require(Read(kid+"\n"+Banner+"\nSUITE_INIT1 disabled=0 pid=7401\n"+none).Active==0,"Earlier launch leaked");
        r=Read(kid+"\nSUITE_MODULE1 module=KidIndex callback_failed=1");
        Require(warning && r.Get("KID").Failed && r.Active==0,"Failed callback overrides activity");
        r=Read("SUITE_MODULE1 module=WheelerPixels skipped_legacy=1");
        Require(r.Get("Wheeler").Status==State.Off && r.Get("Wheeler").Cause=="legacy","Existing plugin");
        File.WriteAllText(log,Banner+"\nSUITE_MODULE1 module=CompassWait native=runtime_170104\n"+
            "SUITE_RUNTIME version=1.7.104 address_library=5\nSUITE_INIT1 disabled=0 pid=7401\nSUITE_MENU1 pid=7401\n");
        r=new RunResults();
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.7.104",r);
        r.Common="3/3";
        Require(r.ReviewCount==0 && r.Get("CNO").Guidance.Contains("재설치"),"Expected runtime skip");
        Require(r.Menu && !warning && r.Get("RDF").Cause!="runtime","Exclusion before initialization");
        Require(r.Get("CNO").Status==State.Off && r.Get("CNO").Cause=="runtime" && r.Get("CNO").ExpectedSkip,"Compass stays with the mod on 1.7.104");
        Require(r.Get("CNO").Guidance.Contains("SKSE 로그") && !r.Get("CNO").Guidance.Contains("원래"),"Claims that an unloaded Compass works");
        r=new RunResults();
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(!r.Menu && summary.Contains("다른 게임 버전"),"Wrong game without loader");
        File.WriteAllText(log,Banner+"\nSUITE_INIT1 disabled=0 pid=7401\nCNO_WAIT installed=true\nCNO_DONE skipped_waits=1 disable=0\nSUITE_MENU1 pid=7401\n");
        r=new RunResults();
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.7.104",r);
        Require(!r.Menu && r.Active+r.Extras==0 && summary.Contains("다른 게임 버전"),"Another game's launch shown on 1.7.104");
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(r.Menu && r.Get("CNO").Uses==1,"The same launch in its own version");
        File.WriteAllText(log,"SUITE_INIT1 disabled=1\r\n");
        r=new RunResults();
        summary=SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(!r.Menu && warning && summary.Contains("게임 가속이 꺼져"),"Disabled without banner");
        r=Read(kid);
        summary=SetupPlan.ReadLaunch(log,DateTime.MaxValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(r.Active==0 && r.Diagnostics()=="" && !r.Menu,"Reused report, stale log");
        SetupIO.Korean=false;
        Require(Read(unused+"\n"+kid).Get("KID").TextLabel=="No work","English text");
        SetupIO.Korean=true;
        File.WriteAllText(Path.Combine(args[0],"ActiveStartupSuite.Loader.log"),
            "[10:15:01.000] FasterSaveAndStartupLoading v1 runtime 1.5.97.0, start\n");
        r=Read(kid);
        Require(!r.Menu && r.Active==0 && summary.Contains("다른 게임 버전"),"Wrong runtime");
        File.WriteAllText(Path.Combine(args[0],"ActiveStartupSuite.Loader.log"),
            "[10:15:01.000] FasterSaveAndStartupLoading v1 runtime 1.6.1170.0, start\n"+
            "[PluginFileMap] SUMMARY at kDataLoaded: on, reads 3, checks 1, MISMATCHES 1\n");
        r=Read(kid+"\n"+unused);
        Require(warning && r.Active==1 && r.WarningSource=="공통 가속 오류" && summary.Contains("저장을 멈추고"),"Common warning");
        FileReads(args[0],kid);
        File.WriteAllText(log,"[23:59:50.500] "+Banner+"\n[23:59:50.500] SUITE_INIT1 disabled=0 pid=7401\n[00:00:20.750] SUITE_MENU1 pid=7401\n");
        File.Delete(Path.Combine(args[0],"ActiveStartupSuite.Loader.log"));
        SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(r.Menu && Math.Abs(r.Seconds-30.25)<.001,"Menu time across midnight");
        File.WriteAllText(log,"[10:00:00.000] "+Banner+"\n[10:00:00.000] SUITE_INIT1 disabled=0 pid=7401\n[10:00:09.000] SUITE_MENU1 pid=5\n[10:00:40.000] SUITE_MENU1 pid=7401\n");
        SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(r.Menu && r.Seconds==40,"Menu time of another process");
        File.WriteAllText(log,"[10:00:00.000] "+Banner+"\n[10:00:00.000] SUITE_INIT1 disabled=0 pid=7401\n[E] x\n[99:99:99.000] SUITE_MENU1 pid=7401\n");
        SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out warning,"1.6.1170",r);
        Require(warning && r.Warning && r.Menu && r.Seconds==0,"A damaged time hides an error");
        Supported(args[0]);
        Console.WriteLine("PASS {0} result checks",checks);
    }
}
