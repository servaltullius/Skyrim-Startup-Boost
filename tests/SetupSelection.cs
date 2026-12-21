using System;
using System.IO;
using System.Windows.Forms;

// Compile alongside the setup sources, with /main:SetupSelection.
// Input: an inactive portable QA fixture with a manual RC 4 core and unsupported shared files.
public static class SetupSelection {
    [STAThread] public static void Main(string[] args) {
        if(args.Length!=1)throw new ArgumentException("Expected a portable QA fixture");
        SetupIO.Korean=true;
        var home=Path.GetFullPath(args[0]);
        var fixture=new SetupPlan(Path.Combine(home,"ModOrganizer.exe"),Path.Combine(home,"ModOrganizer.ini"),"second");
        if(fixture.Busy!=null || fixture.OptionError==null || fixture.Mo+fixture.Us!=0 ||
           fixture.Core==null || !fixture.Core.Active || fixture.Core.Manual==null)
            throw new Exception("Wrong fixture: "+fixture.CoreError+" / "+fixture.Busy+" / "+fixture.OptionError);
        using(var window=new Manager(680))window.TestSelection(fixture);
        Console.WriteLine("PASS compact setup, multiple instances, profile choice, unsupported shared files, core-only results");
    }
}

public sealed partial class Manager {
    internal void TestSelection(SetupPlan fixture) {
        if(HeightForPage!=638 || AcceptButton!=start)throw new Exception("Compact welcome");
        LeaveWelcome();
        changing=true;
        exe=fixture.Exe;
        plan=new SetupPlan(exe,null,null);
        instances.Items.AddRange(new[]{"QA A","QA B"});
        SetBusy(false);
        PaintPlan(null,null);
        if(primary!=Command.Choose || !summary.Text.Contains("인스턴스") || !go.Text.Contains("인스턴스"))
            throw new Exception("Instance action");
        instances.SelectedIndex=0;
        profiles.Items.AddRange(new[]{"first","second"});
        PaintPlan(null,null);
        SetBusy(false);
        if(primary!=Command.Choose || !summary.Text.Contains("프로필") || !go.Text.Contains("프로필"))
            throw new Exception("Profile action");
        profiles.SelectedIndex=1;
        changing=false;
        plan=fixture;
        plan.Report.Reset();
        if(CanOpenReport)throw new Exception("Missing report");
        plan.Report.Menu=true;
        plan.Report.Stamp="12-22 01:00";
        plan.Report.Common="3/3";
        PaintPlan(null,null);
        SetBusy(false);
        if(!CanOpenReport || primary!=Command.Results || shared.Enabled)
            throw new Exception("Core-only report blocked");
    }
}
