param([string]$Tool,[string]$Root,[string]$Stock,[string]$Qt,[switch]$Screen,[switch]$Busy)
$ErrorActionPreference="Stop"
[Threading.Thread]::CurrentThread.CurrentUICulture=[Globalization.CultureInfo]::GetCultureInfo('ko-KR')
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$asm=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Tool).Path)
$type=$asm.GetType('Boost')
$expected=$asm.GetType('Pins').GetField('Selected').GetValue($null)
$pins=$asm.GetType('Pins').GetField('Files').GetValue($null)
function Require-Condition($pass,$label){if(!$pass){throw $label}}
function Expect-Rejection([scriptblock]$fn){$blocked=$false;try{& $fn}catch{$blocked=$true}; Require-Condition $blocked 'unexpected acceptance'}
if(Test-Path -LiteralPath $Root){throw 'existing QA folder'}
$null=New-Item -ItemType Directory -Path "$Root/dlls"
foreach($n in $pins.Keys){[IO.File]::Copy("$Stock/$n","$Root/$n")}
[IO.File]::Copy($Qt,"$Root/dlls/Qt6Core.dll")
$exe="$Root/ModOrganizer.exe"
$backup="$Root/SkyrimStartupBoost.backup-v1"
$app=[Activator]::CreateInstance($type,[object[]]@($exe))
Require-Condition ($app.Inspect() -eq 0) 'not stock'
$app.CanInstall()
if($Screen){
 [Windows.Forms.Application]::EnableVisualStyles()
 $form=[Activator]::CreateInstance($asm.GetType('Manager'))
 $null=$form.GetType().GetMethod('SelectPath',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($form,[object[]]@($exe))
 $null=$form.Handle;foreach($ctrl in $form.Controls){$null=$ctrl.Handle};$form.PerformLayout()
 $bmp=New-Object Drawing.Bitmap $form.Width,$form.Height
 $form.DrawToBitmap($bmp,([Drawing.Rectangle]::new(0,0,$form.Width,$form.Height)))
 $bmp.Save("$Root.png",[Drawing.Imaging.ImageFormat]::Png)
 $bmp.Dispose();$form.Dispose()
}
if($Busy){Expect-Rejection {$app.Apply($true)};Require-Condition ($app.Inspect() -eq 0) 'busy changed';'busy verified';return}
$null=New-Item -ItemType Directory -Path $backup
$n=$expected[0]
[IO.File]::Copy("$Root/$n","$backup/$n")
$app.Apply($true)
$app.Apply($true)
Require-Condition ($app.Inspect() -eq $expected.Count) 'install'
foreach($f in $pins.Keys){
 $kind=[int]($expected -contains $f)
 Require-Condition ((Get-FileHash -LiteralPath "$Root/$f").Hash -eq $pins[$f][$kind]) 'hash'
}
[IO.File]::Move("$backup/$n","$backup/$n.keep")
Expect-Rejection {$app.Inspect()}
[IO.File]::WriteAllText("$backup/$n","bad")
Expect-Rejection {$app.Apply($false)}
[IO.File]::Move("$backup/$n","$backup/$n.bad")
[IO.File]::Move("$backup/$n.keep","$backup/$n")
$app.Apply($false);$app.Apply($false)
foreach($f in $expected){
 Require-Condition ((Get-FileHash -LiteralPath "$Root/$f").Hash -eq $pins[$f][0]) "restore failed $f"
}
if($expected.Count -lt 5){
 $other=($pins.Keys | Where-Object {$_ -notin $expected} | Select-Object -First 1)
 $app.Apply($true)
 [IO.File]::AppendAllText("$Root/$other","changed")
 Expect-Rejection {$app.CheckOther()}
 $app.Apply($false)
 Require-Condition ((Get-Item -LiteralPath "$Root/$other").Length -eq ((Get-Item -LiteralPath "$Stock/$other").Length+7)) 'other changed'
 [IO.File]::Copy("$Stock/$other","$Root/$other",$true)
}
if($expected.Count -gt 1){
 $lock=[IO.File]::Open("$Root/$($expected[-1])","Open","Read","Read")
 try{Expect-Rejection {$app.Apply($true)}}finally{$lock.Dispose()}
 Require-Condition ($app.Inspect() -eq 0) 'rollback'
 $app.Apply($true)
 [IO.File]::Copy("$backup/$n","$Root/$n",$true)
 Expect-Rejection {$app.Apply($true)}
 $app.Apply($false)
}
foreach($f in $pins.Keys){Require-Condition ((Get-FileHash -LiteralPath "$Root/$f").Hash -eq $pins[$f][0]) 'restore'}
[IO.File]::AppendAllText("$Root/$n","unknown")
Expect-Rejection {$app.Apply($true)}
Require-Condition ((Get-Item -LiteralPath "$Root/$n").Length -eq ((Get-Item -LiteralPath "$Stock/$n").Length+7)) 'unknown overwritten'
"PASS $($expected.Count) files"
