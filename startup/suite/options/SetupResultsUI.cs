using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;
using State=RunResults.State;

public sealed partial class Manager {
    readonly Panel results=new Panel();
    readonly List<Control> covered=new List<Control>();
    readonly DataGridView grid=new DataGridView();
    readonly Label runDate=new Label(),headline=new Label(),totals=new Label(),guide=new Label(),scopeNote=new Label();
    readonly CheckBox showAll=new CheckBox();
    readonly Button back=new Button(),runRefresh=new Button(),diagnostics=new Button();
    readonly Color Blue=Color.FromArgb(32,83,139);
    readonly Label[] metrics=new Label[4];
    bool showingResults;
    int gridHeight;
    readonly Font extraFont=Face(13,true);
    bool HasResults {get{return plan!=null && plan.Report.Menu && plan.Report.Stamp!=null;}}

    void BuildResults() {
        Disposed+=(s,e)=>extraFont.Dispose();
        results.Size=page.Size;
        results.Visible=false;results.BackColor=Paper;
        page.Controls.Add(results);
        results.Paint+=(sender,e)=>{
            Masthead(e.Graphics,false);
            PaintBox(e.Graphics,Color.White,0,145,W,62);
            for(int i=1;i<4;i++)PaintBox(e.Graphics,Line,23+223*i,161,1,30);
            using(var pen=new Pen(Primary,1.8f)){
                var g=e.Graphics;
                g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                g.DrawArc(pen,36,166,23,23,145,250);
                g.DrawLine(pen,47,178,53,170);
                for(int k=0;k<3;k++)g.DrawLines(pen,new[]{new Point(260,171+5*k),new Point(271,177+5*k),new Point(282,171+5*k)});
                g.DrawLines(pen,new[]{new Point(260,171),new Point(271,165),new Point(282,171)});
                g.DrawRectangle(pen,485,166,20,20);
                g.DrawLine(pen,489,176,501,176);g.DrawLine(pen,495,170,495,182);
                g.DrawLine(pen,709,167,727,167);g.DrawLine(pen,718,167,718,185);g.DrawLine(pen,713,185,723,185);
            }
            PaintBox(e.Graphics,Line,0,207,W,1);
            PaintBox(e.Graphics,Line,32,HeightForPage-78,872,1);
        };
        AddResult(headline,"",31,49,688,48,29,true);
        AddResult(totals,"",33,92,662,45,16);
        string[] captions={T("공통 가속","Common"),T("모드 전용","Dedicated"),T("추가 연동","Extra"),T("문자 변환","Text")};
        for(int i=0;i<4;i++){
            var c=new Label();
            AddResult(c,captions[i],68+223*i,148,i==0?86:96,55,16,true);
            c.ForeColor=Muted;
            AddResult(metrics[i]=new Label(),"",(i==0?154:165)+223*i,148,i==0?76:65,55,22,true);
            metrics[i].TextAlign=ContentAlignment.MiddleRight;
        }
        AddResult(runDate,"",32,212,630,34,15);
        AddResult(showAll,T("미감지·확인 불가도 보기","Include absent / unknown"),653,212,251,34,15,true);
        showAll.TextAlign=ContentAlignment.MiddleLeft;
        showAll.CheckAlign=ContentAlignment.MiddleLeft;
        showAll.CheckedChanged+=(s,e)=>{if(showingResults)FillRows();};
        runRefresh.Click+=(s,e)=>SelectPath(exe,true);
        gridHeight=278-cut;grid.SetBounds(32,251,872,gridHeight);
        grid.AllowUserToAddRows=grid.AllowUserToDeleteRows=grid.AllowUserToResizeRows=grid.AllowUserToResizeColumns=false;
        grid.AllowUserToOrderColumns=false;
        grid.ReadOnly=true;grid.MultiSelect=false;grid.RowHeadersVisible=false;
        grid.SelectionMode=DataGridViewSelectionMode.FullRowSelect;
        grid.BackgroundColor=Color.White;grid.GridColor=Line;grid.BorderStyle=BorderStyle.None;
        grid.CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal;
        grid.EnableHeadersVisualStyles=false;
        grid.ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None;
        grid.ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing;
        grid.ColumnHeadersHeight=33;grid.RowTemplate.Height=37;
        grid.ColumnHeadersDefaultCellStyle=new DataGridViewCellStyle{
            BackColor=Color.FromArgb(223,232,237),ForeColor=Ink,SelectionBackColor=PanelInk,SelectionForeColor=Muted,
            Padding=new Padding(10,0,0,0),Font=Face(15,true),WrapMode=DataGridViewTriState.False};
        grid.DefaultCellStyle=new DataGridViewCellStyle{
            BackColor=Color.White,ForeColor=Ink,SelectionBackColor=Color.FromArgb(218,240,237),SelectionForeColor=Ink,
            Padding=new Padding(10,0,0,0),Font=Face(15),WrapMode=DataGridViewTriState.False};
        grid.ScrollBars=ScrollBars.Vertical;
        grid.AccessibleName=T("최근 실행의 모드별 가속 결과","Acceleration by mod in the last run");
        grid.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill;
        var headings=new[]{T("모드 · 기능","Mod / feature"),T("가속 상태","Status"),
            T("처리 내용 또는 이유","Work or reason"),T("문자 변환 (별도)","Text (separate)")};
        int[] weights={217,151,318,166};
        for(int i=0;i<headings.Length;i++) {
            grid.Columns.Add(new DataGridViewTextBoxColumn{HeaderText=headings[i],FillWeight=weights[i],
                SortMode=DataGridViewColumnSortMode.NotSortable,ReadOnly=true});
        }
        grid.Columns[0].DefaultCellStyle.Font=Face(15,true);
        grid.Columns[1].DefaultCellStyle.Font=Face(15,true);
        grid.Cursor=Cursors.Hand;
        grid.CellPainting+=PaintStatus;
        grid.CurrentCellChanged+=(s,e)=>SelectionHint();
        grid.KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.Enter){e.SuppressKeyPress=true;if(AcceptButton!=null)AcceptButton.PerformClick();}
        };
        grid.CellDoubleClick+=(s,e)=>{if(e.RowIndex>=0)ShowReport();};
        results.Controls.Add(grid);
        AddResult(guide,"",32,538-cut,872,68,15);
        guide.BackColor=Color.FromArgb(227,236,242);
        guide.Padding=new Padding(15,0,15,0);
        AddResult(scopeNote,"",32,HeightForPage-65,222,47,14);
        AddResult(back,T("설치 상태 및 복구","Setup and recovery"),260,HeightForPage-63,214,47,16,true);
        back.Click+=(s,e)=>{CloseResults();go.Focus();};
        AddResult(diagnostics,T("상세 기록 및 복사","Details and copy"),486,HeightForPage-63,219,47,16,true);
        diagnostics.Click+=(s,e)=>ShowReport();
        AddResult(runRefresh,T("다시 확인","Refresh"),717,HeightForPage-63,187,47,16,true);
        grid.TabIndex=0;showAll.TabIndex=1;back.TabIndex=2;diagnostics.TabIndex=3;runRefresh.TabIndex=4;
    }
    string StatusText(RunResults.Entry item) {
        return (item.Extra?T("추가 · ","Extra · "):"")+RunResults.Caption(item.Status);
    }
    void PaintStatus(object sender,DataGridViewCellPaintingEventArgs e){
        if(e.RowIndex<0 || e.ColumnIndex<0)return;
        var item=grid.Rows[e.RowIndex].Tag as RunResults.Entry;
        if(item==null)return;
        bool selected=(e.State&DataGridViewElementStates.Selected)!=0;
        if(e.ColumnIndex==0 && selected){
            e.Paint(e.ClipBounds,e.PaintParts);
            PaintBox(e.Graphics,Primary,e.CellBounds.X,e.CellBounds.Y,4,e.CellBounds.Height-1);
            e.Handled=true;
        }
        if(e.ColumnIndex!=1)return;
        e.PaintBackground(e.ClipBounds,true);
        Color color=item.ExpectedSkip?Muted:StatusColor(item.Status);
        var bounds=e.CellBounds;
        int height=Math.Min(bounds.Height-5,30);
        var area=new Rectangle(bounds.X+10,bounds.Y+(bounds.Height-height)/2,Math.Min(bounds.Width-15,128),height);
        using(var tint=new SolidBrush(Color.FromArgb(23,color)))e.Graphics.FillRectangle(tint,area);
        TextRenderer.DrawText(e.Graphics,StatusText(item),e.CellStyle.Font,area,color,
            TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding);
        e.Handled=true;
    }
    void AddResult(Control c,string title,int x,int y,int w,int h,int size,bool bold=false) {
        Add(c,title,x,y,w,h,size,bold);
        results.Controls.Add(c);
    }
    void CloseResults(){
        if(!showingResults)return;
        showingResults=false;AcceptButton=null;
        results.Visible=false;page.Controls.Add(language);language.BringToFront();
        foreach(Control c in covered)c.Visible=true;
        covered.Clear();Actions();
    }
    void ShowResults(){
        if(Working || !HasResults || showingResults)return;
        var r=plan.Report;
        // Preserve profile, option choices and restore buttons on the setup page.
        foreach(Control c in page.Controls)
            if(c!=results && c!=language && c.Visible){covered.Add(c);c.Visible=false;}
        LabelText(runDate,T("메뉴 도달   "+r.Stamp+"    ·    모든 프로필이 공유하는 기록입니다. 시각을 확인하세요.",
            "Menu   "+r.Stamp+"    ·    Shared by all profiles. Check the time."),Muted);
        LabelText(headline,r.Headline,r.Warning?Color.FromArgb(255,185,165):r.ReviewCount>0?Sun:Color.White);
        string notice=r.Notice;
        if(!r.Warning && r.ReviewCount==0 && plan.RecommendStock && plan.Mo==1)
            notice=T("메뉴가 늦으면 공용 파일을 복구하고 USVFS만 다시 적용하세요.",
                "If menus are slow, restore shared files and reapply only USVFS.");
        LabelText(totals,notice,Sky);
        var values=new[]{r.Common,r.Active.ToString(),r.Extras.ToString(),r.Conversions.ToString()};
        for(int i=0;i<4;i++){
            bool count=i!=0 || r.Common=="3/3";
            var value=values[i];
            if(!count && value.Length>4)value=T("일부 확인","Partial");
            if(i==0 && metrics[i].Font.Size!=(count?22:15))metrics[i].Font=Face(count?22:15,true);
            LabelText(metrics[i],value,i==0 && r.Warning?Warn:count && value!="0"?Primary:Muted);
            tips.SetToolTip(metrics[i],values[i]+T("  ·  가속이 확인된 기능 수","  ·  Features used"));
        }
        foreach(Button button in new[]{diagnostics,runRefresh}){
            button.FlatAppearance.BorderSize=1;button.BackColor=Color.White;button.ForeColor=Ink;
            button.FlatAppearance.MouseOverBackColor=Color.FromArgb(223,232,237);
        }
        bool alert=r.Warning || r.ReviewCount>0;
        Accent(alert?diagnostics:runRefresh,r.Warning);
        AcceptButton=alert?diagnostics:runRefresh;
        showAll.Checked=r.Rows.Count(x=>x.Important)<3;
        showingResults=true;
        results.Controls.Add(language);
        results.Visible=true;results.BringToFront();language.BringToFront();
        FillRows();
        grid.Focus();
    }
    Color StatusColor(State kind){
        switch(kind) {
        case State.Error:return Warn;
        case State.Partial:case State.Off:case State.Incomplete:return Gold;
        case State.Used:return Good;
        case State.Compared:case State.Idle:return Blue;
        default:return Muted;
        }
    }
    void FillRows() {
        var previous=grid.CurrentRow==null?null:grid.CurrentRow.Tag as RunResults.Entry;
        var all=plan.Report.Rows.OrderBy(x=>x.Failed?0:x.NeedsReview?1:
            x.Status==State.Used?2:x.Status==State.Idle?3:x.ExpectedSkip?4:5).ToList();
        var rows=all.Where(x=>showAll.Checked || x.Important).ToList();
        int missing=all.Count(x=>x.Status==State.Missing),unknown=all.Count(x=>x.Status==State.Unknown);
        showAll.Enabled=all.Any(x=>x.Important) && all.Any(x=>!x.Important);
        showAll.Visible=showAll.Enabled;
        showAll.Text=T("미감지·확인 불가도 보기","Include absent / unknown");
        LabelText(scopeNote,T("기능 "+rows.Count+" / "+all.Count+"개 표시","Showing "+rows.Count+" / "+all.Count)+
            Environment.NewLine+T("미감지 "+missing+"   ·   확인 불가 "+unknown,
                "Absent "+missing+"   ·   Unknown "+unknown),Muted);
        grid.SuspendLayout();
        try {
            grid.Rows.Clear();
            int shown=Math.Min(rows.Count,cut>0?5:7);
            int rowHeight=Math.Min(67,(gridHeight-34)/Math.Max(1,shown));
            grid.ColumnHeadersHeight=Math.Min(40,gridHeight-rowHeight*shown);
            grid.RowTemplate.Height=rowHeight;
            grid.Height=grid.ColumnHeadersHeight+rowHeight*shown;
            guide.Top=grid.Bottom+9;
            guide.Height=HeightForPage-88-guide.Top;
            foreach(var entry in rows){
                int i=grid.Rows.Add(entry.Name,StatusText(entry),entry.Evidence,entry.TextLabel);
                var row=grid.Rows[i];row.Tag=entry;
                Color state=StatusColor(entry.Status),text=entry.TextStatus.HasValue?StatusColor(entry.TextStatus.Value):Muted;
                if(entry.Extra)row.Cells[1].Style.Font=extraFont;
                row.Cells[1].Style.ForeColor=row.Cells[1].Style.SelectionForeColor=state;
                row.Cells[3].Style.ForeColor=row.Cells[3].Style.SelectionForeColor=text;
                row.Cells[2].ToolTipText=entry.Evidence;
                row.Cells[3].ToolTipText=entry.TextReason??T("별도 문자 변환 기록 없음","No text conversion record");
            }
            int focus=rows.IndexOf(previous);
            if(!plan.Report.Warning && focus<0 && rows.Count>0 && rows[0].Status==State.Used && !rows[0].Failed &&
               rows[0].TextStatus!=State.Off && rows[0].TextStatus!=State.Incomplete)
                focus=rows.FindIndex(x=>x.Status==State.Used && x.TextStatus==State.Idle);
            if(grid.Rows.Count>0)grid.CurrentCell=grid[0,Math.Max(0,focus)];
        } finally {grid.ResumeLayout();}
        SelectionHint();
    }
    void SelectionHint(){
        var row=grid.CurrentRow;
        var entry=row==null?null:row.Tag as RunResults.Entry;
        if(entry==null)return;
        if(!showingResults || plan==null)return;
        string message=entry.Name+(entry.Extra?T("  ·  추가 연동","  ·  Extra"):"")+"     "+plan.Report.Guidance(entry);
        if(guide.Height>95)message=entry.Name+"   /   "+RunResults.Caption(entry.Status)+
            (entry.TextStatus.HasValue?T("     ·     문자 변환 ","     ·     Text ")+entry.TextLabel:"")+
            Environment.NewLine+Environment.NewLine+plan.Report.Guidance(entry);
        LabelText(guide,message,plan.Report.Warning || entry.Failed?Warn:Ink);
    }
}
