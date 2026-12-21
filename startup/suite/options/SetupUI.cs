using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

public sealed partial class Manager : Form {
    static string T(string ko,string en){return SetupIO.T(ko,en);}
    static readonly Color Dark=Color.FromArgb(26,29,34), PanelInk=Color.FromArgb(39,43,50),
        Ink=Color.FromArgb(244,243,239), Muted=Color.FromArgb(191,199,211),
        Gold=Color.FromArgb(247,196,116), Good=Color.FromArgb(113,222,185),
        Warn=Color.FromArgb(255,161,138), Line=Color.FromArgb(63,70,80);
    static Font Face(int size,bool bold=false){return new Font(SetupIO.Korean?"Malgun Gothic":"Segoe UI",
        size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);}
    static readonly string prefs=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                              "SkyrimStartup","Setup-RC2.txt");
    readonly Panel page=new Panel();
    readonly ToolTip tips=new ToolTip{AutoPopDelay=20000};
    readonly ComboBox instances=new ComboBox(), profiles=new ComboBox();
    readonly Label location=new Label(),summary=new Label(),hint=new Label(),runtime=new Label();
    readonly Label choose=new Label(),chooseProfile=new Label(),scope=new Label();
    readonly Label[] badges=new Label[5], captions=new Label[5];
    readonly CheckBox shared=new CheckBox(),refreshAlso=new CheckBox();
    readonly Button go=new Button(), undo=new Button(), stock=new Button(),details=new Button(),
                    refresh=new Button(),browse=new Button(),language=new Button();
    string exe,rememberIni,rememberProfile;
    string outcome;
    SetupPlan plan;
    bool changing;
    public bool Working {get;private set;}
    public SetupPlan Preview {get{return plan;}}
    public string Target {get{return exe;}}
    public bool ReloadLanguage;
    void Add(Control c,string title,int x,int y,int w,int h,int size=14,bool bold=false) {
        c.Text=title;c.Font=Face(size,bold);c.SetBounds(x,y,w,h);c.ForeColor=Ink;
        var label=c as Label;
        if(label!=null){label.AutoEllipsis=true;label.TextAlign=ContentAlignment.MiddleLeft;label.UseMnemonic=false;}
        var button=c as Button;
        if(button!=null) {
            button.FlatStyle=FlatStyle.Flat;button.BackColor=PanelInk;
            button.FlatAppearance.BorderColor=Line;button.Cursor=Cursors.Hand;
        }
        var list=c as ComboBox;
        if(list!=null) {
            list.DropDownStyle=ComboBoxStyle.DropDownList;
            list.DropDownWidth=620;list.IntegralHeight=false;list.MaxDropDownItems=12;
            list.BackColor=Color.WhiteSmoke;list.ForeColor=Dark;list.FlatStyle=FlatStyle.Flat;
        }
        page.Controls.Add(c);
    }
    void LabelText(Label target,string s,Color color) {
        target.Text=s;target.ForeColor=color;tips.SetToolTip(target,s);
        target.AccessibleName=s;
    }
    void Row(int i,string key,string description,Color c) {
        LabelText(badges[i],key,c); LabelText(captions[i],description,Ink);
    }
    void SetBusy(bool value) {
        Working=value;
        foreach(var c in new Control[]{instances,profiles,shared,refreshAlso,go,undo,stock,refresh,browse,language,details})
            c.Enabled=!value;
        UseWaitCursor=value;
        if(!value) {
            instances.Enabled=instances.Items.Count>0;profiles.Enabled=profiles.Items.Count>0;
            refresh.Enabled=exe!=null;
            refresh.Visible=refresh.Enabled;
            shared.Enabled=plan!=null && plan.OfferOptions && plan.Core!=null && (plan.Core.CanInstall || plan.Core.Active);
            shared.Visible=shared.Enabled;
            undo.Enabled=plan!=null && plan.Core!=null && plan.Core.Undo && plan.Busy==null;
            stock.Enabled=plan!=null && plan.UndoOptions && plan.Busy==null;
            undo.Visible=plan!=null && plan.Core!=null && plan.Core.Undo;
            stock.Visible=plan!=null && plan.UndoOptions;
            details.Enabled=plan!=null;
            details.Visible=details.Enabled;
            details.Text=HasResults?T("모드별 가속 보기","View acceleration"):T("상세 결과 보기","View details");
            instances.Visible=instances.Enabled;profiles.Visible=profiles.Enabled;
            choose.Visible=!instances.Enabled;chooseProfile.Visible=!profiles.Enabled;scope.Visible=!shared.Enabled;
            Actions();
        }
    }
    void Actions() {
        if(Working)return;
        bool select=plan!=null && plan.RecommendStock && shared.Enabled;
        refreshAlso.Visible=select;
        refreshAlso.Enabled=select && shared.Checked;
        shared.Width=select?refreshAlso.Left-shared.Left-Math.Max(1,page.Width*5/814):scope.Width;
        shared.Text=select?T("USVFS 적용  ·  모든 게임과 프로필에 영향","USVFS · affects all games and profiles"):
            T("MO2와 USVFS 적용  ·  모든 게임과 프로필에 영향","MO2 and USVFS · affects all games and profiles");
        if(select && plan.OptionError==null)
            Row(2,T("원본","Stock"),shared.Checked && refreshAlso.Checked?
                T("Refresh 적용 예정 · 1.7.104에서 메뉴 지연 가능","Refresh selected · may delay the 1.7.104 menu"):
                T("1.7.104 권장 · 메뉴 지연을 줄이기 위해 원본 유지","1.7.104 · keep stock to reduce menu delay"),Gold);
        bool ready=plan!=null && plan.CanStart(shared.Checked);
        go.Enabled=ready || exe==null || plan!=null;
        go.BackColor=go.Enabled?Gold:Line;go.ForeColor=go.Enabled?Dark:Muted;
        go.FlatAppearance.BorderColor=go.BackColor;
        go.Text=exe==null?T("MO2 선택하기","Select MO2"):
            !ready?T("결과와 원인 보기","Review results"):
            plan.Core.Active?T("공용 옵션 적용","Apply shared options"):
            select && shared.Checked && !refreshAlso.Checked?T("권장 구성 설치","Install recommended"):
            shared.Checked?T("전체 설치","Install all"):T("본체만 설치","Install core only");
        if(ready && plan.Core.CanInstall && outcome==null && !plan.BackupProblem) {
            LabelText(hint,shared.Checked?T("프로필과 공용 파일 원본을 백업한 뒤 적용합니다.","Backs up the profile list and shared originals before installing."):
                T("선택한 프로필에만 본체를 켭니다. 공용 파일은 그대로 둡니다.","Enables the core on this profile. Shared files stay as they are."),Muted);
        }
    }
    public Manager() {
        Text=T("Skyrim Startup Boost  |  설치 및 복구","Skyrim Startup Boost  |  Setup & recovery");
        BackColor=Dark;ForeColor=Ink;StartPosition=FormStartPosition.CenterScreen;
        AutoScaleMode=AutoScaleMode.None;FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
        AutoScroll=true;AllowDrop=true;
        page.Size=new Size(814,680);Controls.Add(page);
        page.Paint+=(s,e)=>{
            var g=e.Graphics;
            g.ScaleTransform(page.Width/814f,page.Height/680f);
            g.SmoothingMode=SmoothingMode.AntiAlias;
            using(var pen=new Pen(Line))foreach(int y in new[]{81,217,298,338,378,418,458,498,550})g.DrawLine(pen,28,y,786,y);
            using(var pen=new Pen(Color.FromArgb(174,144,100),1.6f)) {
                g.DrawLines(pen,new[]{new Point(430,69),new Point(473,44),new Point(492,53),new Point(545,16),
                    new Point(583,43),new Point(603,34),new Point(668,69)});
                g.DrawLines(pen,new[]{new Point(498,68),new Point(539,40),new Point(545,16)});
                g.DrawLines(pen,new[]{new Point(548,68),new Point(575,49),new Point(583,43)});
            }
        };
        Add(new Label(),"Skyrim Startup Boost",28,11,393,38,27,true);
        var edition=new Label(); Add(edition,"FULL   /   "+Pins.Release+"      "+T("도우미 2","SETUP 2"),30,48,392,24,13,true);
        edition.ForeColor=Gold;
        Add(language,T("English","한국어"),689,25,97,34,14);
        language.Click+=(s,e)=>{ReloadLanguage=true;Close();};
        Add(new Label(),T("MO2 경로","MO2 path"),28,98,100,36,15,true);
        Add(location,T("ModOrganizer.exe 또는 MO2 폴더를 여기에 놓으세요.","Drop ModOrganizer.exe or the MO2 folder here."),136,98,423,36);
        instances.Format+=(s,e)=>{string p=e.ListItem as string;
            if(p!=null)e.Value=Path.GetFileName(Path.GetDirectoryName(p))+"    ·    "+Path.GetDirectoryName(p);};
        instances.FormattingEnabled=true;
        location.BackColor=PanelInk;location.Padding=new Padding(8,0,4,0);
        Add(browse,T("찾아보기","Browse"),569,98,102,36,14,true);
        Add(refresh,T("다시 확인","Refresh"),680,98,106,36,14,true);
        Add(new Label(),T("인스턴스","Instance"),28,149,105,28,15,true);
        Add(instances,"",136,150,315,32,15);
        Add(new Label(),T("프로필","Profile"),472,149,78,28,15,true);
        Add(profiles,"",554,150,232,32,15);
        Add(choose,T("MO2 선택 후 표시","Select MO2 first"),136,149,315,28);
        choose.ForeColor=Muted;choose.SendToBack();
        Add(chooseProfile,T("인스턴스 선택 후 표시","Select an instance first"),554,149,232,28);
        chooseProfile.ForeColor=Muted;chooseProfile.SendToBack();
        Add(runtime,T("사용 중인 MO2와 게임을 닫고 설치할 프로필을 확인하세요.","Close MO2 and the game, then confirm the target profile."),136,182,650,27,14);
        runtime.ForeColor=Muted;
        Add(summary,T("먼저 사용 중인 MO2를 선택하세요","Choose the MO2 you use"),28,225,590,35,20,true);
        Add(hint,T("아래 네 항목을 확인합니다. 설치 전 변경 내용을 다시 보여 드립니다.","Review all four checks and confirm changes before installation."),28,261,758,30,14);
        hint.ForeColor=Muted;
        Add(details,T("상세 결과 보기","View details"),635,226,151,35,14,true);
        var labels=new[]{T("SKSE 본체","SKSE core"),T("프로필","Profile"),"MO2 Refresh","USVFS 2P.1",T("최근 실행¹","Last run¹")};
        for(int i=0;i<5;i++){
            int y=299+i*40;
            Add(new Label(),labels[i],28,y,141,38,15,true);
            Add(badges[i]=new Label(),"",175,y,108,38,14,true);
            Add(captions[i]=new Label(),"",284,y,502,38,14);
            Row(i,T("대기","Waiting"),new[]{T("게임 버전과 필수 파일 확인","Game and requirements"),
                T("자동 활성화 및 이전 버전 확인","Activation and earlier versions"),
                T("MO2 실행 파일 1개","One MO2 executable"),T("가상 파일 시스템 4개","Four virtual file system files"),
                T("게임 실행 후 로그로 확인","Checked from the log after launch")}[i],Muted);
        }
        Add(shared,T("MO2와 USVFS도 적용  ·  이 MO2를 쓰는 다른 게임과 모든 프로필에 영향","Include MO2 and USVFS  ·  affects every game and profile using this MO2"),28,507,758,36,15,true);
        Add(refreshAlso,T("MO2 Refresh도 적용","Also apply MO2 Refresh"),555,507,231,36,14,true);
        refreshAlso.Visible=false;
        refreshAlso.CheckedChanged+=(s,e)=>Actions();
        Add(scope,T("본체는 선택한 프로필에, 공용 옵션은 이 MO2의 다른 게임과 모든 프로필에 적용됩니다.",
            "The core is per profile. Shared files affect every game and profile using this MO2."),28,507,758,36);
        scope.ForeColor=Muted;scope.SendToBack();
        Add(undo,T("본체 되돌리기","Undo core"),28,568,159,47,15,true);
        Add(stock,T("공용 파일 복구","Restore shared files"),197,568,185,47,15,true);
        Add(go,"",526,564,260,55,17,true);
        var foot=new Label();
        Add(foot,T("¹ 실행 로그는 모든 프로필이 공유합니다. 세이브와 캐시는 별도로 백업하세요.",
            "¹ The log is shared by all profiles. Back up saves and caches separately."),28,631,758,30,14);
        foot.ForeColor=Muted;
        browse.Click+=(s,e)=>Browse();refresh.Click+=(s,e)=>SelectPath(exe,true);
        instances.SelectedIndexChanged+=(s,e)=>{if(!changing)SelectPath(exe,true,true);};
        profiles.SelectedIndexChanged+=(s,e)=>{if(!changing)SelectPath(exe,true,true,true);};
        shared.CheckedChanged+=(s,e)=>Actions();
        details.Click+=(s,e)=>{if(HasResults)ShowResults();else ShowReport();};
        go.Click+=(s,e)=>{if(exe==null)Browse();else if(plan.CanStart(shared.Checked))Run("install");else if(HasResults && !plan.BackupProblem && plan.OptionError==null && plan.Busy==null)ShowResults();else ShowReport();};
        undo.Click+=(s,e)=>Run("restore-core");stock.Click+=(s,e)=>Run("restore-options");
        DragEnter+=(s,e)=>{if(!Working && e.Data.GetDataPresent(DataFormats.FileDrop))e.Effect=DragDropEffects.Copy;};
        DragDrop+=(s,e)=>{var list=e.Data.GetData(DataFormats.FileDrop) as string[];
            if(!Working && list!=null && list.Length==1)SelectPath(list[0]);};
        FormClosing+=(s,e)=>{if(Working)e.Cancel=true;};
        BuildResults();
        using(var g=CreateGraphics()) {
            float scale=Math.Max(1,g.DpiX/96f);
            if(scale!=1)page.Scale(new SizeF(scale,scale));
            var area=Screen.FromControl(this).WorkingArea;
            ClientSize=new Size(Math.Min(page.Width+(page.Height>area.Height-60?24:0),area.Width-30),Math.Min(page.Height,area.Height-60));
        }
        SetBusy(false);
    }
    void Browse() {
        using(var f=new OpenFileDialog{Title=T("사용 중인 MO2 선택","Select your MO2"),
            Filter="Mod Organizer 2|ModOrganizer.exe",CheckFileExists=true,RestoreDirectory=true}) {
            if(f.ShowDialog(this)==DialogResult.OK)SelectPath(f.FileName);
        }
    }
    static string Short(string s) {return s==null?"":s.Split('\n')[0].Trim();}
    public async void SelectPath(string file,bool preserve=false,bool instancePicked=false,bool profilePicked=false,string result=null) {
        if(Working)return;
        CloseResults();
        if(!(System.Threading.SynchronizationContext.Current is WindowsFormsSynchronizationContext))
            System.Threading.SynchronizationContext.SetSynchronizationContext(new WindowsFormsSynchronizationContext());
        string selected=preserve?instances.SelectedItem as string:null;
        string profile=preserve && (!instancePicked || profilePicked)?profiles.SelectedItem as string:null;
        bool keep=preserve && shared.Enabled && !shared.Checked;
        changing=true;SetBusy(true);plan=null;outcome=String.IsNullOrEmpty(result)?null:result;
        LabelText(summary,T("파일과 프로필 확인 중…","Checking files and profile…"),Gold);
        instances.Items.Clear();profiles.Items.Clear();
        string error=null;
        try {
            exe=SetupIO.Safe(Directory.Exists(file)?Path.Combine(file,"ModOrganizer.exe"):file);
            LabelText(location,Path.GetFileName(Path.GetDirectoryName(exe))+"   ·   "+exe,Ink);
            tips.SetToolTip(location,exe);
            var all=await Task.Run(()=>Instance.Find(exe));
            if(rememberIni!=null && all.Contains(rememberIni)) {
                selected=rememberIni;profile=rememberProfile;
            }
            rememberIni=rememberProfile=null;
            instances.Items.AddRange(all);
            if(selected!=null && all.Contains(selected))instances.SelectedItem=selected;
            else if(all.Length==1)instances.SelectedIndex=0;
            else if(all.Length==0)error=T("MO2에서 Skyrim SE 인스턴스를 먼저 초기화하세요.","Initialize a Skyrim SE instance in MO2 first.");
            string ini=instances.SelectedItem as string;
            if(ini!=null) {
                try {
                    var target=await Task.Run(()=>new Instance(exe,ini));
                    profiles.Items.AddRange(target.Names);
                    if(profile!=null && target.Names.Contains(profile))profiles.SelectedItem=profile;
                    else if(target.Names.Contains(target.Selected))profiles.SelectedItem=target.Selected;
                    else if(target.Names.Length==1)profiles.SelectedIndex=0;
                    tips.SetToolTip(instances,ini);
                    tips.SetToolTip(profiles,profiles.SelectedItem as string);
                    var home=Path.GetDirectoryName(ini);
                    instances.DisplayMember="";
                    instances.DropDownWidth=Math.Min(760,Math.Max(360,TextRenderer.MeasureText(home,instances.Font).Width+200));
                } catch(Exception e){error=e.Message;}
            }
            profile=profiles.SelectedItem as string;
            plan=await Task.Run(()=>new SetupPlan(exe,ini,profile));
            refreshAlso.Checked=false;
            PaintPlan(error,outcome);
            shared.Checked=plan.OfferOptions && !keep && plan.Core!=null && plan.Core.CanInstall;
        } catch(Exception e) {
            exe=null;plan=null;
            LabelText(summary,T("MO2를 확인하지 못했습니다","Could not inspect MO2"),Warn);
            LabelText(hint,e.Message,Warn);
            LabelText(runtime,T("실제 ModOrganizer.exe를 선택하세요.","Select ModOrganizer.exe."),Muted);
            for(int i=0;i<5;i++)Row(i,T("미확인","Unknown"),"—",Muted);
            shared.Checked=false;
        } finally {changing=false;SetBusy(false);}
        if(HasResults && plan.Busy==null && plan.CoreError==null && plan.OptionError==null &&
            error==null && outcome==null && !plan.BackupProblem && !plan.Core.Relocated &&
            !instancePicked && !profilePicked)ShowResults();
    }
    void PaintPlan(string error,string result) {
        var c=plan.Core;
        var wait=T("확인 필요","Check");
        string issue=error??plan.CoreError;
        string why=Short(plan.OptionError);
        if(why.Contains("Unsupported:"))why=T("지원 원본과 다름 · 본체만 가능","Unsupported original · core only");
        bool active=c!=null && c.Active, full=active && plan.Mo+plan.Us==5 && plan.OptionError==null;
        LabelText(runtime,c==null?Short(issue):"Skyrim SE "+(c.Runtime??"?")+"   ·   "+c.Instance.Game,Muted);
        string status=active && plan.KeptOrganizer && plan.OptionError==null?
            T("본체와 USVFS 적용 · MO2 원본 유지","Core and USVFS active · stock MO2"):
            full?T("전체 적용 확인 · 4/4","All four checks passed"):
            active?T("본체 활성화 확인","Core enabled"):
            c!=null && c.Changed?T("본체 파일 변경 · 목록만 복구 가능","Core changed · profile rollback available"):
            c!=null && c.Interrupted?T("설치 기록 남음 · 본체 되돌리기로 정리","Install record left · use Undo core"):
            c!=null && c.Disabled?T("본체 꺼짐 · MO2에서 다시 켤 수 있습니다","Core off · enable it in MO2"):
            issue!=null?T("본체 상태를 확인하세요","Check the core requirements"):
            plan.OfferOptions && plan.RecommendStock?T("1.7.104 권장 구성 · 본체와 USVFS","1.7.104 recommended · core and USVFS"):
            plan.OfferOptions?T("전체 설치 가능","Ready to install all"):
            T("본체 설치 가능","Core ready to install");
        if(plan.Busy!=null)status=T("실행 중인 프로그램을 닫아 주세요","Close running programs");
        LabelText(summary,status,plan.Busy!=null || issue!=null?Warn:active?Good:Gold);
        if(plan.Busy==null && plan.Mo+plan.Us>0 && why!="") {
            LabelText(summary,T("공용 파일 확인 필요 · 실행 전 점검하세요","Check shared files before launch"),Warn);
            result=why;
        }
        if(full && plan.RecommendStock && !plan.LogWarning && issue==null)
            result=T("메뉴가 늦게 뜨면 공용 파일을 복구한 뒤 USVFS만 다시 적용하세요.",
                "If menus are slow, restore shared files and reapply only USVFS.");
        if(plan.LogWarning)LabelText(summary,T("실행 로그 경고 · 상세 결과를 확인하세요","Runtime warning · review details"),Warn);
        if(plan.BackupProblem)result=T("백업을 보존하고 배포자에게 같은 버전의 원본 복구를 요청하세요.",
            "Keep the backup and ask your pack maintainer to restore matching originals.");
        else if(plan.LogWarning)result=plan.Log;
        else if(c!=null && c.Relocated)result=T("복사·이동된 기록입니다. 복구 시 이 프로필만 변경합니다.",
            "Copied or moved record. Undo changes only this profile.");
        else if(HasResults && result==null)result=T("최근 실행 결과가 있습니다. 다른 프로필과 공유하는 로그이므로 시각을 확인하세요.",
            "Results available. Check the time because profiles share the same log.");
        LabelText(hint,plan.Busy??result??(active?T("선택한 프로필에서 SKSE로 실행한 후 ‘다시 확인’을 누르세요.",
            "Launch SKSE with this profile, then refresh here."):issue??T("아래 항목을 확인하세요.","Review the checks below.")),Muted);
        Row(0,issue!=null?wait:c!=null && c.Present?T("파일 확인","Verified"):T("설치 예정","Ready"),
            issue!=null?Short(issue):T("본체 RC 4 · 게임, SKSE, Address Library 확인","RC 4 core · game, SKSE and Address Library checked"),
            issue!=null?Warn:c!=null && c.Present?Good:Gold);
        Row(1,c==null?wait:c.Enabled?T("활성화","Enabled"):c.CanInstall?T("활성화 예정","Ready"):T("비활성","Off"),
            c==null?Short(issue):c.Manual!=null?T("수동 설치 · MO2에서 관리","Manual · managed in MO2"):
            c.SkipPrevious?T("이전판은 그대로 둡니다 · ","Previous untouched · ")+c.Previous:
            c.Previous!=null?(c.Undo?T("이전판 보존 · ","Previous kept · "):T("이전판 해제 예정 · ","Will disable · "))+c.Previous:
            c.Interrupted?T("기록이 남아 있습니다. 본체를 되돌리세요.","Undo the incomplete installation."):c.Profile,
            c==null || c.Interrupted?Warn:c.Enabled?Good:Gold);
        int[] counts={plan.Mo,plan.Us};
        for(int j=0;j<2;j++) {
            int total=j==0?1:4;
            if(j==0 && plan.KeptOrganizer && plan.OptionError==null) {
                Row(2,T("원본 유지","Stock"),T("메뉴 지연 방지 · MO2 Refresh는 적용하지 않았습니다.","Stock MO2 retained to reduce menu delay."),Good);
                continue;
            }
            bool done=counts[j]==total;
            string reason=plan.FileIssues[j]??(plan.FileIssues[1-j]==null?why:
                T("다른 공용 파일을 먼저 확인하세요.","Check the other shared files first."));
            Row(2+j,counts[j]+"/"+total+"  "+(done?T("적용","On"):why!=""?T("보류","Hold"):T("원본","Stock")),
                why!=""?reason:done?T("적용 파일과 원본 백업 확인","Files and backups verified"):
                    T("원본 확인 · 공용 옵션 선택 가능","Original verified · optional"),why!=""?Warn:done?Good:Gold);
        }
        bool blocked=plan.BackupProblem || (plan.Mo+plan.Us>0 && why!="");
        var dated=Regex.Match(plan.Log,@"^(\d{2}-\d{2} \d{2}:\d{2}) · ");
        bool showDate=dated.Success && !plan.LogWarning && !blocked;
        Row(4,plan.LogWarning?T("경고","Warning"):showDate?dated.Groups[1].Value:T("공용 로그","Shared log"),
            blocked && !plan.LogWarning?T("공용 파일 점검을 마친 다음 게임을 실행하세요.","Resolve the shared file issue before launching."):
                showDate?plan.Log.Substring(dated.Length):plan.Log,
            plan.LogWarning || blocked?Warn:Muted);
    }
    void ShowReport() {
        string body="Skyrim Startup Boost · Full "+Pins.Release+"\r\n"+
            String.Join("\r\n",Enumerable.Range(0,5).Select(i=>new[]{"SKSE","Profile","MO2","USVFS","SKSE log"}[i]+
                "    "+badges[i].Text+"    "+captions[i].Text))+"\r\n\r\n"+plan.Details;
        using(var box=new Form{Text=T("상세 결과","Detailed results"),StartPosition=FormStartPosition.CenterParent,
            Size=new Size(790,540),MinimumSize=new Size(470,320),BackColor=Dark}) {
            var text=new TextBox{Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,Font=Face(15),
                ForeColor=Ink,BackColor=PanelInk,Text=body,Dock=DockStyle.Fill};
            var copy=new Button{Text=T("경로와 프로필을 제외한 진단 정보 복사","Copy diagnostics without paths or profile"),
                Dock=DockStyle.Bottom,Height=44,Font=Face(14,true),BackColor=Gold,FlatStyle=FlatStyle.Flat};
            copy.Click+=(s,e)=>{
                try {
                    string safe=String.Join("\r\n",plan.Details.Split('\n').Where(x=>
                        Regex.IsMatch(x,@"^(ModOrganizer\.exe|usvfs_(proxy_)?x(86|64)\.(dll|exe))    .+    [A-F0-9]{64}\s*$") ||
                        ((x.Contains("    used=") || x.Contains("    checks=")) && x.Contains(" different=") && !x.Contains("\\"))));
                    safe+="\r\n"+plan.Report.Diagnostics();
                    Clipboard.SetText("Full "+Pins.Release+" · "+(plan.Core==null?"?":plan.Core.Runtime)+"\r\n"+
                        String.Join(" / ",badges.Take(4).Select(b=>b.Text))+"\r\n"+plan.Log+"\r\n"+safe);
                    copy.Text=T("복사했습니다","Copied");
                } catch(Exception err){copy.Text=err.Message;}
            };
            box.Controls.Add(text);box.Controls.Add(copy);text.Select(0,0);box.ShowDialog(this);
        }
    }
    async void Run(string action) {
        var c=plan.Core;
        bool options=action=="install" && shared.Checked;
        string target=exe+"\n";
        if(action!="restore-options" && c!=null)target+="\n"+c.List+"\n"+
            (c.Manual==null?c.Destination:Path.Combine(c.Instance.Mods,c.Manual))+"\n";
        if(action=="install" && c!=null && c.CanInstall) {
            target+=T("\n프로필 목록을 백업하고 본체를 활성화합니다.","\nBack up the mod list and enable the core.");
            if(c.Previous!=null)target+=T("\n이 프로필에서만 해제 · ","\nDisable in this profile only · ")+c.Previous;
        }
        if(action=="restore-core")target+=T("\n이 프로필에서 본체 변경만 되돌립니다. 공용 파일은 유지됩니다.",
            "\nUndo core changes in this profile. Shared files stay unchanged.")+
            (c.Previous==null?"":(c.SkipPrevious?T("\n이전판은 변경하지 않음 · ","\nLeave previous untouched · "):
                T("\n다시 활성화 · ","\nRe-enable · "))+c.Previous)+
            (c.Changed || c.Relocated?T("\n변경·복사된 구성입니다. 본체 폴더를 보존합니다.",
                "\nChanged or copied configuration. The core folder will be retained."):"");
        bool keepMO=options?plan.RecommendStock && !refreshAlso.Checked:plan.Mo==0;
        if(options && plan.RecommendStock && !keepMO)action="install-all";
        if((options || action=="restore-options") && keepMO) {
            target+=T("\nMO2 실행 파일은 유지합니다. 이 MO2의 모든 게임과 프로필에 영향을 줍니다.",
                      "\nKeep ModOrganizer.exe. Changes affect every game and profile using this MO2.")+
                (options?T("\nUSVFS 4개를 백업하고 교체합니다.","\nBack up and replace four USVFS files."):
                         T("\nUSVFS 원본을 복구합니다.","\nRestore the original USVFS files."))+
                "\n"+Path.Combine(Path.GetDirectoryName(exe),"SkyrimStartupBoost.backup-v1");
        } else if(options || action=="restore-options")target+=T("\n이 MO2의 모든 인스턴스와 다른 게임에도 영향을 줍니다.\nMO2 실행 파일과 USVFS 4개를 ",
            "\nAffects all instances, including other games using this MO2.\nMO2 and four USVFS files will be ")+
            (options?T("백업하고 교체합니다.","backed up and replaced."):T("원본으로 복구합니다.","restored."))+
            "\n"+Path.Combine(Path.GetDirectoryName(exe),"SkyrimStartupBoost.backup-v1");
        if(MessageBox.Show(this,target+T("\n\n계속할까요?","\n\nContinue?"),Text,MessageBoxButtons.YesNo,
            MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        SetBusy(true);
        LabelText(summary,T("변경 및 검증 중…","Applying and verifying…"),Gold);
        string result=null,failure=null;
        try {
            result=await Task.Run(()=>plan.Execute(action,options));
            try {
                SetupIO.Safe(prefs);
                Directory.CreateDirectory(Path.GetDirectoryName(prefs));
                File.WriteAllLines(prefs,new[]{exe,plan.Ini??"",plan.Profile??""});
            } catch(Exception){} // A missing preference never changes the installation result.
        } catch(UnauthorizedAccessException err){failure=T("쓰기 권한이 없습니다. 폴더 권한과 읽기 전용 상태를 확인하세요.\n",
            "Access denied. Check directory permissions and read-only files.\n")+err.Message;}
        catch(Exception err){failure=err.Message;}
        finally {SetBusy(false);}
        SelectPath(exe,true,false,false,result);
        if(failure!=null)MessageBox.Show(this,failure,Text,MessageBoxButtons.OK,MessageBoxIcon.Warning);
    }
    [STAThread] public static void Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string file=null,ini=null,profile=null;
        try {
            var local=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ModOrganizer.exe");
            if(File.Exists(prefs)) {
                var saved=SetupIO.Read(prefs).Split(new[]{"\r\n","\n"},StringSplitOptions.None);
                if(saved.Length>=3 && File.Exists(SetupIO.Safe(saved[0]))) {
                    file=saved[0];ini=saved[1];profile=saved[2];
                }
            }
            if(file==null && File.Exists(local))file=local;
        }catch(Exception){}
        while(true)using(var main=new Manager()){
            main.rememberIni=ini;main.rememberProfile=profile;
            main.Shown+=(s,e)=>{if(file!=null && File.Exists(file))main.SelectPath(file);};
            Application.Run(main);
            if(!main.ReloadLanguage)break;
            file=main.Target;ini=main.Preview==null?null:main.Preview.Ini;
            profile=main.Preview==null?null:main.Preview.Profile;SetupIO.Korean=!SetupIO.Korean;
        }
    }
}
