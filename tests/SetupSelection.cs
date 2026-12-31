// Compile with Framework64 csc /codepage:65001 /r:<Full setup EXE> and the WPF assemblies.
// Run beside that EXE. The arguments are a disposable copy of the 1.7.104 fixture that qa_full.ps1 leaves behind and
// ModOrganizer.exe of an earlier release.
// It drives the real window class through choices, installs and undos, and checks what the window says about them.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

static class SetupSelectionTests {
    const BindingFlags Any=BindingFlags.Instance|BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic;
    static SetupWindow window;
    static string home,earlier,copied;static bool sound;
    static int checks;

    static void Require(bool ok,string why) {
        checks++;
        if(!ok)throw new Exception(why+" / "+Headline+" / "+Hint+" / "+Go);
    }
    static T Part<T>(string name){return (T)window.View.FindName(name);}
    static string Plain(string s){return s.Replace("\u2060","");}
    static string Headline {get{return Plain(Part<TextBlock>("Headline").Text);}}
    static string Hint {get{return Plain(Part<TextBlock>("Hint").Text);}}
    static string Go {get{return Part<Button>("Go").Content as string;}}
    static CheckBox Shared {get{return Part<CheckBox>("Shared");}}
    static CheckBox Organizer {get{return Part<CheckBox>("Organizer");}}
    static object Call(string method,params object[] args){return typeof(SetupWindow).GetMethod(method,Any).Invoke(window,args);}
    static void Set(object target,string field,object value){target.GetType().GetField(field,Any).SetValue(target,value);}
    static void Wait() {
        var until=DateTime.UtcNow.AddSeconds(30);
        do {
            var frame=new DispatcherFrame();
            var timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(20)};
            timer.Tick+=(s,e)=>{timer.Stop();frame.Continue=false;};
            timer.Start();
            Dispatcher.PushFrame(frame);
        } while(window.Working && DateTime.UtcNow<until);
        Require(!window.Working,"Timed out");
    }
    static void Click(string name) {
        var button=Part<Button>(name);
        Require(button.Visibility==Visibility.Visible && button.IsEnabled,"Cannot click "+name);
        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        Wait();
    }
    // The same button is called Go when nothing else is left to do.
    static void Recheck(){Click(Go=="다시 확인"?"Go":"Refresh");}
    static void Profile(string name){Part<ComboBox>("Profiles").SelectedItem=name;Wait();Require(window.Preview.Profile==name,"Profile "+name);}
    static string Review(string button) {
        Click(button);
        Require(Part<FrameworkElement>("Review").Visibility==Visibility.Visible,"No review");
        return String.Join("\n",Part<ItemsControl>("Changes").Items.Cast<SetupWindow.Row>().Select(x=>x.Spoken));
    }
    static string List(string profile){return Path.Combine(home,"profiles",profile,"modlist.txt");}
    // The record of a launch that the window would have read from the game's log.
    static void Launch(string rows,bool warning=false,bool loader=true) {
        var log=Path.Combine(home,"launch.log");
        File.WriteAllText(log,"ActiveStartupSuite v"+CoreInstall.Name.Split(' ')[5].Replace('.','-')+"\nSUITE_RUNTIME version=1.7.104 address_library=5\nSUITE_INIT1 disabled=0 pid=7401\n"+rows+"\nSUITE_MENU1 pid=7401\n");
        bool bad;
        SetupPlan.ReadLaunch(log,DateTime.MinValue,new StringBuilder(),out bad,"1.7.104",window.Preview.Report);
        if(loader){window.Preview.Report.CommonCount=3;window.Preview.Report.Common="3/3";}
        Require(bad==warning,"Log warning");
        Set(window.Preview,"LogWarning",bad);
        Call("Paint");
    }

    static void Choices() {
        Require(Go==null || Part<Button>("Go").Visibility!=Visibility.Visible,"Main button before MO2");
        Require(Part<Button>("Choose").IsDefault && Headline.Contains("MO2를 선택"),"First screen");
        window.SelectPath(Path.Combine(home,"ModOrganizer.exe"));Wait();
        Require(Go=="설치" && Shared.IsChecked==true && Organizer.IsChecked==false,"Recommended choice");
        Shared.IsChecked=false;
        Profile("second");
        Require(Shared.IsChecked==false && !Organizer.IsEnabled,"A refusal must hold for the next profile");
        Require(!Review("Go").Contains("USVFS"),"Refused files listed");
        Click("Cancel");
        Profile("시험 01");
        Require(Shared.IsChecked==false,"A refusal must hold on the way back");
        Shared.IsChecked=true;Organizer.IsChecked=true;
        Require(Organizer.IsEnabled,"Organizer choice");
        // This MO2 has its own icon. Say what happens to it and how to put it back without losing the boost.
        Require(Review("Go").Contains("새 ModOrganizer.exe에 넣으세요"),"What to do about the icon");
        Click("Cancel");
        Shared.IsChecked=false;Shared.IsChecked=true;
        Require(Organizer.IsChecked==false,"Turning the boost down also drops the MO2 choice");
        Organizer.IsChecked=true;
        Recheck();
        Require(Organizer.IsChecked==true,"A refresh keeps the choices of this profile");
    }
    // The steps before an install tell what Setup has checked from what is left to you.
    static void Checklist() {
        Func<SetupWindow.Row[]> steps=()=>Part<ItemsControl>("Features").Items.Cast<SetupWindow.Row>().ToArray();
        var rows=steps();
        Require(rows.Length==3 && Lines("Features")[2].Contains("모두 닫혀 있습니다") && rows[2].Mark!=null && rows[2].Edge==null,"Closed programs are not shown as checked: "+Lines("Features")[2]);
        foreach(int i in new[]{0,1})Require(Lines("Features")[i].Contains("직접 할 일") && rows[i].Mark==null && rows[i].Edge!=null,"Your own step looks checked: "+Lines("Features")[i]);
        Require(Lines("Features")[1].Contains("백업되지 않") && TextOf("Hint").Contains("그 파일만 백업"),"The backup promise covers the saves: "+TextOf("Hint"));
        var closed=rows[2].Mark;
        Set(window.Preview,"Busy","x / Close SkyrimSE");Call("Paint");
        Require(!Lines("Features")[2].Contains("모두 닫혀") && Lines("Features")[2].Contains("닫아야") && steps()[2].Mark!=closed,"A running program is shown as closed");
        Set(window.Preview,"Busy",null);Call("Paint");
        var found=window.Preview.Supported;
        Set(window.Preview,"Supported",new System.Collections.Generic.List<string>{"KID"});Call("Paint");
        Require(Part<TextBlock>("RunNote").Visibility!=Visibility.Visible && TextOf("FoundNote").Contains("게임을 한 번 실행하면"),"What comes after the install stands above the steps before it");
        Set(window.Preview,"Supported",found);Call("Paint");
        // Coming back to the window must not keep an old answer.
        var back=typeof(Window).GetMethod("OnActivated",Any);
        foreach(bool open in new[]{false,true}) {
            var before=window.Preview;
            Set(window,"running",new Func<bool>(()=>open));
            back.Invoke(window.View,new object[]{EventArgs.Empty});Wait();
            Require(ReferenceEquals(before,window.Preview)!=open,"Checked again on return: "+open);
        }
        Set(window,"running",new Func<bool>(()=>false));
        // The first step is a copy of the profile. MO2 may already be closed again when you come back.
        Func<bool> again=()=>{var before=window.Preview;back.Invoke(window.View,new object[]{EventArgs.Empty});Wait();return !ReferenceEquals(before,window.Preview);};
        var copy=Path.GetDirectoryName(List("Copy"));
        Directory.CreateDirectory(copy);
        File.Copy(List(window.Preview.Profile),List("Copy"));
        Require(again() && Part<ComboBox>("Profiles").Items.Contains("Copy"),"The new profile is missing");
        Directory.Delete(copy,true);
        Require(again() && !Part<ComboBox>("Profiles").Items.Contains("Copy"),"The deleted profile is still listed");
        File.SetLastWriteTimeUtc(window.Preview.Ini,DateTime.UtcNow);
        Require(again(),"MO2 settings changed");
        Set(window,"outcome","done");
        Require(!again() && Equals(typeof(SetupWindow).GetField("outcome",Any).GetValue(window),"done"),"Coming back drops the result of the last step");
        Set(window,"outcome",null);
        Require(Organizer.IsChecked==true,"Coming back drops the choices");
        // Windows activates this window while the dialog closes, before the choice arrives.
        string chosen=window.Preview.Exe;
        foreach(string answer in new[]{chosen,null}) {
            var before=window.Preview;
            Set(window,"running",new Func<bool>(()=>true));
            Set(window,"ask",new Func<string>(()=>{back.Invoke(window.View,new object[]{EventArgs.Empty});Require(!window.Working,"A check started behind the dialog");return answer;}));
            Call("Browse");Wait();
            Require(!ReferenceEquals(before,window.Preview) && window.Preview.Exe==chosen,"After the dialog: "+answer);
        }
        Organizer.IsChecked=true; // Choosing an MO2 starts over.
        Set(window,"running",new Func<bool>(()=>false));
    }
    static void SwitchToRecommended() {
        Require(Review("Go").Contains("ModOrganizer.exe와"),"Full install listed");
        Click("Go");
        Require(window.Preview.Mo==1 && window.Preview.Us==4 && Headline=="설치했습니다","Full install");
        Review("UndoShared");Click("Go");
        Require(window.Preview.Mo+window.Preview.Us==0 && Headline=="MO2 가속을 되돌렸습니다" && Shared.IsChecked==false,"Undo shared");
        // Looking at another step and leaving it must not rename the finished one.
        Review("UndoCore");Click("Cancel");
        Require(Headline=="MO2 가속을 되돌렸습니다","Cancel renamed the result");
        Shared.IsChecked=true;
        Require(Organizer.IsChecked==false,"An earlier MO2 choice came back");
        string changes=Review("Go");
        Require(changes.Contains("USVFS 파일 4개") && !changes.Contains("ModOrganizer.exe와"),"Recommended install listed");
        Click("Go");
        Require(window.Preview.KeptOrganizer && window.Preview.Mo==0 && window.Preview.Us==4,"Recommended install");
    }
    // ModOrganizer.exe comes from an earlier release, and the game boost is already installed.
    static void Update() {
        const string offer="MO2 가속의 새 판이 있습니다";
        string mo2=Path.Combine(home,"ModOrganizer.exe");
        Review("UndoShared");Click("Go");
        Shared.IsChecked=true;Organizer.IsChecked=true;
        Review("Go");Click("Go");
        var now=File.ReadAllBytes(mo2);
        File.Copy(earlier,mo2,true);
        Recheck();
        Require(Headline==offer && Go=="설치" && Shared.IsChecked==true && !Organizer.IsVisible && (string)Shared.Content=="MO2 가속을 새 판으로 바꾸기","No update offered: "+Shared.Content);
        Require(TextOf("SharedState").Contains("이전판이 설치되어 있습니다") && Part<Button>("UndoShared").IsVisible,"The earlier release is not named: "+TextOf("SharedState"));
        Require(Part<TextBlock>("SharedState").Text.Contains("MO2\u2060가"),"A line may break inside a word");
        Require((double)Call("Installed")<1,"The gauge is full before the update");
        // The result of the last launch comes back when the update is refused.
        Launch("SUITE_COMPAT feature=KID route=plugin_filter state=active reason=applied checked=26 used=2058 different=0");
        Require(Headline==offer && Go=="설치","The last launch hides the update");
        Shared.IsChecked=false;
        Require(Headline=="모드 기능 1개를 가속했습니다" && Go=="닫기","A refused update hides the result");
        Recheck();
        Require(Shared.IsChecked==false && Go=="다시 확인","The refusal is forgotten");
        Shared.IsChecked=true;
        string changes=Review("Go");
        Require(changes.Contains("ModOrganizer.exe") && changes.Contains("원본 백업은 그대로") && !changes.Contains("모드 목록") && !changes.Contains("아이콘"),"Update listed: "+changes);
        Click("Cancel");
        double w=window.View.Width,h=window.View.Height;
        window.View.Width=780;window.View.Height=540;
        foreach(var language in new[]{"ko","en"}) {
            window.View.UpdateLayout();
            foreach(var text in Texts((FrameworkElement)window.View.Content).Where(x=>x.IsVisible && x.TextTrimming==TextTrimming.None))
                Require(LayoutInformation.GetLayoutClip(text)==null,"Cut text of the update ("+language+"): "+Plain(text.Text));
            Click("Language");
        }
        window.View.Width=w;window.View.Height=h;window.View.UpdateLayout();
        Require(Shared.IsChecked==true,"The language button drops the update");
        Review("Go");Click("Go");
        Require(File.ReadAllBytes(mo2).SequenceEqual(now) && Headline=="MO2 가속을 새 판으로 바꿨습니다" && !Hint.Contains("아직") && Go=="다시 확인","The update");
        Require(TextOf("SharedState").EndsWith("설치됨") && !Shared.IsVisible,"After the update: "+TextOf("SharedState"));
        Require((double)Call("Installed")==1,"The gauge after the update");
        Recheck();
        Require(Headline=="설치했습니다","The result of the update stays");
        // Back to the recommended choice for the tests below.
        Review("UndoShared");Click("Go");
        Shared.IsChecked=true;
        Review("Go");Click("Go");
        Require(window.Preview.KeptOrganizer,"Recommended install after the update");
    }
    static void Results() {
        const string kid="SUITE_COMPAT feature=KID route=plugin_filter state=active reason=applied checked=26 used=2058 different=0";
        const string off="SUITE_COMPAT feature=PhotoMode route=wic_icons state=native reason=unsupported checked=0 used=0 different=0";
        const string text="SUITE_TEXT feature=PhotoMode state=active checked=1 used=17 different=0 restored=1";
        const string compare="SUITE_COMPAT feature=MenuFonts route=swf state=verified reason=sample checked=1 used=0 different=0";
        Require(Go=="다시 확인" && Headline=="설치했습니다","Before the first launch");
        Launch(kid);
        Require(Headline=="모드 기능 1개를 가속했습니다" && Go=="닫기","Accelerated");
        Launch("");
        Require(Headline=="공통 가속이 작동했습니다" && Go=="닫기","Common only");
        Require(Lines("Features").Single()=="공통 가속|파일 읽기, 문자열, 형 변환||","Common features of an older core: "+String.Join(" / ",Lines("Features")));
        // From 1.2.3.13 on there are up to seven. One line gives the number, and the detailed view names them.
        Launch("SUITE_COMPAT feature=MissingFiles route=GetFileAttributesExA state=active reason=applied checked=3 used=9 different=0\n"+
            "SUITE_COMPAT feature=SteamInput route=SteamInput006 state=active reason=applied checked=0 used=3 different=0");
        Require(Lines("Features").Single()=="공통 가속|파일 읽기 등 5가지||","Number of common features: "+String.Join(" / ",Lines("Features")));
        Click("More");
        Require(Lines("Features").Single()=="공통 가속|파일 읽기 등 5가지||파일 읽기, 문자열, 형 변환, 없는 파일 확인, Steam 입력 시작","Names of common features: "+String.Join(" / ",Lines("Features")));
        Require(TextOf("RunNote").StartsWith("공통 5 · 모드 전용 0 ·"),"The totals agree with the row: "+TextOf("RunNote"));
        Click("More");
        Launch(kid+"\n"+off.Replace("unsupported","memory"));
        Require(Headline=="작동했지만 확인할 기능이 1개 있습니다" && Go=="기록 보기","Working with a review");
        Launch(kid+"\n"+off);
        Require(Headline=="모드 기능 1개를 가속했습니다" && Go=="닫기","An unsupported version is not a problem");
        var rows=Lines("Features");
        Require(rows.Last().StartsWith("Photo Mode|미적용") && rows.Last().Contains("할 일은 없습니다") && !Lines("OtherFeatures").Any(x=>x.StartsWith("Photo Mode|")),
            "The unsupported version stays in sight: "+String.Join(" / ",rows));
        Launch(off.Replace("unsupported","memory"),false,false);
        Require(Headline=="확인할 기능이 1개 있습니다" && Go=="기록 보기","Nothing proves that it worked");
        Launch(text,false,false);
        Require(Headline=="문자 변환만 작동했습니다","Text only");
        Launch(compare,false,false);
        Require(Headline=="원본과 비교만 했습니다" && Go=="다시 확인","Compared only");
        Launch("",false,false);
        Require(Headline=="가속한 기록이 없습니다" && Go=="다시 확인","No evidence");
        Launch(kid+"\n[E] x",true);
        Require(Headline=="마지막 실행에 문제가 있었습니다" && Hint.Contains("저장하지 마세요") && Go=="기록 보기","Launch error");
        Require(Review("UndoShared").Length>0 && Hint.Contains("저장하지 마세요"),"Launch error during a review");
        Click("Cancel");
    }
    static string[] Lines(string list){return Part<ItemsControl>(list).Items.Cast<SetupWindow.Row>().Select(x=>(x.Name+"|"+x.Work+"|"+x.Count+"|"+x.Detail).Replace("\u2060","")).ToArray();}
    static string TextOf(string name){return Plain(Part<TextBlock>(name).Text);}
    // A row keeps everything the counters and the reasons say, also when the feature did nothing.
    static void Reasons() {
        Launch("SUITE_MODULE1 module=CompassWait native=runtime_170104\n"+
            "SUITE_COMPAT feature=CRDW route=FindFirstFileA state=native reason=no_eligible_input checked=0 used=0 different=0\n"+
            "SUITE_COMPAT feature=PhotoMode route=wic_icons state=active reason=applied checked=1 used=129 different=0\n"+
            "SUITE_TEXT feature=PhotoMode state=active checked=1 used=936 different=0 restored=1");
        Require(Lines("Features").Any(x=>x.StartsWith("Photo Mode|") && !x.Contains("문자 변환") && x.EndsWith("|129회|")),"Short list: "+String.Join(" / ",Lines("Features")));
        Require(Part<ItemsControl>("Features").Items.Cast<SetupWindow.Row>().All(x=>!System.Text.RegularExpressions.Regex.IsMatch(x.Work,"[\uAC00-\uD7A3]{2}")),"A line breaks inside a Korean word");
        Click("More");
        Require(Lines("Features").Any(x=>x.StartsWith("Photo Mode|") && x.EndsWith("|129회|문자 변환 936회")),"Text count: "+String.Join(" / ",Lines("Features")));
        Require(TextOf("RunNote").StartsWith("공통 3/3 · 모드 전용 1 · 추가 연동 0 · 문자 변환 1") && (string)Part<Button>("More").Content=="간단히","Totals: "+TextOf("RunNote"));
        Click("More");
        Require(!TextOf("RunNote").Contains("모드 전용") && (string)Part<Button>("More").Content=="자세히","Back to the short list");
        var idle=Lines("OtherFeatures");
        Require(idle.Any(x=>x.StartsWith("Compass Navigation|미적용") && x.Contains("재설치할 필요가 없습니다")),"Reason of a version skip: "+String.Join(" / ",idle));
        Require(idle.Any(x=>x.StartsWith("CRDW|대상 없음") && x.Contains("설정을 바꿀 필요가 없습니다")),"Reason of no work");
        Require(idle.Where(x=>x.Contains("미감지")).All(x=>!x.Contains("\n")) && TextOf("OthersNote").Contains("SKSE 로그") &&
            Part<TextBlock>("OthersNote").Visibility==Visibility.Visible,"One shared line for missing mods");
        string header=(string)Part<Expander>("Others").Header;
        Require(header.StartsWith("그 외 기능 "+idle.Length+"개") && header.Contains("미적용 1") && header.Contains("대상 없음 1") && !header.Contains("작동하지"),"Others: "+header);
        Require(Headline=="모드 기능 1개를 가속했습니다" && Go=="닫기","Skips are not problems");
        window.Preview.Report.CommonCount=0;window.Preview.Report.Common="미확인";Call("Paint");
        Require(Headline=="모드 기능 1개를 가속했습니다" && Hint.Contains("공통 가속은 이 기록으로 확인하지 못했습니다") && Go=="다시 확인","Common acceleration without proof");
        window.Preview.Report.CommonCount=2;window.Preview.Report.Common="2/3";window.Preview.Report.Reader="StreamCeilingFix.dll";Call("Paint");
        Require(Lines("Features").Any(x=>x.StartsWith("공통 가속|") && x.Contains("StreamCeilingFix.dll에 맡겼습니다") && x.Contains("할 일은 없습니다")),"File reads of another plugin: "+String.Join(" / ",Lines("Features")));
        Require(Headline=="모드 기능 1개를 가속했습니다" && !Hint.Contains("확인하지 못했습니다") && Go=="닫기","File reads of another plugin are not a problem");
        var report=window.Preview.Report;
        report.CommonCount=0;report.Common="원본 모드에 맡김";report.Reader=null;report.Original=true;Call("Paint");
        string row=Lines("Features").Single(x=>x.StartsWith("공통 가속|"));
        Require(row.StartsWith("공통 가속|파일 읽기, 문자열, 형 변환은 FasterSaveAndStartupLoading 같은 원본 모드에 맡겼습니다.") && row.Contains("StreamCeilingFix도 켰다면 원본 모드를 끄세요"),"The original mod: "+row);
        Require(Headline=="모드 기능 1개를 가속했습니다" && Hint.Contains("공통 가속 줄을 확인") && !Hint.Contains("한 번 더") && !Hint.Contains("할 일은 없습니다") && Go=="닫기","The original mod is not a problem, but one step may be left: "+Hint);
        const string beside="SUITE_MODULE1 module=DataLoader skipped_legacy=1\n"+
            "SUITE_COMPAT feature=MissingFiles route=GetFileAttributesExA state=active reason=applied checked=3 used=9 different=0\n"+
            "SUITE_COMPAT feature=SteamInput route=SteamInput006 state=active reason=applied checked=0 used=3 different=0";
        Launch(beside,false,false);
        row=Lines("Features").Single(x=>x.StartsWith("공통 가속|"));
        Require(row.StartsWith("공통 가속|없는 파일 확인 등 2가지. 파일 읽기, 문자열, 형 변환은 FasterSaveAndStartupLoading 같은 원본 모드에 맡겼습니다."),"The core's own common features beside the original mod: "+row);
        Require(Headline=="공통 가속이 작동했습니다" && Go=="닫기","Common features beside the original mod");
        SetupIO.Korean=false;Launch(beside,false,false);row=Lines("Features").Single(x=>x.StartsWith("Common|")); // The language button reads the log again too.
        SetupIO.Korean=true;Launch(beside,false,false);
        Require(row.StartsWith("Common|Missing file checks and 1 more. File reads, strings and casts are left to the original mod,"),"The same row in English: "+row);
    }
    static IEnumerable<TextBlock> Texts(DependencyObject root) {
        for(int i=0;i<VisualTreeHelper.GetChildrenCount(root);i++) {
            var child=VisualTreeHelper.GetChild(root,i);
            var text=child as TextBlock;
            if(text!=null)yield return text;
            foreach(var x in Texts(child))yield return x;
        }
    }
    // Small windows and high scaling: nothing cut off, and what Install will do stays in sight.
    static void SmallWindow() {
        double w=window.View.Width,h=window.View.Height;
        var scene=Part<Border>("SceneHost");
        var frame=(FrameworkElement)window.View.Content;
        window.View.Width=1000;
        for(int height=600;height<=720;height+=10) {
            window.View.Height=height;window.View.UpdateLayout();
            Require(LayoutInformation.GetLayoutClip(scene)==null && Math.Abs(scene.ActualWidth-frame.ActualWidth)<1,"Picture cut at "+height);
        }
        window.View.Width=780;window.View.Height=540;window.View.UpdateLayout();
        foreach(var name in new[]{"Shared","Organizer"}) {
            var box=Part<CheckBox>(name);
            Require(box.IsVisible,"Not offered: "+name);
            for(DependencyObject x=box;x!=null;x=VisualTreeHelper.GetParent(x))Require(!(x is ScrollViewer),name+" can scroll away");
            double bottom=box.TransformToAncestor(frame).Transform(new Point(0,box.ActualHeight)).Y;
            Require(bottom<=Part<Button>("Go").TransformToAncestor(frame).Transform(new Point(0,0)).Y,name+" is covered");
        }
        foreach(var language in new[]{"ko","en"}) {
            Part<TextBlock>("Runtime").Text="Skyrim SE 1.6.1170";window.View.UpdateLayout(); // The longest version.
            foreach(var text in Texts(frame).Where(x=>x.IsVisible && x.TextTrimming==TextTrimming.None))
                Require(LayoutInformation.GetLayoutClip(text)==null,"Cut text ("+language+"): "+Plain(text.Text));
            Click("Language");window.View.UpdateLayout();
        }
        var order=new List<string>();
        Part<Button>("Language").Focus();
        for(int i=0;i<20;i++) {
            var f=FocusManager.GetFocusedElement(window.View) as FrameworkElement;
            if(f==null || f.Name!="" && order.Contains(f.Name))break;
            order.Add(f.Name);
            f.MoveFocus(new TraversalRequest(FocusNavigationDirection.Next));
        }
        Require(order.IndexOf("Shared")>order.IndexOf("Profiles") && order.IndexOf("Organizer")>order.IndexOf("Shared") && order.Last()=="Go","Tab order: "+String.Join(" > ",order));
        window.View.Width=w;window.View.Height=h;window.View.UpdateLayout();
    }
    static void Copies() {
        Launch("");
        copied=null;
        Click("Details");
        var record=Part<TextBox>("Record");
        record.SelectAll();record.Copy();
        Require(copied!=null && copied==window.Shareable(),"Keyboard copy must use the version without paths");
        copied=null;
        Click("Go");
        Require(copied==window.Shareable() && copied.Contains("usvfs_x64.dll    ") && !copied.Contains(":\\"),"Copy button");
        Require(copied.Contains("\r\n게임 가속: 설치됨\r\n"),"The copied record hides that the game boost is installed");
        Click("Cancel");
    }
    static void CopiedProfile() {
        string clone=Path.Combine(home,"profiles","복제");
        Directory.CreateDirectory(clone);
        foreach(var file in new[]{"modlist.txt",Path.GetFileName(window.Preview.Core.Journal)})
            File.Copy(Path.Combine(home,"profiles","시험 01",file),Path.Combine(clone,file));
        Recheck();
        Profile("복제");
        Require(window.Preview.Core.Relocated,"Copied record");
        Launch("");
        Require(Headline=="복제하거나 옮긴 프로필입니다" && Go=="다시 확인","Another profile's launch shown as this one");
        Require(Review("UndoCore").Contains("그대로 둡니다"),"Copied record owns the folder");
        Click("Go");
        Require(Directory.Exists(window.Preview.Core.Destination),"Shared folder moved");
        Directory.Delete(clone,true);
        Recheck();
    }
    // The preview of an undo against what the undo then does.
    static void Previews() {
        string folder=window.Preview.Core.Destination;
        Review("UndoShared");Click("Go");
        Require(window.Preview.OfferOptions,"Undo recommended install");
        Profile("second");
        Shared.IsChecked=false;
        Require(Review("Go").Contains("이미 있는 폴더"),"Reused folder");
        Click("Go");
        Profile("시험 01");
        Require(Review("UndoCore").Contains("그대로 둡니다"),"Folder used by another profile");
        Click("Go");
        Require(Directory.Exists(folder) && !window.Preview.Core.Enabled,"Folder kept");
        Profile("second");
        Require(Review("UndoCore").Contains("그대로 둡니다"),"Folder from before this install");
        Click("Go");
        Require(Directory.Exists(folder),"Folder from before this install kept");
        Directory.Delete(folder,true);
        Profile("시험 01");
        Click("Go");Click("Go");
        Require(window.Preview.Core.Active && window.Preview.Core.Previous=="Old","Install over the previous version");
        string active=File.ReadAllText(List("시험 01"));
        File.WriteAllText(List("시험 01"),active.Replace("-Old","+Old"));
        Recheck();
        Require(Review("UndoCore").Contains("지금 상태로 둡니다: Old"),"Previous version turned on by hand");
        Click("Cancel");
        File.WriteAllText(List("시험 01"),active);
        Recheck();
        string plan=Review("UndoCore");
        const string clash="FasterSaveAndStartupLoading을 끄세요";
        Require(plan.Contains("백업 폴더로 옮깁니다") && plan.Contains("이전판을 다시 켭니다: Old"),"Own folder");
        Require(plan.Contains(clash)==!sound,"The plan warns about the wrong previous version: "+plan);
        Click("Go");
        Require(Headline=="게임 가속을 되돌렸습니다" && Hint.Contains(clash)==!sound,"Undo warns about the wrong previous version: "+Hint);
        Require(!Directory.Exists(folder) && File.ReadAllText(List("시험 01")).Contains("+Old"),"Own folder moved");
    }
    static void Failures() {
        Shared.IsChecked=false;
        Review("Go");
        string before=File.ReadAllText(List("시험 01"));
        File.WriteAllText(List("시험 01"),before+"\r\n");
        Click("Go");
        Require(Headline=="작업을 끝내지 못했습니다" && !window.Preview.Core.Active,"Changed list accepted");
        // The failure belongs to that step. A new check and a new target start clean.
        Recheck();
        Require(Headline=="설치할 수 있습니다","Failure outlived a check");
        Review("Go");
        File.WriteAllText(List("시험 01"),before);
        Click("Go");
        Require(Headline=="작업을 끝내지 못했습니다","Second failure");
        Set(window.Preview,"BackupProblem",true);Set(window.Preview,"OptionError","x");Call("Paint");
        Require(Headline.Contains("원본 백업") && Hint.Contains("게임을 실행하지 말고"),"Failure hides the damaged backup");
        Set(window.Preview,"BackupProblem",false);Set(window.Preview,"OptionError",null);Set(window.Preview,"LogWarning",true);Call("Paint");
        Require(Headline=="작업을 끝내지 못했습니다" && Hint.Contains("저장하지 마세요"),"Failure hides the launch error");
        window.SelectPath(Path.Combine(home,"ModOrganizer.exe"));Wait();
        Require(Headline=="설치할 수 있습니다" && Shared.IsChecked==true,"New target");
        Require(window.Shareable().Contains("\r\n게임 가속: 설치 전\r\n"),"The copied record hides that the game boost is missing");
        Set(window.Preview,"CoreError","G:\\Secret");
        Require(window.Shareable().Contains("\r\n게임 가속: 확인 필요\r\n") && !window.Shareable().Contains("Secret"),"The copied record hides a problem or names a path");
        Set(window.Preview,"CoreError",null);
        // An unknown MO2 leaves the game boost usable, but only where the window does not ask for something else first.
        const string usable="게임 가속은 그대로 쓸 수 있습니다";
        Func<string> note=()=>AutomationProperties.GetName(Part<TextBlock>("SharedState"));
        var core=window.Preview.Core;
        Set(window.Preview,"OptionError","x");Call("Paint");
        Require(note().Contains(usable),"An unknown MO2 hides that the game boost works: "+note());
        // A profile that cannot be used gets the reason, not a promise about results or supported mods.
        core.Problem="x";Set(window.Preview,"CoreError","x");Call("Paint");
        Action refused=()=>Require(TextOf("RunNote").Contains("이유는 왼쪽") && Part<FrameworkElement>("Found").Visibility!=Visibility.Visible && Lines("Features").Length==0,
            "A refused profile looks usable: "+TextOf("RunTitle")+" / "+TextOf("RunNote"));
        refused();
        core.Problem=null;Set(window.Preview,"CoreError",null);Call("Paint");
        Require(Part<FrameworkElement>("Found").Visibility==Visibility.Visible,"The supported mods stay hidden");
        core.Undo=core.Interrupted=true;Call("Paint");
        Require(Headline.Contains("멈춘 기록") && !note().Contains(usable),"A halted setup is called usable");
        core.Interrupted=false;core.Disabled=true;Call("Paint");
        Require(Headline.Contains("꺼져 있습니다") && !note().Contains(usable),"A game boost that is off is called usable");
        window.SelectPath(Path.Combine(home,"ModOrganizer.exe"));Wait();
        // The same for a profile that cannot even be read.
        string good=File.ReadAllText(List("시험 01"));
        File.WriteAllText(List("시험 01"),good+"\r\n?x");
        Recheck();
        Require(window.Preview.Core==null && Headline=="이 프로필에는 설치할 수 없습니다","An unreadable profile: "+Headline);
        refused();
        File.WriteAllText(List("시험 01"),good);
        Recheck();
        Require(Headline=="설치할 수 있습니다" && Part<FrameworkElement>("Found").Visibility==Visibility.Visible,"A repaired profile stays refused: "+Headline);
    }
    static void Names() {
        // A mod name can look like a record. It must stay out of the shared text.
        string trap="Secret    used=1 different=0 checks=1",mod=Path.Combine(home,"mods",trap,@"SKSE\Plugins");
        Directory.CreateDirectory(mod);
        foreach(var file in new[]{"ActiveStartupSuite.dll","ActiveStartupSuite.ini"})File.WriteAllText(Path.Combine(mod,file),"x");
        string before=File.ReadAllText(List("시험 01"));
        File.WriteAllText(List("시험 01"),before+"\r\n+"+trap);
        Recheck();
        Require(window.Preview.Details.Contains("Secret") && !window.Shareable().Contains("Secret"),"A mod name was shared");
        File.WriteAllText(List("시험 01"),before);
        Recheck();
    }
    static void DoubleClick() {
        foreach(int count in new[]{1,2}) {
            var press=new MouseButtonEventArgs(Mouse.PrimaryDevice,0,MouseButton.Left){RoutedEvent=UIElement.PreviewMouseLeftButtonDownEvent};
            typeof(MouseButtonEventArgs).GetProperty("ClickCount").GetSetMethod(true).Invoke(press,new object[]{count});
            Part<Button>("Go").RaiseEvent(press);
            Require(press.Handled==(count==2),"Press "+count);
        }
    }
    [STAThread] public static int Main(string[] args) {
        Console.OutputEncoding=Encoding.UTF8;
        home=Path.GetFullPath(args[0]);
        earlier=Path.GetFullPath(args[1]);
        sound=args.Length>2;  // The previous version in the fixture is one that undo does not warn about.
        SetupIO.Korean=true;
        typeof(SetupWindow).GetField("prefs",Any).SetValue(null,Path.Combine(home,"prefs.txt"));
        // Clicks come from this method, not from a running dispatcher.
        SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext());
        window=new SetupWindow();
        Set(window,"clipboard",new Action<string>(x=>copied=x));
        window.View.Left=-30000;window.View.ShowInTaskbar=window.View.ShowActivated=false;
        window.View.WindowStartupLocation=WindowStartupLocation.Manual;
        window.View.Show();
        try {
            foreach(var test in new Action[]{Choices,Checklist,SmallWindow,SwitchToRecommended,Update,Results,Reasons,Copies,CopiedProfile,Previews,Failures,Names,DoubleClick}) {
                try {test();}catch(Exception e){throw new Exception(test.Method.Name+": "+e.Message,e);}
                Console.WriteLine("PASS "+test.Method.Name);
            }
        } catch(Exception e) {
            Console.WriteLine("FAIL "+e.Message+"\n"+(e.InnerException??e).StackTrace);
            return 1;
        } finally {window.View.Close();}
        Console.WriteLine("PASS "+checks+" window checks");
        return 0;
    }
}
