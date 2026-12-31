using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

// Generated Pins identifies the supported originals and the embedded replacements.
public sealed class Boost {
    const string BackupFolder = "SkyrimStartupBoost.backup-v1";
    readonly string root, backup;
    static readonly string[] names = Pins.Trial.Keys.ToArray();
    public static string Hash(string path) {
        Check(path);
        using (var stream = File.OpenRead(path))
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
    }
    static void Check(string path) {
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("연결된 경로는 지원하지 않습니다. / Select a non-linked path. " + Path.GetFileName(path));
    }
    static void Expect(string path, string sha) {
        if (Hash(path) != sha) throw new IOException("파일 불일치 / File mismatch: " + Path.GetFileName(path));
    }
    public Boost(string exe) {
        var path = Path.GetFullPath(exe);
        if (!String.Equals(Path.GetFileName(path),"ModOrganizer.exe",StringComparison.OrdinalIgnoreCase)
            || path.StartsWith(@"\\") || new DriveInfo(Path.GetPathRoot(path)).DriveType != DriveType.Fixed)
            throw new IOException("로컬 디스크의 ModOrganizer.exe를 선택하세요. / Select ModOrganizer.exe on a local drive.");
        root = Path.GetDirectoryName(path);
        for (var d = new DirectoryInfo(root); d != null; d = d.Parent) Check(d.FullName);
        backup = Path.Combine(root,BackupFolder);
    }
    string Target(string n) { return Path.Combine(root,n); }
    string Saved(string n) { return Path.Combine(backup,n); }
    static bool Selected(string n) { return Pins.Selected.Contains(n); }
    // Offset and length of the header fields of a 64-bit program that Windows needs to start it and that a new icon keeps.
    static readonly int[] Fields={
        16,4,   // Entry point
        24,16,  // Address in memory, alignments
        48,4,   // Version of the subsystem
        60,4,   // Size of the headers
        68,2,   // Subsystem
        72,32,  // Stack and heap
        108,20, // Number of data directories, exports and imports
        136,8,  // Exception table
        156,4,  // Size of the relocations
        168,72, // The directories behind the debug information
    };
    // Modpacks put their own icon on ModOrganizer.exe. Such an edit changes the resources and moves what lies behind them, so
    // compare the program itself: the fields above and every other section. Fields that a tool may write anew, such as
    // the checksum, the signature and the protections, and appended data do not count. Returns null for a file that is not a complete program.
    static string ProgramHash(string path) {
        var image=File.ReadAllBytes(path);
        try {
            int header=BitConverter.ToInt32(image,60), optional=header+24;
            int sections=optional+BitConverter.ToUInt16(image,header+20);
            uint resources=BitConverter.ToUInt32(image,optional+128), relocations=BitConverter.ToUInt32(image,optional+152);
            long unit=BitConverter.ToUInt32(image,optional+32), next=0;
            if (image[0]!='M' || image[1]!='Z' || unit==0) return null;
            using (var sha=SHA256.Create()) {
                sha.TransformBlock(image,header,12,null,0);   // Signature, machine, number of sections and build time
                sha.TransformBlock(image,header+22,4,null,0); // Kind of program
                for (int i=0; i<Fields.Length; i+=2) sha.TransformBlock(image,optional+Fields[i],Fields[i+1],null,0);
                for (int i=0, count=BitConverter.ToUInt16(image,header+6); i<count; i++) {
                    int section=sections+40*i, length=BitConverter.ToInt32(image,section+16), start=BitConverter.ToInt32(image,section+20);
                    uint address=BitConverter.ToUInt32(image,section+12);
                    if (i>0 && address!=next) return null; // Windows allows no gap between sections.
                    next=(address+BitConverter.ToUInt32(image,section+8)+unit-1)/unit*unit;
                    if (address==resources) {
                        if (start<0 || length<0 || (long)start+length>image.Length) return null;
                        continue;
                    }
                    sha.TransformBlock(image,section,12,null,0);   // Name and size in memory
                    sha.TransformBlock(image,section+36,4,null,0); // Access rights
                    sha.TransformBlock(new[]{(byte)(address==relocations?1:0)},0,1,null,0); // A larger icon moves them.
                    sha.TransformBlock(image,start,length,null,0);
                }
                if (BitConverter.ToUInt32(image,optional+56)<next) return null; // Size in memory
                sha.TransformFinalBlock(image,0,0);
                return BitConverter.ToString(sha.Hash).Replace("-","");
            }
        } catch (ArgumentException) { return null; }
    }
    // Which of the known files this one is, or null. It has another hash when only its icon was changed.
    static string Known(string[] known, string path, string hash) {
        if (known.Contains(hash)) return hash;
        string program=null;
        return known.FirstOrDefault(h => Pins.Programs.ContainsKey(h) && Pins.Programs[h]==(program=program??ProgramHash(path)));
    }
    // The supported original that this file is, or null.
    internal static string Original(string n, string path, string hash) { return Known(Pins.Originals[n],path,hash); }
    // The boosted file that this one is, or null. It may come from an earlier release, and Pins.Trial holds the one of this release.
    internal static string Boosted(string n, string path, string hash) {
        return Known(new[]{Pins.Trial[n]}.Concat(Pins.Earlier[n]).ToArray(),path,hash);
    }
    static bool IsOriginal(string n, string path, string hash) { return Original(n,path,hash)!=null; }
    IOException Unsupported(string n, string file, string hash) {
        var version = FileVersionInfo.GetVersionInfo(file).FileVersion;
        var labels = Pins.Originals[n].Select(h => Pins.OriginalNames[h]).Distinct();
        return new IOException("지원하지 않는 파일입니다. 기본판만 사용하세요. / Unsupported: " + n +
            "\nSHA-256: " + hash +
            "\n버전 / Version: " + (String.IsNullOrWhiteSpace(version) ? "없음 / None" : version) +
            "\n지원 원본 / Supported originals: " + String.Join(", ", labels) +
            (file == Saved(n) ? "\n원본 백업 / Original backup: " + BackupFolder + "\\" + n : ""));
    }
    string OriginalBackup(string n) {
        if (!File.Exists(Saved(n))) throw new IOException("원본 백업이 없습니다. / Missing backup: " + n);
        Check(backup);
        var hash = Hash(Saved(n));
        if (!IsOriginal(n,Saved(n),hash)) throw Unsupported(n,Saved(n),hash);
        return hash;
    }
    public int Inspect() {
        bool olderBackups;
        return Inspect(out olderBackups);
    }
    internal int Inspect(out bool olderBackups) {
        if (Directory.Exists(backup)) Check(backup);
        olderBackups=false;
        int count=0;
        foreach(var n in Pins.Selected) {
            var hash=Hash(Target(n));
            if (Boosted(n,Target(n),hash)!=null) {
                OriginalBackup(n);
                count++;
            } else if (!IsOriginal(n,Target(n),hash)) {
                throw Unsupported(n,Target(n),hash);
            } else if (File.Exists(Saved(n))) {
                olderBackups |= Hash(Saved(n)) != hash;
            }
        }
        return count;
    }
    public void CheckOther() {
        var others = names.Where(n=>!Selected(n)).ToArray();
        var optimized = new List<string>();
        foreach (var n in others) {
            var hash = Hash(Target(n));
            if (Boosted(n,Target(n),hash)!=null) optimized.Add(n);
            else if (!IsOriginal(n,Target(n),hash)) throw Unsupported(n,Target(n),hash);
        }
        if (optimized.Count > 0 && optimized.Count != others.Length)
            throw new IOException("다른 옵션을 먼저 복구하세요. / Restore the other option first.");
        foreach (var n in optimized) OriginalBackup(n);
    }
    public void CanInstall() {
        CheckOther();
        if (Pins.Selected.Contains("ModOrganizer.exe")) {
            Check(Target("dlls"));
            if(File.Exists(Target("Qt6Core.dll"))) throw new IOException("별도 Qt6Core.dll 감지 · 본체만 사용하세요. / Extra Qt6Core.dll · use core only.");
            Expect(Target(@"dlls\Qt6Core.dll"),"009C9EC26DCF18236A9213E76C7EA51C51197B943B061387E415D8651EF2EC8A");
        }
        foreach(var arch in (Pins.Selected.Length==1 ? new[]{Environment.SystemDirectory} : new[]{Environment.SystemDirectory,Environment.GetFolderPath(Environment.SpecialFolder.SystemX86)})) {
            var version=FileVersionInfo.GetVersionInfo(Path.Combine(arch,"msvcp140.dll"));
            if (version.FileMajorPart!=14 || version.FileMinorPart<(arch==Environment.SystemDirectory?50:44)
                || !File.Exists(Path.Combine(arch,"msvcp140_atomic_wait.dll")))
                throw new IOException("Microsoft Visual C++ x64 14.50 / x86 14.44 이상 필요 / or newer required.");
        }
    }
    internal static void Idle() {
        int me=Process.GetCurrentProcess().Id;
        foreach(var p in Process.GetProcesses()) using(p) {
            if(p.Id==me) continue;
            var n=p.ProcessName.ToLowerInvariant();
            if (n=="modorganizer" || n.StartsWith("usvfs_") || n.StartsWith("skyrim") || n.StartsWith("skse")
                || n.Contains("sseedit") || n.Contains("xedit") || n.StartsWith("loot") || n.StartsWith("creationkit")
                || n.StartsWith("bodyslide") || n.StartsWith("pgpatcher") || n.StartsWith("pandora behaviour"))
                throw new IOException("실행 중인 프로그램을 먼저 종료하세요. / Close " + p.ProcessName);
        }
    }
    string Temp() { Check(backup); return Saved(Guid.NewGuid().ToString("N")+".tmp"); }
    static void DeleteTemp(string path) {
        if (!File.Exists(path)) return;
        Check(path);
        var attributes=File.GetAttributes(path);
        if ((attributes & FileAttributes.ReadOnly)!=0)
            File.SetAttributes(path,attributes & ~FileAttributes.ReadOnly);
        File.Delete(path);
    }
    void Prepare(string n) {
        string real=Target(n), save=Saved(n), stock=Hash(real);
        if (!IsOriginal(n,real,stock)) throw Unsupported(n,real,stock);
        if (File.Exists(save)) {
            string savedHash=Hash(save);
            if (savedHash==stock) return;
            string prefix=save+"."+savedHash.Substring(0,12)+".previous";
            string archive=prefix;
            for (int suffix=2; File.Exists(archive) || Directory.Exists(archive); suffix++)
                archive=prefix+suffix;
            File.Move(save,archive);
        }
        string temp=Temp();
        try {
            File.Copy(real,temp);
            File.SetAttributes(temp,FileAttributes.Normal);
            Expect(temp,stock);
            File.Move(temp,save);
        } finally { DeleteTemp(temp); }
    }
    void Switch(string n, bool install) {
        string dest=Target(n), before=Hash(dest), after;
        if (install) {
            if (!IsOriginal(n,dest,before)) throw Unsupported(n,dest,before);
            if (OriginalBackup(n)!=before)
                throw new IOException("원본 백업이 현재 파일과 일치하지 않습니다. / Backup does not match current file: " + n);
            after=Pins.Trial[n];
        } else {
            if (IsOriginal(n,dest,before)) return;
            if (Boosted(n,dest,before)==null) throw Unsupported(n,dest,before);
            after=OriginalBackup(n);
        }
        Replace(n,install,before,after,false);
    }
    bool Outdated(string n) {
        string known=Boosted(n,Target(n),Hash(Target(n)));
        return known!=null && known!=Pins.Trial[n];
    }
    // Puts the file of this release in the place of the one from an earlier release. The backup holds the original, so it stays.
    // It may have changed since Outdated saw it, so only the file that is checked here may be replaced.
    void Update(string n) {
        string dest=Target(n), before=Hash(dest);
        if (Boosted(n,dest,before)==null) throw Unsupported(n,dest,before);
        OriginalBackup(n);
        Replace(n,true,before,Pins.Trial[n],true);
    }
    // embedded: the new file comes from this program, else from the backup.
    // putBack: a new file that turns out wrong makes room for the old one again. An install undoes all files instead.
    void Replace(string n, bool embedded, string before, string after, bool putBack) {
        var dest=Target(n);
        var stage=Temp();
        var previous=Temp();
        bool replacedAndVerified=false;
        try {
            if (embedded) {
                using (var input=typeof(Boost).Assembly.GetManifestResourceStream(n))
                using (var output=new FileStream(stage,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                    input.CopyTo(output); output.Flush(true);
                }
            } else File.Copy(Saved(n),stage);
            File.SetAttributes(stage,FileAttributes.Normal);
            Expect(stage,after);
            Idle();
            Expect(dest,before);
            File.Replace(stage,dest,previous);
            Expect(previous,before);
            Expect(dest,after);
            replacedAndVerified=true;
        } finally {
            if (putBack && !replacedAndVerified) PutBack(n,previous,after);
            Discard(stage);
            if (replacedAndVerified) Discard(previous);
        }
    }
    // The files are in place by now. A program that still reads the old one, such as a virus scanner, can keep Windows from
    // deleting it. That is no reason to report a failure, so the old file then stays in the backup folder.
    static void Discard(string path) {
        try { DeleteTemp(path); }
        catch (IOException) {}
        catch (UnauthorizedAccessException) {}
    }
    // Puts the old file back. Only our own new file may be deleted, and any other one stays in the backup folder.
    void PutBack(string n, string previous, string after) {
        if (!File.Exists(previous)) return; // Windows had not moved the old file yet.
        if (!File.Exists(Target(n))) { File.Move(previous,Target(n)); return; }
        var aside=Saved(n)+"."+Guid.NewGuid().ToString("N")+".previous";
        File.Replace(previous,Target(n),aside);
        if (Hash(aside)==after) Discard(aside);
    }
    public void Apply(bool install) {
        Apply(install,false);
    }
    internal void Apply(bool install,bool keepOrganizer) {
        var files=keepOrganizer?Pins.Selected.Where(n=>n!="ModOrganizer.exe").ToArray():Pins.Selected;
        if(keepOrganizer && (!install || files.Length!=4 || Pins.Selected.Length!=5))
            throw new InvalidOperationException("Invalid shared file selection.");
        using(var mutex=new Mutex(false,@"Local\ActiveStartupSuite-USVFS-2P1")) {
            try { if(!mutex.WaitOne(0)) throw new IOException("다른 작업이 진행 중입니다. / Another operation is in progress."); }
            catch(AbandonedMutexException) { /* ownership recovered, revalidate below */ }
            try {
                Idle();
                int old=Inspect();
                int expected=install ? files.Length : 0;
                if(old==expected) {
                    // Every file changes at once or not at all, and a boosted file of either release works with the others.
                    var outdated=install ? files.Where(Outdated).ToArray() : new string[0];
                    if(outdated.Length>0) CanInstall();
                    foreach(var n in outdated) Update(n);
                    return;
                }
                if (install) {
                    if(old!=0) throw new IOException("일부만 적용됨. 원본 복구를 먼저 실행하세요. / Partial installation. Restore originals first.");
                    CanInstall();
                    Directory.CreateDirectory(backup);
                    Check(backup);
                    foreach(var n in files) Prepare(n);
                }
                try {
                    foreach(var n in files) Switch(n,install);
                    if(keepOrganizer && !IsOriginal("ModOrganizer.exe",Target("ModOrganizer.exe"),Hash(Target("ModOrganizer.exe"))))
                        throw new IOException("ModOrganizer.exe changed during installation.");
                    if(Inspect()!=expected) throw new IOException("상태 재확인 필요 / Check the installation again.");
                } catch(Exception fault) {
                    if(install) {
                        try { foreach(var n in files.Reverse()) Switch(n,false); }
                        catch(Exception rollback) { throw new AggregateException("게임을 실행하지 말고 원본 복구를 다시 시도하세요. / Retry restore before launching the game. " + rollback.Message,fault,rollback); }
                    }
                    throw;
                }
            } finally { mutex.ReleaseMutex(); }
        }
    }
}
#if !FULL_SETUP
public sealed class Manager : Form {
    TextBox path = new TextBox();
    Label message=new Label();
    LinkLabel copyDetails=new LinkLabel();
    Button install=new Button(), restore=new Button(), browse=new Button(), inspect=new Button();
    static readonly bool ko=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName=="ko" || System.Globalization.CultureInfo.CurrentCulture.TwoLetterISOLanguageName=="ko";
    static string T(string kr,string en) { return ko?kr:en; }
    void Add(Control c, string text,int x,int y,int width,int height) {
        c.Text=text; c.SetBounds(x,y,width,height);
        Controls.Add(c);
    }
    static Color Ink=Color.FromArgb(28,30,34), Paper=Color.FromArgb(245,244,240), Gold=Color.FromArgb(243,191,106);
    static Font Face(float size,bool bold=false) {return new Font(ko?"Malgun Gothic":"Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);}
    ToolTip tips=new ToolTip();
    Label heading=new Label(), counter=new Label();
    void Style(Button b, bool main) {
        b.FlatStyle=FlatStyle.Flat; b.FlatAppearance.BorderSize=1;
        b.Font=Face(15,true); b.Cursor=Cursors.Hand;
        b.FlatAppearance.BorderColor=main?Gold:Color.FromArgb(90,94,102);
        b.BackColor=!b.Enabled?Color.FromArgb(146,150,157):main?Gold:Color.FromArgb(43,46,52); b.ForeColor=main?Ink:Paper;
    }
    void Highlight(Button target) {
        foreach(Button b in new[]{install,restore,browse,inspect})Style(b,b==target);
    }
    protected override void OnPaint(PaintEventArgs e) {
        base.OnPaint(e);
        var g=e.Graphics;
        g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        g.ScaleTransform(ClientSize.Width/714f,ClientSize.Height/490f);
        using(var field=new SolidBrush(Color.FromArgb(42,45,50))) g.FillRectangle(field,32,158,482,43);
        using(var line=new Pen(Color.FromArgb(70,74,80))) {
            g.DrawLine(line,0,103,714,103);g.DrawLine(line,32,397,682,397);
        }
        using(var peak=new Pen(Color.FromArgb(152,133,101),1.4f))
        using(var glow=new Pen(Gold,1.6f)) {
            g.DrawArc(glow,580,23,54,54,186,175);
            g.DrawLines(peak,new[]{new Point(426,94),new Point(474,70),new Point(491,74),new Point(545,33),new Point(594,75),new Point(613,59),new Point(679,95)});
            g.DrawLines(glow,new[]{new Point(498,94),new Point(545,33),new Point(559,65),new Point(571,70),new Point(579,89)});
            g.DrawLines(peak,new[]{new Point(590,94),new Point(646,45),new Point(714,97)});
        }
    }
    public Manager() {
        Text="Skyrim Startup Boost   |   "+Pins.Title;
        AutoScaleMode=AutoScaleMode.None;
        ClientSize=new Size(714,490); Font=Face(15);DoubleBuffered=true;
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false;
        BackColor=Ink;ForeColor=Paper;
        Add(new Label{Font=Face(13,true),ForeColor=Gold},"SKYRIM STARTUP BOOST     /     "+Pins.Release,30,20,379,23);
        Add(new Label{Font=Face(26,true)},Pins.Title,28,45,396,48);
        Add(new Label{Font=Face(15,true)},T("설치할 MO2","MO2 installation"),30,124,298,26);
        Add(new Label{ForeColor=Color.LightGray,TextAlign=ContentAlignment.MiddleRight},T("모든 프로필에 적용됩니다","Affects all profiles"),347,121,334,27);
        path.ReadOnly=true;path.Font=Face(15);path.BackColor=Color.FromArgb(42,45,50);path.ForeColor=Paper;
        path.BorderStyle=BorderStyle.None;

        Add(path,T("ModOrganizer.exe를 끌어다 놓거나 선택하세요","Drop ModOrganizer.exe here or browse"),44,169,457,25);
        path.BringToFront();
        Add(browse,T("MO2 선택…","Choose MO2…"),524,158,158,43);
        heading.Font=Face(18,true);heading.ForeColor=Gold;
        Add(heading,T("실행 전 확인","Before you start"),30,229,460,32);
        counter.TextAlign=ContentAlignment.MiddleRight;counter.Font=Face(16,true);
        Add(counter,"",502,225,177,33);
        copyDetails.TextAlign=ContentAlignment.MiddleRight;
        copyDetails.LinkColor=Color.LightSalmon;copyDetails.ActiveLinkColor=Gold;
        copyDetails.Visible=false;
        Add(copyDetails,T("세부 정보 복사","Copy details"),502,225,177,33);
        copyDetails.LinkClicked+=delegate{
            try { Clipboard.SetDataObject(ErrorDetails(),true,10,100); }
            catch (System.Runtime.InteropServices.ExternalException) {
                MessageBox.Show(this,T("클립보드를 사용할 수 없습니다. 다시 시도하세요.","Clipboard unavailable. Try again."),Text);
            }
        };
        message.ForeColor=Color.FromArgb(211,214,220);message.AutoEllipsis=true;
        Add(message,T("MO2와 게임, 외부 도구를 모두 종료하세요.\n선택한 폴더에서 파일 호환성을 확인한 뒤 적용할 수 있습니다.","Close MO2, games and external tools.\nSelect ModOrganizer.exe to check compatibility before applying."),30,263,647,80);
        Add(install,T("옵션 적용","Apply options"),32,345,218,45);
        Add(restore,T("원본 복구","Restore originals"),262,345,215,45);
        Add(inspect,T("다시 확인","Check again"),489,345,193,45);
        Add(new Label{ForeColor=Color.FromArgb(198,202,211),Font=Face(14)},T("원본 백업    MO2 폴더 안의 SkyrimStartupBoost.backup-v1\n본체는 -MO2.zip만 MO2에서 설치·제거하세요. 모드 목록과 세이브는 변경하지 않습니다.","Backup folder    SkyrimStartupBoost.backup-v1 in MO2\nInstall the core -MO2.zip separately in MO2. Your mod list and saves stay unchanged."),30,414,658,62);
        install.Enabled=restore.Enabled=inspect.Enabled=false;
        Highlight(browse);
        browse.Click+=delegate{
            using(var pick=new OpenFileDialog{Filter="ModOrganizer.exe|ModOrganizer.exe",RestoreDirectory=true})
                if(pick.ShowDialog(this)==DialogResult.OK) SelectPath(pick.FileName);
        };
        AllowDrop=true;
        DragEnter+=(s,e)=>{if(e.Data.GetDataPresent(DataFormats.FileDrop))e.Effect=DragDropEffects.Copy;};
        DragDrop+=(s,e)=>{var files=e.Data.GetData(DataFormats.FileDrop) as string[]; if(files!=null && files.Length==1)SelectPath(files[0]);};
        inspect.Click+=delegate{CheckState();};
        install.Click+=delegate{Run(true);};
        restore.Click+=delegate{Run(false);};
    }
    void SelectPath(string file){path.Text=file;tips.SetToolTip(path,file); path.SelectionStart=path.Text.Length; path.ScrollToCaret(); CheckState();}
    string ErrorDetails() { return Text+"\n"+Pins.Release+"\n"+message.Text; }
    static string WithoutPaths(string details) {
        // .NET I/O errors may quote absolute paths. Retain the leaf and surrounding text.
        return Regex.Replace(details, @"(?:[A-Za-z]:[\\/]|\\\\)[^\r\n]+", match => {
            var value = match.Value;
            var quote = match.Index > 0 ? details[match.Index-1] : '\0';
            var end = quote == '\'' || quote == '"' ? value.LastIndexOf(quote) : -1;
            var file = end < 0 ? value : value.Substring(0,end);
            return file.Substring(file.LastIndexOfAny(new[]{'\\','/'})+1) +
                (end < 0 ? "" : value.Substring(end));
        });
    }
    void ShowError(string details) {
        Highlight(restore.Enabled?restore:browse);
        counter.Visible=false;
        heading.Text=restore.Enabled?T("다른 옵션 확인 필요","Check other option"):T("적용할 수 없습니다","Cannot apply");
        heading.ForeColor=Color.LightSalmon;
        message.Text=WithoutPaths(details);
        tips.SetToolTip(message,message.Text);
        copyDetails.Visible=true;
    }
    void CheckState() {
        install.Enabled=restore.Enabled=false;
        inspect.Enabled=true;
        try {
            var app=new Boost(path.Text);
            bool olderBackups;
            int n=app.Inspect(out olderBackups);
            restore.Enabled=n>0;
            if(n==0) app.CanInstall();
            else app.CheckOther();
            install.Enabled=n==0;
            Highlight(n==0?install:restore);
            copyDetails.Visible=false;counter.Visible=true;
            counter.Text=n+" / "+Pins.Selected.Length+T("  적용","  installed");
            heading.Text=n==0?T("설치 가능","Ready to apply"):n==Pins.Selected.Length?T("설치 완료","Installed"):T("복구 필요","Recovery required");
            heading.ForeColor=Gold;tips.SetToolTip(message,"");
            message.Text=
                (n==0?T("원본 확인 완료. 적용하면 원본을 자동 백업합니다.","Original files verified. Automatic backup on apply."):
                n==Pins.Selected.Length?T("옵션 적용 완료. 백업 확인 완료. 본체는 MO2에서 확인하세요.","Options installed. Backup verified. Check core in MO2."):
                T("일부만 적용되었습니다. 실행 전 원본 복구를 누르세요.","Mixed state. Restore before launching."));
            if (olderBackups)
                message.Text+="\n"+T("이전 백업은 적용할 때 보관용 이름으로 옮겨집니다.","Older backups are kept under a new name when applying.");
        } catch(Exception ex){ ShowError(ex.Message); }
    }
    void Run(bool apply) {
        if(MessageBox.Show(this,(apply?install.Text:restore.Text)+" — "+Pins.Title+"\n"+path.Text+"\n"+
          T("이 MO2의 모든 프로필에 영향을 줍니다. 계속할까요?","Affects all profiles in this MO2. Continue?"),Text,MessageBoxButtons.OKCancel,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return;
        try {
            new Boost(path.Text).Apply(apply);
            CheckState();
        } catch(Exception e) {
            MessageBox.Show(this,WithoutPaths(e.Message),Text,MessageBoxButtons.OK,MessageBoxIcon.Error);
            CheckState();
            ShowError(e.Message);
        }
    }
    [STAThread] public static void Main(){Application.EnableVisualStyles();Application.Run(new Manager());}
}
#endif
