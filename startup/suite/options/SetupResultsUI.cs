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
    readonly Color Blue=Color.FromArgb(159,202,255);
    bool showingResults;
    int gridHeight,guideTop;
    Font regularHeadline;
    readonly Font compactHeadline=Face(16,true);
    bool HasResults {get{return plan!=null && plan.Report.Menu && plan.Report.Stamp!=null;}}

    void BuildResults() {
        results.SetBounds(0,82,814,598);
        results.Visible=false;
        results.BackColor=Dark;
        page.Controls.Add(results);
        AddResult(runDate,"",29,10,612,27,14);
        AddResult(runRefresh,T("다시 확인","Refresh"),667,16,119,37,14,true);
        AddResult(headline,"",27,36,621,38,22,true);
        AddResult(totals,"",29,77,757,28,15,true);
        AddResult(scopeNote,"",29,109,523,29,14);
        AddResult(showAll,T("모든 항목 보기","Show all"),563,108,223,29,14);
        showAll.TextAlign=ContentAlignment.MiddleLeft;
        showAll.CheckAlign=ContentAlignment.MiddleLeft;
        showAll.CheckedChanged+=(s,e)=>{if(showingResults)FillRows();};
        runRefresh.Click+=(s,e)=>SelectPath(exe,true);
        grid.SetBounds(28,146,758,292);
        grid.AllowUserToAddRows=grid.AllowUserToDeleteRows=grid.AllowUserToResizeRows=grid.AllowUserToResizeColumns=false;
        grid.AllowUserToOrderColumns=false;
        grid.ReadOnly=true;grid.MultiSelect=false;grid.RowHeadersVisible=false;
        grid.SelectionMode=DataGridViewSelectionMode.FullRowSelect;
        grid.BackgroundColor=Dark;grid.GridColor=Line;grid.BorderStyle=BorderStyle.None;
        grid.CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal;
        grid.EnableHeadersVisualStyles=false;
        grid.ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None;
        grid.ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing;
        grid.ColumnHeadersHeight=33;grid.RowTemplate.Height=37;
        grid.ColumnHeadersDefaultCellStyle=new DataGridViewCellStyle{
            BackColor=PanelInk,ForeColor=Muted,SelectionBackColor=PanelInk,SelectionForeColor=Muted,
            Padding=new Padding(7,0,0,0),Font=Face(14,true),WrapMode=DataGridViewTriState.False};
        grid.DefaultCellStyle=new DataGridViewCellStyle{
            BackColor=Dark,ForeColor=Ink,SelectionBackColor=Color.FromArgb(44,55,67),SelectionForeColor=Ink,
            Padding=new Padding(7,0,0,0),Font=Face(14),WrapMode=DataGridViewTriState.False};
        grid.ScrollBars=ScrollBars.Vertical;
        grid.AccessibleName=T("최근 실행의 모드별 가속 결과","Acceleration by mod in the last run");
        grid.AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill;
        var headings=new[]{T("모드 · 기능","Mod / feature"),T("전용 가속","Dedicated"),
            T("처리 내용 또는 이유","Work or reason"),T("문자 변환 (별도)","Text (separate)")};
        int[] weights={187,127,284,135};
        for(int i=0;i<headings.Length;i++) {
            grid.Columns.Add(new DataGridViewTextBoxColumn{HeaderText=headings[i],FillWeight=weights[i],
                SortMode=DataGridViewColumnSortMode.NotSortable,ReadOnly=true});
        }
        grid.Columns[0].DefaultCellStyle.Font=Face(14,true);
        grid.Columns[1].DefaultCellStyle.Font=Face(14,true);
        grid.CurrentCellChanged+=(s,e)=>SelectionHint();
        grid.KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.Enter){e.SuppressKeyPress=true;ShowReport();}
        };
        grid.CellDoubleClick+=(s,e)=>{if(e.RowIndex>=0)ShowReport();};
        results.Controls.Add(grid);
        AddResult(guide,"",28,443,758,54,14);
        guide.BackColor=PanelInk;
        guide.Padding=new Padding(12,0,8,0);
        AddResult(back,T("설치 상태 및 복구","Setup and recovery"),28,505,201,43,15,true);
        back.Click+=(s,e)=>{CloseResults();details.Focus();};
        AddResult(diagnostics,T("상세 기록 및 복사","Details and copy"),552,505,234,43,15,true);
        diagnostics.BackColor=Gold;diagnostics.ForeColor=Dark;diagnostics.FlatAppearance.BorderColor=Gold;
        diagnostics.Click+=(s,e)=>ShowReport();
        var key=new Label();
        AddResult(key,T("문자 변환은 별도 기능입니다.  —  는 해당 기록이 없다는 뜻입니다.",
            "Text conversion is separate. A dash means there is no record for that column."),28,555,758,31,13);
        key.ForeColor=Muted;
    }
    void AddResult(Control c,string title,int x,int y,int w,int h,int size,bool bold=false) {
        Add(c,title,x,y,w,h,size,bold);
        results.Controls.Add(c);
    }
    void CloseResults(){
        if(!showingResults)return;
        showingResults=false;
        results.Visible=false;
        foreach(Control c in covered)c.Visible=true;
        covered.Clear();
    }
    void ShowResults(){
        if(Working || !HasResults || showingResults)return;
        var r=plan.Report;
        // Preserve profile, option choices and restore buttons on the setup page.
        foreach(Control c in page.Controls)
            if(c!=results && c.Top>=results.Top && c.Visible){covered.Add(c);c.Visible=false;}
        LabelText(runDate,T("최근 실행  ","Last run  ")+r.Stamp+
            T("   ·   모든 프로필 공용 로그   ·   시각을 확인하세요","   ·   Shared across profiles. Check the time."),Muted);
        int extra=r.Rows.Count(x=>x.Extra && x.Status==State.Used);
        string issues=r.IssueTitle;
        string title=issues!=""?issues:r.Active+extra>0?T("모드별 가속 결과","Acceleration by mod"):
            T("전용 가속 사용 기록 없음","No dedicated use recorded");
        if(regularHeadline==null)regularHeadline=headline.Font;
        headline.Font=TextRenderer.MeasureText(title,regularHeadline).Width>headline.Width?compactHeadline:regularHeadline;
        LabelText(headline,title,r.Warning?Warn:issues!=""?Gold:Ink);
        LabelText(totals,T("메뉴 도달    ·    공통 "+r.Common+"    ·    모드 전용 "+r.Active+"    ·    문자 변환 "+r.Conversions,
            "Menu reached    ·    Common "+r.Common+"    ·    Dedicated "+r.Active+"    ·    Text "+r.Conversions)+
            (extra>0?T("    ·    추가 연동 "+extra,"    ·    Extra "+extra):""),r.Warning?Muted:Ink);
        if(gridHeight==0){gridHeight=grid.Height;guideTop=guide.Top;}
        showAll.Checked=!r.Rows.Any(x=>x.Important);
        showingResults=true;
        results.Visible=true;results.BringToFront();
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
        var all=plan.Report.Rows.ToList();
        var rows=all.Where(x=>showAll.Checked || x.Important).ToList();
        int missing=all.Count(x=>x.Status==State.Missing),unknown=all.Count(x=>x.Status==State.Unknown);
        showAll.Enabled=all.Any(x=>x.Important) && all.Any(x=>!x.Important);
        showAll.Visible=showAll.Enabled;
        showAll.Text=T("미감지·확인 불가도 보기","Include absent / unknown");
        LabelText(scopeNote,T("표시 "+rows.Count+" / "+all.Count+"     모드 미감지 "+missing+"   ·   확인 불가 "+unknown,
            "Showing "+rows.Count+" / "+all.Count+"     Not detected "+missing+"   ·   Unknown "+unknown),Muted);
        grid.SuspendLayout();
        try {
            grid.Rows.Clear();
            int rowHeight=gridHeight/(rows.Count<=4?6:8);
            grid.ColumnHeadersHeight=gridHeight-7*(gridHeight/8);
            grid.RowTemplate.Height=rowHeight;
            grid.Height=Math.Min(gridHeight,grid.ColumnHeadersHeight+rowHeight*rows.Count);
            guide.Top=guideTop-gridHeight+grid.Height;
            guide.Height=back.Top-guide.Top-9;
            foreach(var entry in rows){
                int i=grid.Rows.Add(entry.Name,RunResults.Caption(entry.Status),entry.Evidence,entry.TextLabel);
                var row=grid.Rows[i];row.Tag=entry;
                Color state=StatusColor(entry.Status),text=entry.TextStatus.HasValue?StatusColor(entry.TextStatus.Value):Muted;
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
        var group=entry.Extra?T("추가 연동  ·  ","Extra  ·  "):"";
        string lead=group+entry.Name;
        string message=plan.Report.Guidance(entry);
        if(guide.Height>gridHeight*0.31) {
            lead+="    "+RunResults.Caption(entry.Status);
            if(entry.TextStatus.HasValue)lead+=T("    /    문자 변환 ","    /    Text ")+entry.TextLabel;
            message=lead+Environment.NewLine+Environment.NewLine+message;
        } else message=lead+"   ·   "+message;
        LabelText(guide,message,plan.Report.Warning || entry.Failed?Warn:Ink);
    }
}
