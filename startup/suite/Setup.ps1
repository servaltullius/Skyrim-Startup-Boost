#requires -Version 5.1
param([switch]$CheckLayout)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$ko=[Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName -eq 'ko' -or [Globalization.CultureInfo]::CurrentCulture.TwoLetterISOLanguageName -eq 'ko'
function Get-LabelText($En,$Kr) { if($ko){$Kr}else{$En} }
$window=[Windows.Forms.Form]::new()
$window.Text='ActiveStartupSuite   /   MO2 2.5.2'
$window.StartPosition='CenterScreen'
$window.Font=[Drawing.Font]::new('Segoe UI',10)
$window.AutoScaleMode='Dpi'
$window.ClientSize=[Drawing.Size]::new(640,360)
$window.FormBorderStyle='FixedDialog'
$window.MaximizeBox=$false
function Add-Field($Type,$Label,$X,$Y,$Width,$Height) {
    $c=New-Object "System.Windows.Forms.$Type"
    $c.Text=$Label
    $c.SetBounds($X,$Y,$Width,$Height)
    $window.Controls.Add($c)
    return $c
}
$null=Add-Field Label (Get-LabelText '1. Select ModOrganizer.exe. Close MO2, all tools and games first.' '1. MO2와 게임, 도구를 모두 종료하고 ModOrganizer.exe를 선택하세요.') 18 14 610 25
$path=Add-Field TextBox '' 18 47 460 32
$path.ReadOnly=$true
$browse=Add-Field Button (Get-LabelText 'Select MO2...' 'MO2 선택...') 490 42 132 35
$null=Add-Field Label (Get-LabelText 'Recommended for all profiles: MO2 refresh + USVFS 2P.1 (5 files). Originals backed up.' '전체 프로필에 MO2 갱신 최적화와 USVFS 2P.1을 적용합니다. 원본 5개는 백업됩니다.') 18 89 605 42
$install=Add-Field Button (Get-LabelText 'Install recommended' '권장 설정 설치') 18 130 216 40
$restore=Add-Field Button (Get-LabelText 'Restore originals' '원본 복구') 248 130 186 40
$status=Add-Field Button (Get-LabelText 'Check status' '상태 확인') 448 130 174 40
$report=Add-Field TextBox '' 18 182 604 72
$report.Multiline=$true
$report.ReadOnly=$true
$report.ScrollBars='Vertical'
$null=Add-Field Label (Get-LabelText '2. Install only Install-in-MO2.zip in MO2. Enable it in each desired profile.' '2. MO2에서 Install-in-MO2.zip만 설치하고 원하는 프로필에서 켜세요.') 18 270 610 25
$show=Add-Field Button (Get-LabelText 'Show mod ZIP' '본체 ZIP 위치 열기') 18 301 216 40
$null=Add-Field Label (Get-LabelText 'To remove: disable the mod in MO2, close MO2, then restore originals here.' '삭제 시 MO2에서 모드를 끄고 종료한 뒤 이 창에서 원본 복구를 누르세요.') 248 299 375 54
function Invoke-ManagerAction($Mode) {
    $install.Enabled=$restore.Enabled=$false
    try {
        if($Mode -ne 'Status'){
            $answer=[Windows.Forms.MessageBox]::Show($window,("$Mode   (5 files / all profiles)"+[Environment]::NewLine+$path.Text),$window.Text,'OKCancel','Warning')
            if($answer -eq 'OK'){ $report.Text=(& "$PSScriptRoot/Manage.ps1" -Root $path.Text -Action $Mode | Out-String) }
        }
        $result=& "$PSScriptRoot/Manage.ps1" -Root $path.Text -Action Status
        $report.Text=switch($result) {
            'Optimized files: 0/5' { Get-LabelText '0/5   Originals verified. Ready to install.' '0/5   원본 확인 완료. 권장 설정을 설치할 수 있습니다.' }
            'Optimized files: 5/5' { Get-LabelText '5/5   Enabled for all profiles. Check the core mod in MO2.' '5/5   모든 프로필에 적용됨. MO2에서 본체도 켜져 있는지 확인하세요.' }
            default { $result + [Environment]::NewLine + (Get-LabelText 'Mixed files. Restore before playing.' '일부만 적용됐습니다. 게임 실행 전에 복구하세요.') }
        }
        $install.Enabled=$result -eq 'Optimized files: 0/5'
        $restore.Enabled=!$install.Enabled
    } catch {
        $report.Text=$_.Exception.Message
        if($report.Text -match 'Unknown file|Unsupported MO2'){
            $report.Text += [Environment]::NewLine + (Get-LabelText 'Unsupported build. Use the core ZIP alone on an intact original installation.' '지원하지 않는 파일입니다. 원본 상태에서 본체 ZIP만 사용할 수 있습니다.')
        }
    }
}
$browse.Add_Click({
    $pick=[Windows.Forms.OpenFileDialog]::new()
    try {
        $pick.Filter='MO2|ModOrganizer.exe'
        if($pick.ShowDialog($window) -eq 'OK'){
            $path.Text=[IO.Path]::GetDirectoryName($pick.FileName)
            $status.Enabled=$true
            Invoke-ManagerAction Status
        }
    } finally {$pick.Dispose()}
})
$install.Add_Click({Invoke-ManagerAction Install})
$restore.Add_Click({Invoke-ManagerAction Restore})
$status.Add_Click({Invoke-ManagerAction Status})
$install.Enabled=$restore.Enabled=$status.Enabled=$false
$show.Add_Click({Start-Process explorer.exe -ArgumentList ('/select,"'+$PSScriptRoot+'\Install-in-MO2.zip"')})
try {
    if($CheckLayout){
        if($install.Enabled -or $restore.Enabled -or !$browse.Enabled){throw 'Unsafe initial state'}
        'Layout OK'
    } else { $null=$window.ShowDialog() }
} finally { $window.Dispose() }
