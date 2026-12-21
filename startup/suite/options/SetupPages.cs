using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

public sealed partial class Manager {
    const int W=936;
    readonly Panel welcome=new Panel();
    readonly Button start=new Button();
    readonly Label foot=new Label();
    readonly Color Sky=Color.FromArgb(205,229,240),Sun=Color.FromArgb(255,215,149);
    readonly Color Primary=Color.FromArgb(13,87,92);
    readonly Color Paper=Color.FromArgb(244,247,249);
    readonly int cut;
    int HeightForPage {get{return 694-cut;}}
    Bitmap banner,panorama;
    static void PaintBox(Graphics g, Color color,int x,int y,int width,int height){
        using(var b=new SolidBrush(color))g.FillRectangle(b,x,y,width,height);
    }
    static void TextAt(Graphics g,string value,int x,int y,int width,int height,Font font,Color color){
        TextRenderer.DrawText(g,value,font,new Rectangle(x,y,width,height),color,
            TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding);
    }
    void Masthead(Graphics g,bool large){
        if(large && panorama==null)panorama=North.Vista(W,314,true);
        if(!large && banner==null)banner=North.Vista(W,145,false);
        g.DrawImageUnscaled(large?panorama:banner,0,0);
        North.Star(g,48,31,14,Sun);
        using(var brand=new Font("Georgia",18,FontStyle.Regular,GraphicsUnit.Pixel))
            TextAt(g,"SKYRIM STARTUP BOOST",75,13,263,36,brand,Color.White);
        using(var small=Face(13,true))
            TextAt(g,"FULL   /   "+Pins.Release+"    ·    "+T("도우미 3","SETUP 3"),337,14,249,34,small,Sun);
    }
    void Accent(Button button,bool warning){
        button.BackColor=warning?Warn:Primary;
        button.FlatAppearance.BorderSize=0;
        button.ForeColor=Color.White;
        button.FlatAppearance.MouseOverBackColor=warning?Color.Maroon:Color.FromArgb(20,111,114);
    }
    void SetupPainting(object sender,PaintEventArgs e){
        var g=e.Graphics;
        Masthead(g,false);
        PaintBox(g,Color.White,0,145,W,135);
        PaintBox(g,Color.White,32,291-cut/4,872,210);
        using(var pen=new Pen(Line)){
            for(int i=1;i<5;i++)g.DrawLine(pen,49,291-cut/4+42*i,887,291-cut/4+42*i);
            g.DrawLine(pen,32,569-cut/2,904,569-cut/2);
        }
    }
    void WelcomeControl(Control c,string name,int x,int y,int w,int h,int size,bool bold,Color color) {
        Add(c,name,x,y,w,h,size,bold);
        welcome.Controls.Add(c);
        c.ForeColor=color;
        if(c is Label)c.BackColor=Color.Transparent;
    }
    static void DrawStep(Graphics g,Pen pen,int i,int x,int y) {
        GraphicsState state=g.Save();
        g.TranslateTransform(x,y);
        g.SmoothingMode=SmoothingMode.AntiAlias;
        if(i==0){
            g.DrawLines(pen,new[]{new Point(0,24),new Point(0,2),new Point(12,2),new Point(16,7),new Point(31,7),new Point(31,12)});
            g.DrawPolygon(pen,new[]{new Point(0,25),new Point(5,12),new Point(35,12),new Point(30,25)});
        }else if(i==1){
            g.DrawPolygon(pen,new[]{new Point(16,0),new Point(32,8),new Point(16,16),new Point(0,8)});
            for(int j=0;j<2;j++)g.DrawLines(pen,new[]{new Point(0,15+j*7),new Point(16,23+j*7),new Point(32,15+j*7)});
        }else{
            g.DrawEllipse(pen,2,0,29,29);
            g.DrawLines(pen,new[]{new Point(9,15),new Point(14,20),new Point(24,9)});
        }
        g.Restore(state);
    }
    void BuildWelcome(){
        welcome.Size=page.Size;
        welcome.BackColor=Paper;
        page.Controls.Add(welcome);
        int y0=360-cut/3;
        welcome.Paint+=(s,e)=>{
            var g=e.Graphics;
            Masthead(g,true);
            PaintBox(g,Color.White,0,314,W,264-cut);
            using(var pen=new Pen(Primary,2f)){
                for(int i=0;i<3;i++)DrawStep(g,pen,i,42+i*298,y0);
            }
            using(var pen=new Pen(Line)){
                for(int i=1;i<3;i++)g.DrawLine(pen,18+i*298,y0,18+i*298,y0+162-cut/2);
                g.DrawLine(pen,0,578-cut,W,578-cut);
            }
        };
        WelcomeControl(new Label(),T("사용 중인 MO2를 선택하세요","Choose your Mod Organizer 2"),36,78,622,60,35,true,Color.White);
        WelcomeControl(new Label(),T("ModOrganizer.exe나 MO2 폴더를 여기에 놓아도 됩니다.",
            "You can also drop ModOrganizer.exe or its folder here."),39,142,625,35,17,false,Sky);
        WelcomeControl(start,T("MO2 찾아보기    →","Browse for MO2    →"),40,206,230,56,18,true,Dark);
        start.BackColor=Sun;start.FlatAppearance.BorderSize=0;
        start.FlatAppearance.MouseOverBackColor=Color.FromArgb(255,233,197);
        start.Click+=(s,e)=>Browse();
        var steps=SetupIO.Korean?new[]{"프로필 확인","설치 범위 선택","게임에서 확인"}:
            new[]{"Choose a profile","Review changes","Check the result"};
        var copy=SetupIO.Korean?new[]{"게임과 MO2를 닫아 주세요.\n프로필을 복제하고 세이브와\n캐시를 백업하세요.",
            "본체는 선택한 프로필에 설치합니다.\n공용 옵션은 다른 게임과 모든\n프로필에도 영향을 줍니다.",
            "같은 프로필로 SKSE를 실행하세요.\n메뉴 진입 후 게임과 MO2를 닫고\n도우미에서 결과를 확인하세요."}:
            new[]{"Close Skyrim and MO2. Clone a\nprofile and back up your saves\nand caches.",
            "The core is per profile. Shared\noptions affect every profile and\ngame using this MO2.",
            "Launch SKSE to the menu. Close\nthe game and MO2, then return\nhere to check acceleration."};
        for(int i=0;i<3;i++){
            int left=42+i*298;
            WelcomeControl(new Label(),"0"+(i+1),left+48,y0-1,64,32,16,true,Primary);
            WelcomeControl(new Label(),steps[i],left-2,y0+46-cut/6,264,37,21,true,Ink);
            WelcomeControl(new Label(),copy[i],left-2,y0+88-cut/5,269,78,15,false,Muted);
        }
        WelcomeControl(new Label(),T("이미 설치하셨나요?","Already installed?"),38,591-cut,540,36,18,true,Ink);
        WelcomeControl(new Label(),T("같은 MO2를 선택하면 설치 상태와 가속 결과를 볼 수 있습니다. 선택만으로 파일이 바뀌지 않습니다.",
           "Open the same MO2 to see results and recovery options. Selecting it does not change any files."),
           38,630-cut,866,37,15,false,Muted);
        foreach(Control c in page.Controls)if(c!=welcome && c!=language)c.Visible=false;
        welcome.BringToFront();welcome.Controls.Add(language);language.BringToFront();
        AcceptButton=start;
    }
    bool onWelcome=true;
    void LeaveWelcome(){
        if(!onWelcome)return;
        onWelcome=false;
        AcceptButton=null;
        page.Controls.Add(language);welcome.Visible=false;
        foreach(Control c in page.Controls)if(c!=welcome && c!=results)c.Visible=true;
        choose.Visible=chooseProfile.Visible=scope.Visible=refreshAlso.Visible=false;
    }
    void LayoutSetup(){
        page.Size=new Size(W,HeightForPage);Controls.Add(page);
        page.BackColor=Paper;
        page.Paint+=SetupPainting;
        Add(language,T("English","한국어"),809,17,95,33,14,true);
        language.BackColor=Dark;language.ForeColor=Color.White;language.TabIndex=90;
        language.FlatAppearance.BorderColor=Color.FromArgb(105,142,163);
        language.Click+=(s,e)=>{ReloadLanguage=true;Close();};
        Add(summary,"",31,49,689,46,27,true);
        Add(hint,"",33,91,687,50,16);
        summary.BackColor=hint.BackColor=Color.Transparent;
        Add(new Label(),T("MO2 위치","MO2 path"),32,157,102,37,16,true);
        Add(location,"",142,157,504,37,15);
        instances.Format+=(s,e)=>{var f=e.ListItem as string;
            if(f!=null)e.Value=Path.GetFileName(Path.GetDirectoryName(f))+"    ·    "+Path.GetDirectoryName(f);};
        instances.FormattingEnabled=true;
        location.BackColor=Paper;location.Padding=new Padding(8,0,4,0);
        Add(browse,T("찾아보기","Browse"),656,157,117,37,15,true);
        Add(refresh,T("다시 확인","Refresh"),782,157,122,37,15,true);
        Add(new Label(),T("인스턴스","Instance"),32,205,102,31,16,true);
        Add(instances,"",142,206,365,31,16);
        Add(new Label(),T("프로필","Profile"),528,205,80,31,16,true);
        Add(profiles,"",609,206,295,31,16);
        Add(choose,T("MO2 선택 후 표시","Select MO2 first"),142,205,365,31,15);
        choose.ForeColor=Muted;choose.SendToBack();
        Add(chooseProfile,T("인스턴스 선택 후 표시","Select an instance first"),609,205,295,31,15);
        chooseProfile.ForeColor=Muted;chooseProfile.SendToBack();
        Add(runtime,"",142,239,762,31,14);
        var labels=new[]{T("SKSE 본체","SKSE core"),T("프로필","Profile"),"MO2 Refresh","USVFS 2P.1",T("최근 실행","Last run")};
        for(int i=0;i<5;i++){
            int y=292+42*i-cut/4;
            Add(new Label(),labels[i],48,y,139,40,16,true);
            Add(badges[i]=new Label(),"",183,y+5,129,30,15,true);
            badges[i].TextAlign=ContentAlignment.MiddleCenter;
            Add(captions[i]=new Label(),"",331,y,555,40,15);
            Row(i,T("대기","Waiting"),"—",Muted);
        }
        Add(shared,"",33,510-cut/3,865,44,16,true);
        Add(refreshAlso,T("MO2 Refresh도 적용","Also apply MO2 Refresh"),659,510-cut/3,245,44,15,true);
        refreshAlso.CheckedChanged+=(s,e)=>Actions();
        Add(scope,T("본체는 선택한 프로필에 적용됩니다. 공용 파일은 같은 MO2의 모든 게임과 프로필에 영향을 줍니다.",
            "The core applies to this profile. Shared files affect all games and profiles using this MO2."),32,510-cut/3,872,44,15);
        scope.ForeColor=Muted;scope.SendToBack();
        Add(details,"",32,589-cut/2,176,48,15,true);
        Add(undo,T("본체 되돌리기","Undo core"),219,589-cut/2,165,48,15,true);
        Add(stock,T("공용 파일 복구","Restore shared files"),394,589-cut/2,193,48,15,true);
        Add(go,"",642,587-cut/2,262,52,17,true);
        Add(foot,T("실행 기록은 모든 프로필이 공유합니다. 설치 전에 세이브와 캐시를 별도로 백업하세요.",
            "Logs are shared across profiles. Back up your saves and caches separately."),32,649,872,30,14);
        foot.ForeColor=Muted;
        if(cut>0){foot.Top=612;foot.Height=25;}
        browse.TabIndex=1;instances.TabIndex=2;profiles.TabIndex=3;refresh.TabIndex=4;
        shared.TabIndex=5;refreshAlso.TabIndex=6;go.TabIndex=7;
        details.TabIndex=8;undo.TabIndex=9;stock.TabIndex=10;
        Disposed+=(s,e)=>{if(banner!=null)banner.Dispose();if(panorama!=null)panorama.Dispose();tips.Dispose();};
    }
}
