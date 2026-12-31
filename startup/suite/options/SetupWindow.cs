using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;

// One window. The left side is what is installed, next to its own undo. The right side is what the last launch proved.
// SetupPlan decides everything. This class only shows a plan and asks before running one.
public sealed class SetupWindow {
    static string T(string ko,string en){return SetupIO.T(ko,en);}
    static readonly string prefs=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                              "SkyrimStartup","Setup-RC2.txt");
    public sealed class Row {
        string work;
        public string Name {get;set;}
        public string Work {get{return work;} set{work=Whole(value);}}
        public string Detail {get;set;} // Only in the detailed view.
        public string Count {get;set;}
        public string Path {get;set;}
        public string Caution {get;set;}
        public Brush Mark {get;set;}
        public Brush Edge {get;set;} // Alone it draws an empty mark: something Setup has not checked.
        public string Spoken {get{return String.Join(". ",new[]{Name,Work,Count,Detail,Path,Caution}.Where(x=>!String.IsNullOrEmpty(x)).Select(x=>x.TrimEnd('.'))).Replace("\u2060","");}}
    }
    enum Panel { Main, Review, Record }

    public readonly Window View;
    readonly TextBlock brand,headline,hint,location,instanceLabel,profileLabel,runtime,coreName,coreScope,coreState,
                       sharedName,sharedScope,sharedState,runTitle,runTime,runNote,countNote,othersNote,foundTitle,foundNote,again;
    readonly Button language,details,more,cancel,refresh,go,choose,browse,undoCore,undoShared;
    readonly ComboBox instances,profiles;
    readonly CheckBox shared,organizer;
    readonly ItemsControl features,otherFeatures,foundMods,changes;
    readonly Expander others;
    readonly TextBox record;
    readonly FrameworkElement main,review,start,target,found;
    readonly Meter meter=new Meter();
    readonly string[] remembered=new string[2];

    string exe,inspectError;
    string action,finished; // The step on the review screen, and the last one that ran.
    string failure,outcome; // What the last step reported. Any new check clears both.
    bool refused; // You turned the MO2 boost down. That holds for every profile of this MO2.
    Action<string> clipboard=Clipboard.SetText;
    Func<string> ask; // Asks for another MO2. Null when nothing was chosen.
    Func<bool> running=()=>{try {Boost.Idle();return false;}catch(Exception){return true;}};
    SetupPlan plan;
    Panel panel=Panel.Main;
    bool changing;
    bool detailed; // The last launch with every state and text conversion, instead of the short list.
    readonly List<string> watched=new List<string>(); // MO2 and the game change these while this window stays open.
    string seen;
    bool asking;
    public bool Working {get;private set;}
    public SetupPlan Preview {get{return plan;}}

    public SetupWindow() {
        using(var markup=typeof(SetupWindow).Assembly.GetManifestResourceStream("SetupWindow.xaml"))
            View=(Window)XamlReader.Load(markup);
        Find(out brand,"Brand");Find(out headline,"Headline");Find(out hint,"Hint");Find(out location,"Location");
        Find(out instanceLabel,"InstanceLabel");Find(out profileLabel,"ProfileLabel");Find(out runtime,"Runtime");
        Find(out coreName,"CoreName");Find(out coreScope,"CoreScope");Find(out coreState,"CoreState");
        Find(out sharedName,"SharedName");Find(out sharedScope,"SharedScope");Find(out sharedState,"SharedState");
        Find(out runTitle,"RunTitle");Find(out runTime,"RunTime");Find(out runNote,"RunNote");
        Find(out language,"Language");Find(out details,"Details");Find(out more,"More");Find(out cancel,"Cancel");Find(out refresh,"Refresh");
        Find(out go,"Go");Find(out browse,"Browse");Find(out undoCore,"UndoCore");Find(out undoShared,"UndoShared");
        Find(out instances,"Instances");Find(out profiles,"Profiles");Find(out shared,"Shared");Find(out organizer,"Organizer");
        Find(out features,"Features");Find(out otherFeatures,"OtherFeatures");Find(out changes,"Changes");Find(out others,"Others");
        Find(out record,"Record");Find(out main,"Main");Find(out review,"Review");Find(out target,"Target");
        Find(out start,"Start");Find(out choose,"Choose");Find(out again,"Again");Find(out countNote,"CountNote");Find(out othersNote,"OthersNote");
        Find(out found,"Found");Find(out foundTitle,"FoundTitle");Find(out foundNote,"FoundNote");Find(out foundMods,"FoundMods");
        ((Border)View.FindName("MeterHost")).Child=meter;
        var scene=(Border)View.FindName("SceneHost");
        scene.Child=new Scene();
        ((FrameworkElement)View.FindName("Header")).SizeChanged+=(s,e)=>scene.Height=e.NewSize.Height+13; // Ends just above the meter.
        var area=SystemParameters.WorkArea;
        View.Width=Math.Min(View.Width,area.Width-24);
        View.Height=Math.Min(View.Height,area.Height-24);
        using(var icon=typeof(SetupWindow).Assembly.GetManifestResourceStream("Setup.ico"))
            View.Icon=System.Windows.Media.Imaging.BitmapFrame.Create(icon,System.Windows.Media.Imaging.BitmapCreateOptions.None,
                System.Windows.Media.Imaging.BitmapCacheOption.OnLoad);

        browse.Click+=(s,e)=>Browse();
        choose.Click+=(s,e)=>Browse();
        go.Click+=(s,e)=>Primary();
        // Install opens the review, and the button there sits in the same place. A double-click must not answer it.
        go.PreviewMouseLeftButtonDown+=(s,e)=>{if(e.ClickCount>1)e.Handled=true;};
        refresh.Click+=(s,e)=>SelectPath(exe,true);
        cancel.Click+=(s,e)=>Open(Panel.Main);
        details.Click+=(s,e)=>Open(Panel.Record);
        more.Click+=(s,e)=>{detailed=!detailed;PaintRun();};
        undoCore.Click+=(s,e)=>Ask("restore-core");
        undoShared.Click+=(s,e)=>Ask("restore-options");
        // Every way to copy from the record gives the version without paths.
        DataObject.AddCopyingHandler(record,(s,e)=>{e.CancelCommand();if(!e.IsDragDrop)Copy();});
        language.Click+=(s,e)=>{SetupIO.Korean=!SetupIO.Korean;outcome=failure=null;Open(Panel.Main);if(exe!=null)SelectPath(exe,true);};
        instances.SelectionChanged+=(s,e)=>{if(!changing)SelectPath(exe,true,true);};
        profiles.SelectionChanged+=(s,e)=>{if(!changing)SelectPath(exe,true,true,true);};
        RoutedEventHandler toggled=(s,e)=>{
            if(changing)return;
            refused=shared.IsChecked!=true;
            if(refused){changing=true;organizer.IsChecked=false;changing=false;}
            Paint();
        };
        shared.Checked+=toggled;shared.Unchecked+=toggled;organizer.Checked+=toggled;organizer.Unchecked+=toggled;
        View.PreviewDragOver+=(s,e)=>{e.Effects=!Working && Dropped(e)!=null?DragDropEffects.Copy:DragDropEffects.None;e.Handled=true;};
        View.Drop+=(s,e)=>{var file=Dropped(e);if(!Working && file!=null)SelectPath(file);};
        View.Closing+=(s,e)=>{if(Working)e.Cancel=true;};
        View.Activated+=(s,e)=>Returned();
        ask=()=>{
            var f=new Microsoft.Win32.OpenFileDialog{Title=T("사용 중인 MO2 선택","Select your MO2"),
                Filter="Mod Organizer 2|ModOrganizer.exe",CheckFileExists=true};
            return f.ShowDialog(View)==true?f.FileName:null;
        };
        View.SourceInitialized+=(s,e)=>DarkTitle(new WindowInteropHelper(View).Handle);
        Paint();
    }
    void Find<E>(out E element,string name){element=(E)View.FindName(name);}
    static string Dropped(DragEventArgs e) {
        var list=e.Data.GetData(DataFormats.FileDrop) as string[];
        return list!=null && list.Length==1?list[0]:null;
    }
    string Times() {
        return String.Join(" ",watched.Select(x=>{try {return File.GetLastWriteTimeUtc(x).Ticks;}catch(Exception){return 0L;}}));
    }
    void Returned() {
        if(plan!=null && !asking && !Working && panel==Panel.Main && (plan.Busy!=null || Times()!=seen || Before && running()))SelectPath(exe,true);
    }
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window,int attribute,ref int value,int size);
    static void DarkTitle(IntPtr window) {
        int on=1; // Older Windows versions return an error and keep the light title bar.
        try {DwmSetWindowAttribute(window,20,ref on,4);}catch(DllNotFoundException){}
    }

    // ---- What the plan allows -------------------------------------------------------------------------------
    bool Usable {get{return plan!=null && plan.Core!=null;}}
    bool Before {get{return !Working && !Refused && (!Usable || plan.Core.CanInstall);}}
    // The game boost cannot be used here, so nothing on the result side may read as if it were.
    bool Refused {get{return plan!=null && !Working && plan.CoreError!=null;}}
    bool SharedProblem {get{return plan!=null && (plan.BackupProblem || (plan.OptionError!=null && (plan.Mo+plan.Us>0 || plan.UndoOptions)));}}
    bool OfferShared {get{return Usable && (plan.OfferOptions || plan.OfferUpdate) && (plan.Core.CanInstall || plan.Core.Active);}}
    bool Updating {get{return WithShared && plan.OfferUpdate;}}
    bool WithShared {get{return OfferShared && shared.IsChecked==true;}}
    bool WithOrganizer {get{return WithShared && (!plan.RecommendStock || organizer.IsChecked==true);}}
    bool Ready {get{return plan!=null && !SharedProblem && plan.CanStart(WithShared);}}
    bool Pick {get{return instances.Items.Count>0 && instances.SelectedIndex<0 || profiles.Items.Count>0 && profiles.SelectedIndex<0;}}
    // Installed, launched and nothing to look at.
    bool Settled {get{return Ran && plan.Report.Menu && plan.Report.Worked && plan.Report.CommonDone && !plan.Core.Relocated && plan.Report.ReviewCount==0 && !plan.LogWarning && plan.Busy==null && !SharedProblem && failure==null && outcome==null;}}
    bool Ran {get{return Usable && plan.Core.Active && plan.Report.Stamp!=null;}}

    void Browse() {
        string file;
        asking=true; // Closing the dialog activates this window. A check started there would drop the choice.
        try {file=ask();}finally {asking=false;}
        if(file!=null)SelectPath(file);
        else Returned();
    }
    // What the main button does. Its label and its click both come from here.
    enum Step { Run, Copy, Browse, Pick, Record, Install, Close, Check }
    Step Next { get {
        if(panel==Panel.Review)return Step.Run;
        if(panel==Panel.Record)return Step.Copy;
        if(plan==null)return Step.Browse;
        if(Pick)return Step.Pick;
        if(Ready)return Step.Install;
        if(Settled)return Step.Close;
        // The headlines that point at the record.
        bool look=plan.LogWarning || plan.Report.ReviewCount>0 && !plan.Core.Relocated && plan.Busy==null && !SharedProblem && outcome==null;
        return Ran && look && failure==null && !plan.BackupProblem?Step.Record:Step.Check;
    }}
    string Label(Step step) {
        switch(step) {
        case Step.Run:return action.StartsWith("install",StringComparison.Ordinal)?T("설치","Install"):T("되돌리기","Undo");
        case Step.Copy:return T("복사","Copy");
        case Step.Browse:return T("MO2 선택","Choose MO2");
        case Step.Pick:return T("선택","Choose");
        case Step.Record:return T("기록 보기","Show record");
        case Step.Install:return T("설치","Install");
        case Step.Close:return T("닫기","Close");
        default:return T("다시 확인","Check again");
        }
    }
    void Primary() {
        if(Working)return;
        switch(Next) {
        case Step.Run:Run();break;
        case Step.Copy:Copy();break;
        case Step.Browse:Browse();break;
        case Step.Pick:
            var list=instances.Items.Count>0 && instances.SelectedIndex<0?instances:profiles;
            list.Focus();list.IsDropDownOpen=true;break;
        case Step.Record:Open(Panel.Record);break;
        case Step.Install:Ask("install");break;
        case Step.Close:View.Close();break;
        default:SelectPath(exe,true);break;
        }
    }
    void Open(Panel next) {
        panel=next;
        Paint();
        // A question starts on the answer that changes nothing.
        if(next==Panel.Review)cancel.Focus();
        else if(next==Panel.Record)record.Focus();
        else Home();
    }
    void Home(){(plan==null?choose:go).Focus();}
    public void SelectPath(string file,bool preserve=false,bool instancePicked=false,bool profilePicked=false) {
        if(Working)return;
        outcome=failure=null;
        if(!preserve)refused=false;
        Check(file,preserve,instancePicked,profilePicked,preserve && !instancePicked);
    }
    // keep: the boxes you ticked for this very profile stay ticked.
    async void Check(string file,bool preserve,bool instancePicked,bool profilePicked,bool keep) {
        if(!(SynchronizationContext.Current is DispatcherSynchronizationContext))
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(View.Dispatcher));
        string ini=preserve?instances.SelectedItem as string:remembered[0];
        string profile=preserve && (!instancePicked || profilePicked)?profiles.SelectedItem as string:preserve?null:remembered[1];
        bool added=keep && WithShared,replaced=keep && WithOrganizer && plan.RecommendStock;
        var focused=Keyboard.FocusedElement as UIElement; // Disabling a control drops the keyboard focus.
        Working=changing=true;plan=null;inspectError=null;panel=Panel.Main;
        string error=null;
        try {
            exe=SetupIO.Safe(Directory.Exists(file)?Path.Combine(file,"ModOrganizer.exe"):file);
            Paint();
            watched.Clear();watched.Add(SetupPlan.LogPath);
            var all=await Task.Run(()=>Instance.Find(exe));
            instances.ItemsSource=all;
            instances.SelectedItem=all.Contains(ini)?ini:all.Length==1?all[0]:null;
            ini=instances.SelectedItem as string;
            if(all.Length==0)error=T("MO2에서 Skyrim SE 인스턴스를 먼저 만드세요.","Create a Skyrim SE instance in MO2 first.");
            string[] names=new string[0];
            string folder=null;
            if(ini!=null) {
                watched.Add(ini);
                try {
                    var found=await Task.Run(()=>new Instance(exe,ini));
                    names=found.Names;
                    watched.Add(folder=found.Profiles);
                    profile=names.Contains(profile)?profile:names.Contains(found.Selected)?found.Selected:names.Length==1?names[0]:null;
                } catch(Exception e){error=e.Message;}
            }
            profiles.ItemsSource=names;
            profiles.SelectedItem=names.Contains(profile)?profile:null;
            profile=profiles.SelectedItem as string;
            if(profile!=null)watched.Add(Path.Combine(folder,profile,"modlist.txt"));
            seen=Times(); // Before the plan reads them.
            plan=await Task.Run(()=>new SetupPlan(exe,ini,profile));
            inspectError=error;
            shared.IsChecked=OfferShared && (plan.Core.CanInstall || plan.OfferUpdate?!refused:added);
            organizer.IsChecked=replaced;
        } catch(Exception e) {
            exe=null;plan=null;inspectError=e.Message;
            instances.ItemsSource=profiles.ItemsSource=null;
        } finally {
            Working=changing=false;
            remembered[0]=remembered[1]=null;
            Paint();
            if(View.IsActive && (focused==null || !focused.Focus()))Home();
        }
    }
    void Ask(string what) {
        action=what=="install" && WithOrganizer && plan.RecommendStock?"install-all":what;
        changes.ItemsSource=Changes(what);
        Open(Panel.Review);
    }
    static string Everyone {get{return T("같은 MO2를 쓰는 다른 게임과 모든 프로필에 적용됩니다.","Applies to every game and profile that uses this MO2.");}}
    IEnumerable<Row> Changes(string what) {
        var c=plan.Core;
        var rows=new List<Row>();
        bool install=what=="install";
        if(what=="restore-core" || install && c.CanInstall) {
            rows.Add(new Row{Name=T("프로필의 모드 목록","The profile's mod list"),Path=c.List,
                Work=install?T("게임 가속 모드를 켭니다. 지금 목록은 같은 폴더에 백업합니다.","Turns the game boost mod on. The current list is backed up in the same folder."):
                    T("설치할 때 바꾼 줄만 되돌립니다.","Reverts only the lines that setup changed."),
                Caution=c.Previous==null?"":install?T("이 프로필에서는 이전판을 끕니다: ","Turns off the previous version in this profile: ")+c.Previous:
                    c.SkipPrevious?T("이전판은 지금 상태로 둡니다: ","The previous version stays as it is now: ")+c.Previous:
                    T("이전판을 다시 켭니다: ","Turns the previous version back on: ")+c.Previous+(c.Clashes?"\n"+SetupPlan.OldClash:"")});
            rows.Add(new Row{Name=T("게임 가속 모드 폴더","The game boost mod folder"),Path=c.Destination,Caution="",
                Work=install?c.Present?T("이미 있는 폴더를 그대로 씁니다.","Uses the folder that is already there."):T("새로 만듭니다.","Creates it."):
                    c.KeepsFolder()?T("그대로 둡니다. 다른 곳에서 쓰거나, 설치 전부터 있었거나, 내용이 바뀐 폴더입니다.","Stays in place. It is used elsewhere, was there before setup, or has changed."):
                    T("백업 폴더로 옮깁니다.","Moves to the backup folder.")});
        }
        if(install && Updating)
            rows.Add(new Row{Name="ModOrganizer.exe",Path=Path.GetDirectoryName(exe)+"\n"+T("원본 백업: ","Original backup: ")+Path.Combine(Path.GetDirectoryName(exe),"SkyrimStartupBoost.backup-v1"),
                Work=T("이전판의 파일을 새 파일로 바꿉니다. 게임을 띄우는 중에 MO2가 드물게 꺼지던 문제를 고쳤습니다. USVFS 파일과 원본 백업은 그대로 둡니다.",
                    "Replaces the file of an earlier release. The new one fixes a rare crash of MO2 while it starts the game. The USVFS files and the backup of the original stay as they are."),
                Caution=Everyone+(!plan.OwnIcon?"":T("\nMO2 아이콘은 기본 모양이 됩니다. 다시 바꾸려면 새 ModOrganizer.exe에 넣으세요. 예전 ModOrganizer.exe로 덮어쓰면 이번에 고친 것이 빠집니다.",
                    "\nMO2 shows its standard icon after this. To use your icon again, add it to the new ModOrganizer.exe. Copying your old ModOrganizer.exe over it removes the fix."))});
        else if(what=="restore-options" || install && WithShared) {
            bool four=install?!WithOrganizer:plan.Mo==0;
            var root=Path.GetDirectoryName(exe);
            rows.Add(new Row{Name=four?T("USVFS 파일 4개","Four USVFS files"):T("ModOrganizer.exe와 USVFS 파일 4개","ModOrganizer.exe and four USVFS files"),
                Path=root+(install?"\n"+T("백업: ","Backup: "):"\n"+T("원본: ","Originals: "))+Path.Combine(root,"SkyrimStartupBoost.backup-v1"),
                Work=install?T("원본을 백업하고 빠른 버전으로 교체합니다.","Backs up the originals and replaces them with the faster build."):
                    T("백업해 둔 원본으로 되돌립니다.","Puts the backed-up originals back."),
                Caution=Everyone+
                    (four || !plan.OwnIcon?"":install?T("\nMO2 아이콘은 기본 모양이 되고, 되돌리면 지금 아이콘으로 돌아옵니다. 설치한 뒤 아이콘을 다시 넣으려면 새 ModOrganizer.exe에 넣으세요. 예전 ModOrganizer.exe로 덮어쓰면 MO2 가속이 풀립니다.",
                        "\nMO2 shows its standard icon until you undo this. To use your icon again, add it to the new ModOrganizer.exe. Copying your old ModOrganizer.exe over it removes the boost."):
                        T("\nMO2 아이콘은 설치하기 전 모양으로 돌아갑니다.","\nMO2 goes back to the icon it had before setup."))});
        }
        return rows;
    }
    async void Run() {
        bool options=WithShared && action.StartsWith("install",StringComparison.Ordinal);
        var current=plan;
        bool update=Updating && current.Core.Active; // Nothing else on this screen would change.
        outcome=failure=null;finished=action;
        Working=true;panel=Panel.Main;Paint();
        try {
            string done=await Task.Run(()=>current.Execute(action,options));
            outcome=update || action.StartsWith("restore",StringComparison.Ordinal)?done:null;
            try {
                SetupIO.Safe(prefs);
                Directory.CreateDirectory(Path.GetDirectoryName(prefs));
                File.WriteAllLines(prefs,new[]{exe,current.Ini??"",current.Profile??""});
            } catch(Exception){} // A missing preference never changes the result.
        } catch(UnauthorizedAccessException e) {
            failure=T("쓰기 권한이 없습니다. 폴더 권한과 읽기 전용 상태를 확인하세요. ","Access denied. Check folder permissions and read-only files. ")+e.Message;
        } catch(Exception e){failure=e.Message;}
        Working=false;
        Check(exe,true,false,false,false);
    }

    // ---- Showing it -----------------------------------------------------------------------------------------
    Brush Tone(string name){return (Brush)View.FindResource(name);}
    static void Show(UIElement e,bool visible){e.Visibility=visible?Visibility.Visible:Visibility.Collapsed;}
    static void Name(DependencyObject e,string s){AutomationProperties.SetName(e,s);}
    void Say(string tone,string title,string next){Put(headline,title);headline.Foreground=Tone(tone);Put(hint,next??"");}
    // WPF may break a line between any two Hangul syllables, and before the one that follows a name such as MO2.
    // A word joiner keeps each word whole.
    static void Put(TextBlock block,string s){block.Text=Whole(s);Name(block,s);}
    static string Whole(string s){return Regex.Replace(s,@"(?<=[\uAC00-\uD7A3])(?=[\uAC00-\uD7A3.,)])|(?<=[0-9A-Za-z)])(?=[\uAC00-\uD7A3])","\u2060");}

    void Paint() {
        var c=plan==null?null:plan.Core;
        View.Title=T("Skyrim Startup Boost 설치","Skyrim Startup Boost Setup");
        brand.Text="Skyrim Startup Boost  "+Pins.Release;
        language.Content=SetupIO.Korean?"English":"한국어";
        instanceLabel.Text=T("인스턴스","Instance");profileLabel.Text=T("프로필","Profile");
        Name(instances,instanceLabel.Text);Name(profiles,profileLabel.Text);
        Name(browse,T("다른 MO2 선택","Choose another MO2"));
        browse.Content=T("변경","Change");
        coreName.Text=T("게임 가속","Game boost");
        Put(coreScope,T("SKSE 본체입니다. 선택한 프로필에만 적용합니다.","The SKSE core. Applies to the selected profile only."));
        sharedName.Text=T("MO2 가속","MO2 boost");
        Put(sharedScope,T("공용 파일(MO2, USVFS)입니다. 이 MO2를 쓰는 모든 게임과 프로필에 적용합니다.","Shared files (MO2, USVFS). Applies to every game and profile that uses this MO2."));
        undoCore.Content=undoShared.Content=T("되돌리기","Undo");
        Name(undoCore,T("게임 가속 되돌리기","Undo game boost"));Name(undoShared,T("MO2 가속 되돌리기","Undo MO2 boost"));
        cancel.Content=panel==Panel.Record?T("닫기","Close"):T("취소","Cancel");
        refresh.Content=T("다시 확인","Check again");
        details.Content=T("기록 보기","Show record");
        choose.Content=Label(Step.Browse);
        Put(again,T("이미 설치했다면 같은 MO2를 고르세요. 설치 상태와 마지막 결과가 나옵니다.","Already installed? Choose the same MO2 to see its state and the last result."));
        Show(start,plan==null && !Working);

        string folder=exe==null?"":Path.GetDirectoryName(exe);
        location.Text=folder.Length>34?Path.GetPathRoot(folder)+"\u2026\\"+Path.GetFileName(folder):folder;
        location.ToolTip=exe;
        Show(target,exe!=null);
        bool several=instances.Items.Count>1;
        Show(instances,several);Show(instanceLabel,several);
        runtime.Text=c==null || c.Runtime==null?"":"Skyrim SE "+c.Runtime;
        runtime.ToolTip=c==null?null:c.Instance.Game;

        PaintCore(c);
        PaintShared();
        PaintRun();
        Describe(c);
        if(panel==Panel.Review) {
            bool install=action.StartsWith("install",StringComparison.Ordinal);
            Say("Frost",install?T("다음을 바꿉니다","Setup will change the following"):T("다음을 되돌립니다","Setup will undo the following"),
                Ran && plan.LogWarning?T("마지막 실행에 오류가 있었습니다. 원인을 확인할 때까지 게임에서 저장하지 마세요.","The last launch reported an error. Do not save in game until you know why."):
                T("게임과 MO2를 닫아 둔 채로 진행하세요.","Keep the game and MO2 closed."));
        }
        if(panel==Panel.Record){Say("Frost",T("기록","Record"),T("문제를 알릴 때 함께 보내 주세요. 복사하면 경로와 프로필 이름은 빠집니다.","Send this along when you report a problem. The copy leaves out paths and the profile name."));record.Text=Report();}

        Show(main,panel==Panel.Main);Show(review,panel==Panel.Review);Show(record,panel==Panel.Record);
        meter.Set(plan==null || panel!=Panel.Main?0:Installed(),SharedProblem || plan!=null && plan.LogWarning?Tone("Health"):Tone("Stamina"),Working);
        Name(meter,T("설치 상태","Installed parts"));

        cancel.IsCancel=true;
        Show(cancel,panel!=Panel.Main);
        Show(go,plan!=null || Working);
        if(!Working) { // The buttons keep their places during a check, so the window does not jump.
            bool home=panel==Panel.Main && plan!=null;
            go.Content=Label(Next);
            go.IsDefault=home && Next!=Step.Install;
            choose.IsDefault=plan==null;
            Show(refresh,home && Next!=Step.Check);
            Show(details,home && Next!=Step.Record);
        }
        foreach(var e in new UIElement[]{go,refresh,details,language,browse,instances,profiles,shared})e.IsEnabled=!Working;
        View.Cursor=Working?Cursors.AppStarting:null;
    }
    // Full means that everything you chose is in place. The MO2 boost is optional, so leaving it out is complete too.
    // A file of an earlier release still has to be replaced.
    double Installed() {
        double core=plan.Core!=null && plan.Core.Active?1:0,files=plan.Mo+plan.Us,current=files-(plan.OldOrganizer?1:0);
        return files==0?core:(core+(plan.KeptOrganizer?1:current/5))/2;
    }
    void State(TextBlock block,string tone,string text) {
        block.Text=(plan==null || Working?"":tone=="Ash"?"\u25C7  ":"\u25C6  ")+Whole(text);
        Name(block,text);
        block.Foreground=Tone(plan!=null && !Working && tone=="Ash"?"Frost":tone);
    }
    void PaintCore(CoreInstall c) {
        Show(undoCore,c!=null && c.Undo);
        undoCore.IsEnabled=!Working && plan!=null && plan.Busy==null;
        string problem=inspectError??(plan==null?null:plan.CoreError);
        string tone="Ash",text="";
        if(Working)text=T("확인하고 있습니다.","Checking.");
        else if(plan==null)text=T("게임이 파일을 읽고 모드를 준비하는 시간을 줄입니다.","Shortens file reads and mod start-up in the game.");
        else if(Pick)text=T("프로필을 고르면 확인합니다.","Choose a profile to check it.");
        else if(c==null || c.Interrupted || c.Changed || problem!=null){tone="Health";text=First(problem)??T("설치가 끝나지 않았습니다.","Setup did not finish.");}
        else if(c.Manual!=null){tone="Stamina";text=T("직접 설치했습니다. MO2에서 관리하세요: ","Installed by hand. Manage it in MO2: ")+c.Manual;}
        else if(c.Active){tone="Stamina";text=T("설치됨","Installed")+(c.Previous==null?"":T(". 이전판은 꺼 두었습니다: ",". Previous version is off: ")+c.Previous);}
        else if(c.Disabled){tone="Septim";text=T("MO2에서 꺼져 있습니다.","Turned off in MO2.");}
        else if(c.CanInstall)text=T("설치 전","Not installed")+(c.Previous==null?"":T(". 설치하면 이전판을 끕니다: ",". Setup turns off the previous version: ")+c.Previous);
        State(coreState,tone,text);
    }
    void PaintShared() {
        Show(undoShared,plan!=null && plan.UndoOptions);
        undoShared.IsEnabled=!Working && plan!=null && plan.Busy==null;
        bool offer=!Working && OfferShared && !Pick;
        Show(shared,offer);
        Show(organizer,offer && plan.RecommendStock && !plan.OfferUpdate);
        shared.Content=plan!=null && plan.OfferUpdate?T("MO2 가속을 새 판으로 바꾸기","Update the MO2 boost"):plan!=null && plan.RecommendStock?T("MO2 가속도 설치 (USVFS만)","Install the MO2 boost too (USVFS only)"):T("MO2 가속도 설치","Install the MO2 boost too");
        organizer.Content=T("MO2 실행 파일도 교체 (메뉴가 늦게 뜰 수 있음)","Replace ModOrganizer.exe too (the menu may open later)");
        organizer.IsEnabled=!Working && WithShared;
        string tone="Ash",text="";
        if(Working)text=T("확인하고 있습니다.","Checking.");
        else if(plan==null)text=T("MO2가 게임을 띄우는 시간을 줄입니다. 선택 사항입니다.","Shortens the time MO2 needs to launch the game. Optional.");
        else if(SharedProblem){tone="Health";text=First(plan.OptionError);}
        else if(plan.KeptOrganizer){tone="Stamina";text=T("USVFS 설치됨. MO2는 원본을 유지합니다.","USVFS installed. MO2 stays original.");}
        else if(plan.OfferUpdate){tone="Septim";text=T("이전판이 설치되어 있습니다. 게임을 띄우는 중에 MO2가 드물게 꺼질 수 있습니다.","Installed by an earlier release. In rare cases its MO2 closes while it starts the game.");}
        else if(plan.Mo+plan.Us==5){tone="Stamina";text=T("설치됨","Installed");}
        else if(plan.OptionError!=null)text=T("지금 쓰는 파일은 지원하는 원본과 달라 바꾸지 않습니다. ","These files differ from the supported originals and stay as they are. ")+
            (plan.Core!=null && (plan.Core.CanInstall || plan.Core.Active)?T("게임 가속은 그대로 쓸 수 있습니다. ","The game boost still works. "):"")+
            First(plan.FileIssues[0]??plan.FileIssues[1]??plan.OptionError);
        else text=T("설치 전","Not installed")+(plan.RecommendStock?T(". 1.7.104에서는 MO2 원본을 유지하는 편이 좋습니다.",". Keeping the original MO2 is recommended on 1.7.104."):"");
        State(sharedState,tone,text);
    }
    void PaintRun() {
        var r=plan==null?null:plan.Report;
        bool installed=plan!=null && !Working && plan.Core!=null && plan.Core.Active;
        bool before=Before;
        bool first=before && plan==null;
        runTitle.Text=first?T("진행 순서","How it works"):before?T("설치하기 전에","Before you install"):T("마지막 실행","Last launch");
        runTime.Text=Ran?Date(r.Stamp):"";
        Show(more,Ran);
        more.Content=detailed?T("간단히","Less"):T("자세히","Details");
        var used=new List<Row>();
        var idle=new List<Row>();
        var states=new List<RunResults.State>();
        if(!Ran) {
            Put(runNote,Working || before?"":Refused?T("게임 가속을 쓸 수 없어 보여 줄 결과가 없습니다. 이유는 왼쪽에 있습니다.",
                  "The game boost cannot be used, so there is no result to show. The left side says why."):!installed || plan.Log==SetupPlan.Pending?T("SKSE로 메인 메뉴까지 실행하면 어떤 모드를 가속했는지 여기에 나옵니다.",
                  "Launch SKSE to the main menu, and this side shows which mods were accelerated."):plan.Log);
            if(first)foreach(var step in new[]{
                new[]{T("1. MO2 선택","1. Choose MO2"),T("게임과 MO2를 먼저 닫으세요. 고르기만 해서는 파일이 바뀌지 않습니다.","Close the game and MO2 first. Choosing does not change any file.")},
                new[]{T("2. 설치","2. Install"),T("바꿀 파일을 먼저 보여 주고, 원본을 백업한 뒤 바꿉니다.","You see every file first. Originals are backed up before they change.")},
                new[]{T("3. 게임 실행","3. Launch the game"),T("설치한 프로필에서 SKSE로 메인 메뉴까지 갑니다.","Run SKSE to the main menu in the profile you installed to.")},
                new[]{T("4. 결과 확인","4. See the result"),T("게임과 MO2를 닫고 돌아오면 가속한 모드가 나옵니다.","Close both and come back to see which mods were accelerated.")}})
                used.Add(new Row{Name=step[0],Work=step[1],Mark=Tone("Ash")});
            else if(before) {
                string yours=T("직접 할 일(권장)\n","For you to do (recommended)\n");
                foreach(var step in new[]{
                    new[]{T("프로필 복제","Clone your profile"),T("MO2에서 복제해 프로필별 저장을 켜고, 왼쪽에서 그 복제본을 고릅니다.","Copy it in MO2, turn on local saves, then choose the copy on the left.")},
                    new[]{T("세이브와 캐시 백업","Back up saves and caches"),T("설치할 때 백업되지 않으니 따로 복사해 두세요. 캐시 위치:","Setup does not back these up, so keep your own copies. The caches are in")+"\n%LOCALAPPDATA%\\SkyrimStartup"}})
                    used.Add(new Row{Name=step[0],Work=yours+step[1],Edge=Tone("Ash")});
                used.Add(new Row{Name=T("게임과 MO2 닫기","Close game and MO2"),Mark=Tone(plan.Busy==null?"Stamina":"Septim"),
                    Work=plan.Busy==null?T("확인됨. 모두 닫혀 있습니다.","Checked. Both are closed."):T("실행 중인 프로그램을 닫아야 설치할 수 있습니다.","Setup cannot install until the running program is closed.")});
            }
        } else {
            bool all=r.Common=="3/3";
            var common=(all?new[]{T("파일 읽기","File reads"),T("문자열","strings"),T("형 변환","casts")}:r.Original?new string[0]:new[]{T("문자열","Strings"),T("형 변환","casts")}).Concat(r.CommonWork).ToList();
            if(common.Count>0)common[0]=Char.ToUpperInvariant(common[0][0])+common[0].Substring(1); // It starts the sentence.
            string parts=String.Join(", ",common);
            bool many=r.CommonWork.Count>0 && common.Count>1; // Too long for one line, so the names go into the detailed view.
            string brief=many?T(common[0]+" 등 "+common.Count+"가지",common[0]+" and "+(common.Count-1)+" more"):parts;
            Put(runNote,(detailed?T("공통 "+r.CommonLabel+" · 모드 전용 "+r.Active+" · 추가 연동 "+r.Extras+" · 문자 변환 "+r.Conversions+"\n",
                "Common "+r.CommonLabel+" · dedicated "+r.Active+" · added "+r.Extras+" · text conversion "+r.Conversions+"\n"):"")+(r.Menu?"":T("메인 메뉴까지 간 기록이 없습니다. ","This launch did not reach the main menu. "))+
                T("모든 프로필이 함께 쓰는 기록이므로 시각을 확인하세요.","All profiles share this record, so check the time."));
            int problems=0;
            bool absent=false;
            used.Add(new Row{Name=T("공통 가속","Common"),Mark=Tone(r.CommonDone?"Stamina":"Septim"),Detail=detailed && many && r.CommonDone?Whole(parts):"",
                Work=all?brief:
                    r.Original?(brief==""?"":brief+". ")+T("파일 읽기, 문자열, 형 변환은 FasterSaveAndStartupLoading 같은 원본 모드에 맡겼습니다. StreamCeilingFix도 켰다면 원본 모드를 끄세요. 그래야 파일 읽기가 빨라집니다.",
                        "File reads, strings and casts are left to the original mod, such as FasterSaveAndStartupLoading. If StreamCeilingFix is on too, turn the original mod off to speed up file reads."):
                    r.CommonDone?brief+T(". 파일 읽기는 먼저 쓰고 있던 "+r.Reader+"에 맡겼습니다. 할 일은 없습니다.",
                        ". File reads are left to "+r.Reader+", which had them first. This needs no action."):
                    T("기록 부족: ","Incomplete record: ")+r.Common+(many?T("\n작동 확인: ","\nConfirmed: ")+String.Join(", ",r.CommonWork):"")});
            foreach(var e in r.Rows.OrderByDescending(x=>x.NeedsReview).ThenBy(x=>x.Unsupported || x.Shared)) {
                if(e.Common && e.Status==RunResults.State.Used)continue; // Named in the row above.
                bool shown=e.NeedsReview || e.Unsupported || e.Shared || e.Status==RunResults.State.Used || e.TextStatus==RunResults.State.Used;
                string work=shown && e.Status==RunResults.State.Used?e.Task:RunResults.Caption(e.Status)+". "+e.Evidence;
                if(e.TextStatus==RunResults.State.Used && e.Status!=RunResults.State.Used)work+=T(", 문자 변환 ",", text conversion ")+RunResults.Times(e.TextUses);
                // Missing mods share one line below the list instead of repeating it on every row.
                bool missing=!shown && !e.Common && (e.Status==RunResults.State.Missing || e.Status==RunResults.State.Unknown);
                if(e.NeedsReview || e.Unsupported || e.Shared || !shown && !missing)work+="\n"+e.Guidance;
                absent|=missing;
                string kind=!detailed || !shown?"":String.Join(" · ",new[]{e.Extra?T("추가 연동","Added"):null,e.TextStatus.HasValue?T("문자 변환 ","Text conversion: ")+e.TextLabel:null}.Where(x=>x!=null));
                var row=new Row{Name=e.Name,Detail=Whole(kind),Work=work,Count=!e.Failed && (e.Status==RunResults.State.Used || e.Status==RunResults.State.Partial)?RunResults.Times(e.Uses):null,Mark=Tone(e.Failed?"Health":e.NeedsReview?"Septim":!shown || e.Unsupported && e.Status==RunResults.State.Off?"Pewter":"Stamina")};
                if(e.NeedsReview)used.Insert(problems++,row); // Above everything that works.
                else (shown?used:idle).Add(row);
                if(!shown)states.Add(e.Status);
            }
            Put(othersNote,absent?T("감지되지 않은 모드를 쓰고 있다면 MO2에서 켜져 있는지와 SKSE 로그를 확인하세요.",
                "If you do use a mod that was not detected, check that it is enabled in MO2, then check the SKSE log."):"");
            Show(othersNote,absent);
        }
        Show(runNote,runNote.Text!="");
        Put(countNote,used.Any(x=>x.Count!=null)?T("횟수는 가속한 처리 수입니다. 줄어든 시간은 아닙니다.","The numbers count accelerated calls, not time saved."):"");
        Show(countNote,countNote.Text!="");
        PaintFound(!Ran && !Working && !Refused);
        features.ItemsSource=used;
        otherFeatures.ItemsSource=idle;
        Show(others,idle.Count>0);
        // Not every one of these failed: most were not detected or left no record. The header says which.
        others.Header=T("그 외 기능 "+idle.Count+"개",idle.Count+" other feature"+(idle.Count==1?"":"s"))+(states.Count==0?"":" · ")+
            String.Join(" · ",states.GroupBy(x=>x).Select(x=>RunResults.Caption(x.Key)+" "+x.Count()));
    }
    // Until the first launch: which supported mods this profile has. Whether they are accelerated is only known after a launch.
    void PaintFound(bool visible) {
        bool all=plan==null || plan.Supported==null;
        var names=(all?RunResults.Targets.Select(x=>x[0]):plan.Supported).ToList();
        Show(found,visible);
        foundTitle.Text=all?T("가속하는 모드","Mods it accelerates"):names.Count==0?T("이 프로필에는 지원 모드가 없습니다","No supported mods in this profile"):
            T("이 프로필의 지원 모드 "+names.Count+"개",names.Count+" supported mod"+(names.Count==1?"":"s")+" in this profile");
        Put(foundNote,!all && names.Count==0?T("모든 모드에 쓰는 공통 가속은 그대로 적용합니다.","The common acceleration still applies to every mod."):
            T("게임이나 모드 버전이 맞지 않으면 그 모드는 원래 방식으로 처리합니다.","A mod keeps its original behavior when its version or the game's is not supported.")+
            (all || !Before?"":T(" 실제로 가속한 모드는 설치하고 게임을 한 번 실행하면 여기에 나옵니다."," After setup and one launch, this side shows which ones were accelerated.")));
        foundMods.ItemsSource=names.Select(x=>new Row{Name=x,Mark=Tone("Ash")}).ToList();
    }
    static string Date(string stamp) {
        DateTime t;
        return DateTime.TryParseExact(stamp,"MM-dd HH:mm",System.Globalization.CultureInfo.InvariantCulture,
            System.Globalization.DateTimeStyles.None,out t)?t.ToString(T("M월 d일 HH:mm","MMM d, HH:mm"),System.Globalization.CultureInfo.InvariantCulture):stamp;
    }
    static string First(string s){return String.IsNullOrEmpty(s)?null:s.Split('\n')[0].Trim();}

    // The most serious state wins. Every headline comes with what to do next.
    void Describe(CoreInstall c) {
        if(Working){Say("Frost",Doing()??T("확인하고 있습니다","Checking"),"");return;}
        if(plan==null) {
            if(inspectError!=null)Say("Health",T("MO2를 확인하지 못했습니다","Could not check this MO2"),inspectError);
            else Say("Frost",T("사용 중인 MO2를 선택하세요","Choose the MO2 you use"),
                T("ModOrganizer.exe나 MO2 폴더를 이 창에 끌어다 놓아도 됩니다.","You can also drop ModOrganizer.exe or its folder here."));
            return;
        }
        string failed=failure==null?"":failure.TrimEnd(' ','.')+". "; // The warnings below still apply after a failed step.
        if(plan.BackupProblem){Say("Health",T("원본 백업이 없거나 손상됐습니다","The original backup is missing or damaged"),
            failed+T("게임을 실행하지 말고 백업 폴더를 그대로 두세요. 모드팩 배포자에게 같은 버전의 원본 파일을 요청하세요.",
              "Do not start the game, and keep the backup folder. Ask your pack maintainer for the same original files."));return;}
        if(failure!=null){Say("Health",T("작업을 끝내지 못했습니다","That did not finish"),!plan.LogWarning?failure:
            failed+T("마지막 실행에도 오류가 있었으니 원인을 알 때까지 게임에서 저장하지 마세요.","The last launch reported an error too. Do not save in game until you know why."));return;}
        if(plan.LogWarning){Say("Health",T("마지막 실행에 문제가 있었습니다","The last launch had a problem"),
            plan.Report.WarningSource==null?Regex.Replace(plan.Log,"^[^·]*· ",""):plan.Report.WarningSource+
            T(". 원인을 알 때까지 게임에서 저장하지 마세요.",". Do not save in game until you know why."));return;}
        if(plan.Busy!=null){Say("Septim",T("게임과 MO2를 닫으세요","Close the game and MO2"),
            T("파일을 바꾸거나 결과를 읽으려면 먼저 닫아야 합니다. 실행 중: ","They must be closed before setup can change files or read results. Running: ")+
            plan.Busy.Substring(plan.Busy.LastIndexOf(' ')+1));return;}
        if(SharedProblem){Say("Health",T("MO2 가속 파일을 먼저 확인하세요","Check the MO2 boost files first"),
            First(plan.OptionError)+T(" 해결한 다음 게임을 실행하세요."," Fix this before you start the game."));return;}
        if(Pick){Say("Frost",instances.SelectedIndex<0?T("인스턴스를 선택하세요","Choose an instance"):T("프로필을 선택하세요","Choose a profile"),
            T("선택만으로는 파일을 바꾸지 않습니다.","Choosing one does not change any file."));return;}
        if(c!=null && c.Changed){Say("Health",T("설치한 뒤 게임 가속 파일이 바뀌었습니다","The game boost files changed after setup"),
            T("되돌리기를 누르면 프로필만 복구하고 바뀐 폴더는 남겨 둡니다.","Undo restores the profile and keeps the changed folder."));return;}
        if(c!=null && c.Interrupted){Say("Health",T("설치가 중간에 멈춘 기록이 있습니다","An earlier setup stopped halfway"),
            T("게임 가속의 되돌리기를 누르면 정리됩니다.","Undo the game boost to clean it up."));return;}
        string problem=inspectError??plan.CoreError;
        if(problem!=null || c==null){Say("Health",T("이 프로필에는 설치할 수 없습니다","Setup cannot use this profile"),First(problem));return;}
        if(c.Disabled){Say("Septim",T("게임 가속이 MO2에서 꺼져 있습니다","The game boost is turned off in MO2"),
            T("MO2에서 다시 켜거나, 쓰지 않으려면 되돌리기를 누르세요.","Turn it back on in MO2, or undo it if you no longer want it."));return;}
        if(outcome!=null && finished=="install"){Say("Frost",T("MO2 가속을 새 판으로 바꿨습니다","MO2 boost updated"),outcome);return;}
        if(outcome!=null){Say("Frost",finished=="restore-core"?T("게임 가속을 되돌렸습니다","Game boost undone"):T("MO2 가속을 되돌렸습니다","MO2 boost undone"),(outcome+" "+(plan.UndoOptions?T("MO2 가속은 아직 설치되어 있습니다.","The MO2 boost is still installed."):
            c.Undo?T("게임 가속은 아직 설치되어 있습니다.","The game boost is still installed."):"")).TrimEnd());return;}
        if(c.Relocated){Say("Septim",T("복제하거나 옮긴 프로필입니다","This profile was copied or moved"),
            T("설치 기록이 다른 프로필에서 왔습니다. 결과의 시각이 이 프로필을 실행한 때인지 확인하세요. 되돌리기는 이 프로필만 바꿉니다.",
              "Its install record came from another profile. Check that the time of the result is a launch of this profile. Undo changes this profile only."));return;}
        if(!c.Active){Say("Frost",T("설치할 수 있습니다","Ready to install"),
            plan.OptionError!=null?T("게임 가속만 설치합니다. MO2 파일은 그대로 둡니다.","Installs the game boost only. MO2 files stay as they are."):
            T("설치를 누르면 바꿀 파일을 먼저 보여 주고, 그 파일만 백업합니다.","You will see every file it changes first. Only those files are backed up."));return;}
        if(Updating){Say("Frost",T("MO2 가속의 새 판이 있습니다","There is an update for the MO2 boost"),
            T("설치를 누르면 ModOrganizer.exe만 바꿉니다. 게임 가속은 그대로입니다.","Install replaces only ModOrganizer.exe. The game boost stays as it is."));return;}
        if(!plan.Report.Menu){Say("Frost",T("설치했습니다","Installed"),
            T("MO2에서 이 프로필을 고르고 SKSE로 메인 메뉴까지 실행하세요. 게임과 MO2를 닫고 돌아오면 결과가 나옵니다.",
              "In MO2, choose this profile and run SKSE to the main menu. Close both and come back to see the result."));return;}
        var r=plan.Report;
        int used=r.Active+r.Extras,open=r.ReviewCount;
        if(open>0){Say("Septim",r.Worked?T("작동했지만 확인할 기능이 "+open+"개 있습니다","Working, with "+open+" feature"+(open==1?"":"s")+" to check"):
            T("확인할 기능이 "+open+"개 있습니다",open+" feature"+(open==1?"":"s")+" to check"),
            T("오른쪽 목록 맨 위에 이유와 할 일이 있습니다.","The list on the right shows the reason and what to do."));return;}
        if(!r.Worked) {
            if(r.OnlyCompared)Say("Frost",T("원본과 비교만 했습니다","Compared with the original only"),T("이번 실행에서 가속한 작업은 없습니다.","Nothing was accelerated in this launch."));
            else Say("Septim",T("가속한 기록이 없습니다","No record of acceleration"),
                T("시각을 확인하고, 이 프로필에서 SKSE로 메인 메뉴까지 다시 실행하세요.","Check the time, then run SKSE to the main menu again in this profile."));
            return;
        }
        Say("Frost",used>0?T("모드 기능 "+used+"개를 가속했습니다","Accelerated "+used+" mod feature"+(used==1?"":"s")):
            r.CommonCount==0 && r.CommonWork.Count==0?T("문자 변환만 작동했습니다","Only text conversion ran"):
            !r.CommonDone?T("공통 가속이 일부만 확인됐습니다","Common acceleration is partly confirmed"):T("공통 가속이 작동했습니다","Common acceleration is working"),
            // The headline counts mods, so a gap in the common record needs its own words here.
            !r.CommonDone?T("공통 가속은 이 기록으로 확인하지 못했습니다. 게임을 한 번 더 실행해 보세요.",
                "This record does not confirm the common acceleration. Launch the game once more."):
            plan.RecommendStock && plan.Mo==1?T("메뉴가 늦게 뜨면 MO2 가속을 되돌린 뒤 USVFS만 다시 설치하세요.","If the menu opens late, undo the MO2 boost and install it again with USVFS only."):
            ((r.Seconds>0?T("게임 가속이 로드된 뒤 메인 메뉴까지 "+r.Seconds.ToString("0")+"초 걸렸습니다. ","The main menu opened "+r.Seconds.ToString("0")+" seconds after the game boost loaded. "):"")+
            // The core's log does not say if StreamCeilingFix is on. The row on the right says what to do then.
            (r.Original?T("오른쪽의 공통 가속 줄을 확인하세요.","Check the Common row on the right."):T("더 할 일은 없습니다.","Nothing else to do."))));
    }
    string Doing() {
        return exe==null || plan==null || action==null?null:action.StartsWith("install",StringComparison.Ordinal)?T("설치하고 있습니다","Installing"):T("되돌리고 있습니다","Undoing");
    }

    // ---- Record ---------------------------------------------------------------------------------------------
    string Report() {
        return "Skyrim Startup Boost "+Pins.Release+"\r\n\r\n"+coreName.Text+": "+AutomationProperties.GetName(coreState)+"\r\n"+sharedName.Text+": "+AutomationProperties.GetName(sharedState)+
            "\r\n"+T("마지막 실행","Last launch")+": "+plan.Log+"\r\n\r\n"+plan.Details;
    }
    // Hashes, counters and known names only. Error texts stay out, because they may contain paths or names.
    public string Shareable() {
        var c=plan.Core;
        string core=c==null || plan.CoreError!=null || c.Interrupted || c.Changed?T("확인 필요","needs attention"):
            c.Active?T("설치됨","installed"):c.Disabled?T("MO2에서 꺼짐","turned off in MO2"):T("설치 전","not installed");
        return "Full "+Pins.Release+", Skyrim "+(c==null?"?":c.Runtime)+"\r\n"+coreName.Text+": "+core+"\r\n"+plan.Log+"\r\n\r\n"+
            plan.Facts+"\r\n"+plan.Report.Diagnostics();
    }
    void Copy() {
        try {clipboard(Shareable());go.Content=T("복사했습니다","Copied");}
        catch(ExternalException){go.Content=T("다시 복사","Copy again");Say("Septim",T("복사하지 못했습니다","Could not copy"),
            T("다른 프로그램이 클립보드를 쓰고 있습니다. 잠시 뒤 다시 누르세요.","Another program is using the clipboard. Try again in a moment."));}
    }

    [STAThread] public static void Main() {
        var window=new SetupWindow();
        string file=null;
        try {
            var local=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ModOrganizer.exe");
            if(File.Exists(prefs)) {
                var saved=SetupIO.Read(prefs).Split(new[]{"\r\n","\n"},StringSplitOptions.None);
                if(saved.Length>=3 && File.Exists(SetupIO.Safe(saved[0]))) {
                    file=saved[0];window.remembered[0]=saved[1];window.remembered[1]=saved[2];
                }
            }
            if(file==null && File.Exists(local))file=local;
        } catch(Exception){} // An unreadable preference means choosing MO2 again.
        window.View.Loaded+=(s,e)=>{if(file!=null)window.SelectPath(file);};
        new Application().Run(window.View);
    }
}

// The game's own gauge: a long bar with pointed ends. It fills with the installed parts and moves while setup works.
public sealed class Meter : FrameworkElement {
    public static readonly DependencyProperty LevelProperty=DependencyProperty.Register("Level",typeof(double),typeof(Meter),
        new FrameworkPropertyMetadata(0.0,FrameworkPropertyMetadataOptions.AffectsRender));
    static readonly Brush trough=new SolidColorBrush(Color.FromRgb(0x1B,0x1F,0x21)),edge=new SolidColorBrush(Color.FromRgb(0x8E,0x99,0x9D));
    Brush fill=Brushes.Transparent;
    bool busy,empty=true;
    public double Level {get{return (double)GetValue(LevelProperty);} set{SetValue(LevelProperty,value);}}
    public void Set(double level,Brush brush,bool working) {
        bool moving=SystemParameters.ClientAreaAnimation;
        fill=working?edge:brush;
        empty=level<=0 && !working;
        if(working && busy)return;
        busy=working;
        if(working)BeginAnimation(LevelProperty,moving?new DoubleAnimation(0,1,TimeSpan.FromSeconds(1.4)){
            RepeatBehavior=RepeatBehavior.Forever,EasingFunction=new SineEase{EasingMode=EasingMode.EaseInOut}}:null);
        else if(moving)BeginAnimation(LevelProperty,new DoubleAnimation(Level>level?0:Level,level,TimeSpan.FromSeconds(.45)){
            EasingFunction=new QuadraticEase{EasingMode=EasingMode.EaseOut}});
        else {BeginAnimation(LevelProperty,null);Level=level;}
        InvalidateVisual();
    }
    static Geometry Bar(double left,double right,double top,double bottom) {
        double tip=(bottom-top)/2,middle=(top+bottom)/2;
        var g=new StreamGeometry();
        using(var c=g.Open()) {
            c.BeginFigure(new Point(left,middle),true,true);
            c.PolyLineTo(new[]{new Point(left+tip,top),new Point(right-tip,top),new Point(right,middle),new Point(right-tip,bottom),new Point(left+tip,bottom)},true,false);
        }
        g.Freeze();
        return g;
    }
    protected override void OnRender(DrawingContext d) {
        double w=ActualWidth,h=ActualHeight;
        if(w<60)return;
        var pen=new Pen(edge,1);
        d.DrawGeometry(edge,null,Bar(0,h*.7,h*.15,h*.85));
        d.DrawGeometry(edge,null,Bar(w-h*.7,w,h*.15,h*.85));
        double left=h,right=w-h,top=h*.18,bottom=h*.82;
        if(empty) { // Nothing to measure, so only a divider. An empty gauge looks like a text box.
            d.DrawRectangle(edge,null,new Rect(left,Math.Round(h/2),Math.Max(0,right-left),1));
            return;
        }
        d.DrawGeometry(trough,pen,Bar(left,right,top,bottom));
        double inner=right-left-6;
        if(busy) {
            // Draw outwards from the middle, the way the game's gauges refill.
            double half=inner/2*Math.Max(.04,Level),middle=(left+right)/2;
            d.PushOpacity(1-.7*Level);
            d.DrawGeometry(fill,null,Bar(middle-half,middle+half,top+2.5,bottom-2.5));
            d.Pop();
        } else if(Level>.01)d.DrawGeometry(fill,null,Bar(left+3,left+3+inner*Math.Min(1,Level),top+2.5,bottom-2.5));
    }
}
