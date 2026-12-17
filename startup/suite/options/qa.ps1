param(
 [Parameter(Mandatory)][string]$Tool,
 [Parameter(Mandatory)][string]$Root,
 [Parameter(Mandatory)][string]$Stock,
 [Parameter(Mandatory)][string]$Qt,
 [string]$UnsupportedProxy,
 [string]$AlphaStock,
 [string]$Test4Zip,
 [string]$Test4Tool,
 [switch]$Screen,
 [switch]$Busy
)
$ErrorActionPreference="Stop"
[Threading.Thread]::CurrentThread.CurrentUICulture=[Globalization.CultureInfo]::GetCultureInfo('ko-KR')
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$asm=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Tool).Path)
$type=$asm.GetType('Boost')
$pins=$asm.GetType('Pins')
$expected=$pins.GetField('Selected').GetValue($null)
$originals=$pins.GetField('Originals').GetValue($null)
$trial=$pins.GetField('Trial').GetValue($null)
$release=$pins.GetField('Release').GetRawConstantValue()
$backupName='SkyrimStartupBoost.backup-v1'
$proxy='usvfs_proxy_x64.exe'
$set=Split-Path -Leaf $Stock
$nonPublic=[Reflection.BindingFlags]'Instance,NonPublic'

function Require-Condition($pass,$label){if(!$pass){throw $label}}
function Expect-Rejection([scriptblock]$fn){
 try{$null=& $fn}catch{return $_.Exception.GetBaseException().Message}
 throw 'unexpected acceptance'
}
function Get-Hash([string]$file){(Get-FileHash -LiteralPath $file).Hash}
function New-Fixture([string]$dir,[string]$source){
 if(Test-Path -LiteralPath $dir){throw "existing QA folder: $dir"}
 $dir=[IO.Path]::GetFullPath($dir)
 $null=[IO.Directory]::CreateDirectory("$dir/dlls")
 foreach($n in $trial.Keys){[IO.File]::Copy("$source/$n","$dir/$n")}
 [IO.File]::Copy($Qt,"$dir/dlls/Qt6Core.dll")
 return $dir
}
function Check-Files([string]$dir,[string]$source,[bool]$installed){
 foreach($f in $trial.Keys){
  $hash=Get-Hash "$source/$f"
  if($installed -and $expected -contains $f){$hash=$trial[$f]}
  Require-Condition ((Get-Hash "$dir/$f") -eq $hash) "wrong target hash: $f"
 }
}
function Save-Screen([string]$dir,[string]$suffix,[string]$details){
 $form=[Activator]::CreateInstance($asm.GetType('Manager'))
 try{
  $null=$form.GetType().GetMethod('SelectPath',$nonPublic).Invoke($form,[object[]]@("$dir/ModOrganizer.exe"))
  $copy=$form.GetType().GetMethod('ErrorDetails',$nonPublic).Invoke($form,$null)
  Require-Condition ($copy.Contains($form.Text) -and $copy.Contains($release)) 'copy title or release missing'
  Require-Condition ($copy.Contains($details) -and !$copy.Contains($dir)) 'copy lost error details or contains target path'
  $null=$form.Handle
  foreach($ctrl in $form.Controls){$null=$ctrl.Handle}
  $form.PerformLayout()
  $bmp=New-Object Drawing.Bitmap $form.Width,$form.Height
  try{
   $form.DrawToBitmap($bmp,[Drawing.Rectangle]::new(0,0,$form.Width,$form.Height))
   $bmp.Save("$dir-$suffix.png",[Drawing.Imaging.ImageFormat]::Png)
  }finally{$bmp.Dispose()}
 }finally{$form.Dispose()}
}

if($AlphaStock -or $Test4Zip -or $Test4Tool){
 Require-Condition ($AlphaStock -and $Test4Zip -and $Test4Tool -and $expected.Count -eq 5) 'upgrade QA requires Full and all three Test 4 inputs'
 Add-Type -AssemblyName System.IO.Compression,System.IO.Compression.FileSystem
 $zip=[IO.Compression.ZipFile]::OpenRead($Test4Zip)
 try{
  $stream=$zip.GetEntry('BoostManager.exe').Open()
  try{$oldHash=(Get-FileHash -InputStream $stream).Hash}finally{$stream.Dispose()}
 }finally{$zip.Dispose()}
 Require-Condition ($oldHash -eq (Get-Hash $Test4Tool)) 'Test 4 ZIP manager differs from Test 1 manager'
 "Test 4 ZIP manager matches Test 1: $oldHash"
}

$Root=New-Fixture $Root $Stock
$backup="$Root/$backupName"
$app=[Activator]::CreateInstance($type,[object[]]@("$Root/ModOrganizer.exe"))
foreach($f in $trial.Keys){
 Require-Condition ($originals[$f] -contains (Get-Hash "$Stock/$f")) "fixture is not an original: $f"
}
Require-Condition ($app.Inspect() -eq 0) 'not stock'
$app.CanInstall()
if($Screen){
 [Windows.Forms.Application]::EnableVisualStyles()
 Save-Screen $Root 'normal' ''
}
if($Busy){$null=Expect-Rejection {$app.Apply($true)};Check-Files $Root $Stock $false;'busy verified';return}
$null=New-Item -ItemType Directory -Path $backup
$n=$expected[0]
[IO.File]::Copy("$Root/$n","$backup/$n")
$app.Apply($true)
$app.Apply($true)
Require-Condition ($app.Inspect() -eq $expected.Count) 'install'
Check-Files $Root $Stock $true
foreach($f in $expected){
 Require-Condition ((Get-Hash "$backup/$f") -eq (Get-Hash "$Stock/$f")) "wrong backup hash: $f"
}
[IO.File]::Move("$backup/$n","$backup/$n.keep")
$null=Expect-Rejection {$app.Inspect()}
[IO.File]::WriteAllText("$backup/$n","bad")
$null=Expect-Rejection {$app.Apply($false)}
Check-Files $Root $Stock $true
[IO.File]::Delete("$backup/$n")
[IO.File]::Move("$backup/$n.keep","$backup/$n")
[IO.File]::SetAttributes("$backup/$n",[IO.FileAttributes]::ReadOnly)
try{
 $app.Apply($false)
 Require-Condition (([IO.File]::GetAttributes("$backup/$n") -band [IO.FileAttributes]::ReadOnly) -ne 0) 'original backup attributes changed'
 Require-Condition (!(Get-ChildItem -LiteralPath $backup -Filter '*.tmp' -Force)) 'restore left temporary files'
 "PASS $set read-only backup restore ($n)"
}finally{[IO.File]::SetAttributes("$backup/$n",[IO.FileAttributes]::Normal)}
$app.Apply($false)
Check-Files $Root $Stock $false
if($expected.Count -lt 5){
 $other=($trial.Keys | Where-Object {$_ -notin $expected} | Select-Object -First 1)
 $app.Apply($true)
 [IO.File]::AppendAllText("$Root/$other","changed")
 $otherHash=Get-Hash "$Root/$other"
 $null=Expect-Rejection {$app.CheckOther()}
 $app.Apply($false)
 Require-Condition ((Get-Hash "$Root/$other") -eq $otherHash) 'other option overwritten'
 [IO.File]::Copy("$Stock/$other","$Root/$other",$true)
}
if($expected.Count -gt 1){
 $lock=[IO.File]::Open("$Root/$($expected[-1])","Open","Read","Read")
 try{$null=Expect-Rejection {$app.Apply($true)}}finally{$lock.Dispose()}
 Require-Condition ($app.Inspect() -eq 0) 'rollback'
 Check-Files $Root $Stock $false
 $app.Apply($true)
 [IO.File]::Copy("$backup/$n","$Root/$n",$true)
 Require-Condition ($app.Inspect() -eq ($expected.Count-1)) 'partial install'
 $null=Expect-Rejection {$app.Apply($true)}
 $app.Apply($false)
}
Check-Files $Root $Stock $false
[IO.File]::AppendAllText("$Root/$n","unknown")
$unknownHash=Get-Hash "$Root/$n"
$null=Expect-Rejection {$app.Apply($true)}
Require-Condition ((Get-Hash "$Root/$n") -eq $unknownHash) 'unknown overwritten'
[IO.File]::Copy("$Stock/$n","$Root/$n",$true)

if($UnsupportedProxy){
 [IO.File]::Copy($UnsupportedProxy,"$Root/$proxy",$true)
 $hash='D8B520563A280E2B358A44DD903D6D248EE8A0C54F7F8934A5E6789813F883BF'
 $errorText=Expect-Rejection {$app.Apply($true)}
 foreach($term in @("Unsupported: $proxy","SHA-256: $hash",'Version:', 'MO2 2.5.2 official','USVFS 0.5.7.2-pr99-alpha.9')){
  Require-Condition ($errorText.Contains($term)) "unsupported details missing: $term"
 }
 Require-Condition ((Get-Hash "$Root/$proxy") -eq $hash) 'unsupported proxy overwritten'
 if($Screen){Save-Screen $Root 'error' $errorText}
 [IO.File]::Copy("$Stock/$proxy","$Root/$proxy",$true)
 "PASS $set unsupported ($proxy $hash)"
}elseif($Screen){
 [IO.File]::AppendAllText("$Root/$n","unknown")
 $errorText=Expect-Rejection {$app.Apply($true)}
 Save-Screen $Root 'error' $errorText
 [IO.File]::Copy("$Stock/$n","$Root/$n",$true)
}

if($AlphaStock){
 $upgrade=New-Fixture "$Root-upgrade" $AlphaStock
 $old=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Test4Tool).Path)
 $oldApp=[Activator]::CreateInstance($old.GetType('Boost'),[object[]]@("$upgrade/ModOrganizer.exe"))
 $oldApp.Apply($true)
 Require-Condition ($oldApp.Inspect() -eq 5) 'Test 4 install failed'
 Check-Files $upgrade $AlphaStock $true
 $newApp=[Activator]::CreateInstance($type,[object[]]@("$upgrade/ModOrganizer.exe"))
 Require-Condition ($newApp.Inspect() -eq 5) 'Test 5 did not recognize 5/5'
 $newApp.Apply($false)
 Require-Condition ($newApp.Inspect() -eq 0) 'Test 5 upgrade restore failed'
 Check-Files $upgrade $AlphaStock $false
 'PASS Test 4 alpha.9 to Test 5 (5/5, restored original hashes)'

 $managerBuild=Split-Path -Parent (Split-Path -Parent $asm.Location)
 $mo2Asm=[Reflection.Assembly]::LoadFile("$managerBuild/MO2/BoostManager.exe")
 $usvfsAsm=[Reflection.Assembly]::LoadFile("$managerBuild/USVFS/BoostManager.exe")
 $stale=New-Fixture "$Root-stale" $Stock
 $staleBackup="$stale/$backupName"
 [IO.Directory]::CreateDirectory($staleBackup) | Out-Null
 [IO.File]::Copy("$AlphaStock/$proxy","$staleBackup/$proxy")
 $backupHash=Get-Hash "$staleBackup/$proxy"
 $archive="$staleBackup/$proxy.$($backupHash.Substring(0,12)).previous"
 $mo2App=[Activator]::CreateInstance($mo2Asm.GetType('Boost'),[object[]]@("$stale/ModOrganizer.exe"))
 $mo2App.Apply($true)
 Require-Condition ($mo2App.Inspect() -eq 1) 'MO2 did not apply beside stale USVFS backup'
 Require-Condition ((Get-Hash "$stale/ModOrganizer.exe") -eq $trial['ModOrganizer.exe']) 'wrong MO2 trial'
 Require-Condition ((Get-Hash "$staleBackup/$proxy") -eq $backupHash -and !(Test-Path -LiteralPath $archive)) 'MO2 moved an unselected backup'
 $mo2App.Apply($false)
 Check-Files $stale $Stock $false
 'PASS MO2 applies beside an untouched stale USVFS backup'

 [IO.File]::WriteAllText($archive,'previously archived')
 $occupiedHash=Get-Hash $archive
 $damaged='usvfs_proxy_x86.exe'
 [IO.File]::WriteAllText("$staleBackup/$damaged",'damaged backup')
 $damagedHash=Get-Hash "$staleBackup/$damaged"
 $staleApp=[Activator]::CreateInstance($type,[object[]]@("$stale/ModOrganizer.exe"))
 Require-Condition ($staleApp.Inspect() -eq 0) 'stale names still block inspection'
 $staleApp.Apply($true)
 Check-Files $stale $Stock $true
 Require-Condition ((Get-Hash $archive) -eq $occupiedHash -and (Get-Hash "$($archive)2") -eq $backupHash) 'archive collision did not preserve both files'
 Require-Condition ((Get-Hash "$staleBackup/$damaged.$($damagedHash.Substring(0,12)).previous") -eq $damagedHash) 'damaged backup not preserved'
 $staleApp.Apply($false)
 Check-Files $stale $Stock $false
 'PASS stale alpha.9 and damaged backups archived, name collision preserved, official files restored'

 $switched=New-Fixture "$Root-option-switch" $Stock
 $usvfsApp=[Activator]::CreateInstance($usvfsAsm.GetType('Boost'),[object[]]@("$switched/ModOrganizer.exe"))
 $mo2App=[Activator]::CreateInstance($mo2Asm.GetType('Boost'),[object[]]@("$switched/ModOrganizer.exe"))
 $fullApp=[Activator]::CreateInstance($type,[object[]]@("$switched/ModOrganizer.exe"))
 $usvfsApp.Apply($true)
 Require-Condition ($usvfsApp.Inspect() -eq 4) 'USVFS precondition did not apply'
 $usvfsApp.Apply($false)
 $mo2App.Apply($true)
 $usvfsNames=$trial.Keys | Where-Object {$_ -ne 'ModOrganizer.exe'}
 foreach($f in $usvfsNames){[IO.File]::Copy("$AlphaStock/$f","$switched/$f",$true)}
 Require-Condition ($fullApp.Inspect() -eq 1) 'Full did not recognize active MO2 at 1/5'
 $form=[Activator]::CreateInstance($asm.GetType('Manager'))
 try{
  $null=$form.GetType().GetMethod('SelectPath',$nonPublic).Invoke($form,[object[]]@("$switched/ModOrganizer.exe"))
  $count=$form.GetType().GetField('counter',$nonPublic).GetValue($form).Text
  $notice=$form.GetType().GetField('message',$nonPublic).GetValue($form).Text
  $restore=$form.GetType().GetField('restore',$nonPublic).GetValue($form)
  Require-Condition ($count.StartsWith('1 / 5') -and $restore.Enabled -and ($notice -split "\n").Count -eq 2) 'Full UI did not offer partial recovery with the archive notice'
 }finally{$form.Dispose()}
 if($Screen){Save-Screen $switched 'partial' $notice}
 $fullApp.Apply($false)
 Check-Files $switched $AlphaStock $false
 $fullApp.Apply($true)
 Check-Files $switched $Stock $true
 foreach($f in $usvfsNames){
  $officialHash=Get-Hash "$Stock/$f"
  Require-Condition ((Get-Hash "$switched/$backupName/$f.$($officialHash.Substring(0,12)).previous") -eq $officialHash) "official backup not preserved: $f"
  Require-Condition ((Get-Hash "$switched/$backupName/$f") -eq (Get-Hash "$AlphaStock/$f")) "active alpha.9 backup not saved: $f"
 }
 $fullApp.Apply($false)
 Check-Files $switched $AlphaStock $false
 'PASS USVFS restore -> MO2 apply -> alpha.9 -> Full 1/5 restore, four archives, alpha.9 restore'

 $mixed=New-Fixture "$Root-mixed" $Stock
 foreach($f in @($proxy,'usvfs_x64.dll')){[IO.File]::Copy("$AlphaStock/$f","$mixed/$f",$true)}
 $mixApp=[Activator]::CreateInstance($type,[object[]]@("$mixed/ModOrganizer.exe"))
 $before=@{}
 foreach($f in $trial.Keys){$before[$f]=Get-Hash "$mixed/$f"}
 $mixApp.Apply($true)
 Check-Files $mixed $Stock $true
 $mixApp.Apply($false)
 Require-Condition ($mixApp.Inspect() -eq 0) 'mixed restore status'
 foreach($f in $trial.Keys){Require-Condition ((Get-Hash "$mixed/$f") -eq $before[$f]) "mixed restore hash: $f"}
 'PASS mixed alpha.9 x64 and official x86 originals'
}
Check-Files $Root $Stock $false
"PASS $set $($expected.Count) files"
