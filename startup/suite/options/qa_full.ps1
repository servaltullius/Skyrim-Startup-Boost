param(
 [Parameter(Mandatory)][string]$Tool,
 [Parameter(Mandatory)][string]$Root,
 [Parameter(Mandatory)][string]$Stock,
 [Parameter(Mandatory)][string]$Alpha,
 [Parameter(Mandatory)][string]$Qt,
 [Parameter(Mandatory)][string]$Games,
 [Parameter(Mandatory)][string]$Test7,
 [Parameter(Mandatory)][string]$Earlier,
 [string]$Log,
 [switch]$Screen
)
# Only synthetic, newly created instances. Never run a real MO2 or edit game files.
$ErrorActionPreference='Stop'
if(Test-Path -LiteralPath $Root){throw "existing fixture root: $Root"}
$Root=[IO.Path]::GetFullPath($Root)
$null=[IO.Directory]::CreateDirectory($Root)
Add-Type -AssemblyName System.IO.Compression.FileSystem,PresentationFramework,PresentationCore,WindowsBase
$asm=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Tool).Path)
$names=$asm.GetType('Pins').GetField('Selected').GetValue($null)
$name=$asm.GetType('CoreInstall').GetField('Name').GetRawConstantValue()
$plan=$asm.GetType('SetupPlan')
$trial=$asm.GetType('Pins').GetField('Trial').GetValue($null)['ModOrganizer.exe']
$io=$asm.GetType('SetupIO')
$io.GetField('Korean').SetValue($null,$true)
$utf=New-Object Text.UTF8Encoding($false)
$profile='시험 01'
function Assert-Result($condition,$label){if(!$condition){throw $label}}
function Write-Text($path,$s){[IO.File]::WriteAllText($path,$s,$utf)}
function Read-Text($path){[IO.File]::ReadAllText($path,$utf)}
function Test-Rejected([scriptblock]$action){
 try{$null=& $action}catch{return}
 throw 'unexpected acceptance'
}
function New-Plan {return [Activator]::CreateInstance($plan,[object[]]@($exe,$ini,$profile))}
function Wait-Window([double]$seconds){
 $frame=New-Object Windows.Threading.DispatcherFrame
 $timer=New-Object Windows.Threading.DispatcherTimer
 $timer.Interval=[TimeSpan]::FromSeconds($seconds)
 $timer.Add_Tick({$timer.Stop();$frame.Continue=$false}.GetNewClosure())
 $timer.Start()
 [Windows.Threading.Dispatcher]::PushFrame($frame)
}
function Save-Preview($key,$korean){
 if(!$Screen){return}
 $io.GetField('Korean').SetValue($null,$korean)
 $form=[Activator]::CreateInstance($asm.GetType('SetupWindow'))
 $view=$form.View
 try{
  $view.WindowStartupLocation='Manual'
  $view.Left=-30000
  $view.ShowInTaskbar=$false
  $view.ShowActivated=$false
  $view.Show()
  if($key -ne 'start'){
   $form.SelectPath($exe,$false,$false,$false)
   $watch=[Diagnostics.Stopwatch]::StartNew()
   while($form.Working -and $watch.Elapsed.TotalSeconds -lt 25){Wait-Window .05}
   Assert-Result ($form.Preview -and !$form.Working) 'UI inspection timed out'
   Assert-Result ($form.Preview.Profile -eq $profile) 'UI profile mismatch'
  }
  Wait-Window .6
  $buttons=@('Browse','UndoCore','UndoShared','Details','Refresh','Go' | Where-Object {$view.FindName($_).IsVisible})
  "$key '"+$view.FindName('Headline').Text+"' buttons "+($buttons -join ', ')+' primary '+$view.FindName('Go').Content
  if($key -eq 'ready'){Assert-Result ($view.FindName('Go').Content -eq '설치' -and $view.FindName('Shared').IsChecked -and $buttons -notcontains 'UndoCore') 'wrong install action'}
  if($key -eq 'recommended'){Assert-Result ($view.FindName('Shared').IsChecked -and $view.FindName('Organizer').IsVisible -and !$view.FindName('Organizer').IsChecked) 'wrong recommendation'}
  if($key -eq 'applied'){Assert-Result ($buttons -contains 'UndoCore' -and $buttons -contains 'UndoShared' -and $view.FindName('Go').Content -eq '다시 확인') 'wrong restore action'}
  if($key -eq 'damaged'){Assert-Result ($buttons -notcontains 'UndoShared' -and $view.FindName('Go').Content -eq '다시 확인') 'damaged backup offered'}
  $page=[Windows.Media.VisualTreeHelper]::GetChild($view,0)
  $image=New-Object Windows.Media.Imaging.RenderTargetBitmap([int]$page.ActualWidth,[int]$page.ActualHeight,96,96,[Windows.Media.PixelFormats]::Pbgra32)
  $image.Render($page)
  $png=New-Object Windows.Media.Imaging.PngBitmapEncoder
  $png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($image))
  $file=[IO.File]::Create("$Root/$key.png")
  try{$png.Save($file)}finally{$file.Dispose()}
 }finally{$view.Close();$io.GetField('Korean').SetValue($null,$true)}
}
# Check the same version filter used when inspecting an installed core.
$inspect=$plan.GetMethod('InspectLog',[Reflection.BindingFlags]'NonPublic,Static')
$tag=$asm.GetType('Pins').GetField('Release').GetRawConstantValue().Split(' ')[0].Replace('.','-')
$sample="$Root\version.log"
foreach($build in @($tag,'1-2-3-15',($tag+'0'))){
 $buf=[Text.StringBuilder]::new()
 Write-Text $sample ("[I] ActiveStartupSuite v$build"+[Environment]::NewLine+
   "[I] SUITE_INIT1 disabled=0 pid=2"+[Environment]::NewLine+
   "[I] SUITE_COMPAT feature=KID route=plugin_filter image=10000000-00100000 state=active reason=applied checked=1 used=2 different=0"+[Environment]::NewLine+
   "[I] SUITE_MENU1 pid=2")
 $status=$inspect.Invoke($null,[object[]]@($sample,[datetime]::MinValue,$buf,$false,'1.6.1170'))
 Assert-Result ($status.Contains('모드 전용 1 ') -eq ($build -eq $tag)) "log version $build $status"
 # Without an installed core the last launch may come from any earlier release.
 $status=$inspect.Invoke($null,[object[]]@($sample,[datetime]::MinValue,[Text.StringBuilder]::new(),$false,$null))
 Assert-Result ($status.Contains('모드 전용 1 ') -eq ($build -ne ($tag+'0'))) "earlier log version $build $status"
}
foreach($reason in 'runtime','memory','worker','unready','unsupported'){
 $buf=[Text.StringBuilder]::new()
 Write-Text $sample ("[I] ActiveStartupSuite v$tag"+[Environment]::NewLine+
   "[I] SUITE_INIT1 disabled=0 pid=2"+[Environment]::NewLine+
   "[I] SUITE_COMPAT feature=PhotoMode route=wic_icons image=10000000-00100000 state=native reason=$reason checked=0 used=0 different=0"+[Environment]::NewLine+
   "[I] SUITE_MENU1 pid=2")
 $status=$inspect.Invoke($null,[object[]]@($sample,[datetime]::MinValue,$buf,$false,'1.6.1170'))
 Assert-Result ($status.Contains('모드 전용 0 ') -and !$status.Contains('연결 실패') -and $buf.ToString().Contains($reason)) "cause $reason $status"
}
'PASS current and stale core versions, KID filter evidence, five native reasons'
"Previous package "+[IO.Path]::GetFileName($Test7)+" "+(Get-FileHash -LiteralPath $Test7).Hash
# Modpacks put their own icon on the programs. The 1.7.104 instance uses such an MO2 throughout.
Add-Type -Namespace Qa -Name Resources -MemberDefinition @'
[DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr BeginUpdateResourceW(string file,bool clear);
[DllImport("kernel32",SetLastError=true)] static extern bool UpdateResourceW(IntPtr update,IntPtr type,IntPtr name,ushort language,byte[] data,int size);
[DllImport("kernel32",SetLastError=true)] static extern bool EndUpdateResourceW(IntPtr update,bool discard);
[DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr LoadLibraryExW(string file,IntPtr reserved,uint flags);
[DllImport("kernel32")] public static extern bool FreeLibrary(IntPtr module);
public static IntPtr Map(string file) { return LoadLibraryExW(file,IntPtr.Zero,0x20); } // A mapped program can be renamed but not deleted.
public static void AddIcon(string file,byte[] image) {
 IntPtr update=BeginUpdateResourceW(file,false);
 if(update==IntPtr.Zero || !UpdateResourceW(update,(IntPtr)3,(IntPtr)900,1033,image,image.Length) || !EndUpdateResourceW(update,false))
  throw new System.ComponentModel.Win32Exception();
}
'@
$iconic="$Root\iconic"
$null=[IO.Directory]::CreateDirectory($iconic)
foreach($n in $names){[IO.File]::Copy("$Alpha\$n","$iconic\$n")}
[Qa.Resources]::AddIcon("$iconic\ModOrganizer.exe",(New-Object byte[] 250000))
Save-Preview 'start' $true
foreach($key in 'prev','se','ae'){
 $dir="$Root\$key"
 $exe="$dir\ModOrganizer.exe";$ini="$dir\ModOrganizer.ini"
 $list="$dir\profiles\$profile\modlist.txt";$other="$dir\profiles\second\modlist.txt"
 $journal="$dir\profiles\$profile\SkyrimStartupBoost-1240.restore"
 $folder="$dir\mods\$name"
 foreach($path in 'mods','profiles\second',"profiles\$profile",'overwrite','dlls'){
  $null=[IO.Directory]::CreateDirectory("$dir\$path")
 }
 $source=if($key -eq 'ae'){$iconic}else{$Stock}
 foreach($n in $names){[IO.File]::Copy("$source\$n","$dir\$n")}
 [IO.File]::Copy($Qt,"$dir\dlls\Qt6Core.dll")
 $game=[IO.Path]::GetFullPath("$Games\$key").Replace('\','\\')
 $data="[General]~gameName=Skyrim Special Edition~gamePath=@ByteArray($game)~selected_profile=@ByteArray(\xec\x8b\x9c\xed\x97\x98 01)~[Settings]~mod_directory=%BASE_DIR%/mods~"
 Write-Text $ini ($data.Replace('~',[Environment]::NewLine))
 $old="# Mod Organizer~+Other~*DLC: Dawnguard~-Disabled"
 if($key -eq 'prev' -or $key -eq 'ae'){
  [IO.Compression.ZipFile]::ExtractToDirectory($Test7,"$dir\mods\Old")
  $old=[char]0xfeff+$old.Replace('+Other','+Other~+Old')
 }
 $old=$old.Replace('~',[Environment]::NewLine)
 Write-Text $list $old;Write-Text $other '# other'
 $original=(Get-FileHash -LiteralPath $list).Hash
 $p=New-Plan
 Assert-Result ($p.CanStart($true)) ("not ready "+$p.CoreError+" "+$p.OptionError+" "+$p.Busy)
 if($key -eq 'prev'){
  Save-Preview 'ready' $true
  $iniText=Read-Text $ini
  Write-Text $ini ($iniText.Replace('mod_directory=%BASE_DIR%/mods','mod_directory=%BASE_DIR%/missing'))
  Assert-Result (!(New-Plan).CanStart($true)) 'redirected directory ignored'
  Write-Text $ini $iniText
  Write-Text $list ($old+'X')
  Test-Rejected {$p.Execute('install',$true)}
  Assert-Result (!(Test-Path $folder) -and !(Test-Path $journal)) 'preview drift'
  Write-Text $list $old
  $lock=[IO.File]::Open("$dir\usvfs_x86.dll",'Open','Read','Read')
  try{Test-Rejected {$p.Execute('install',$true)}}finally{$lock.Dispose()}
  Assert-Result (!(Test-Path $folder) -and !(Test-Path $journal) -and (Read-Text $list) -ceq $old) 'option rollback'
  Assert-Result ((New-Plan).OfferOptions) 'option rollback incomplete'
  $p=New-Plan
 }
 if($key -eq 'ae'){
  Assert-Result $p.RecommendStock '1.7.104 should retain stock MO2 by default'
  Assert-Result $p.OwnIcon 'changed icon not recognized'
  Save-Preview 'recommended' $true
  $null=$p.Execute('install',$true)
  $p=New-Plan
  Assert-Result ($p.Core.Active -and $p.Core.Undo -and $p.KeptOrganizer -and !$p.Mo -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.OptionError -and !$p.OfferUpdate) 'recommended installation'
  Assert-Result ((Get-FileHash $exe).Hash -eq (Get-FileHash "$source\ModOrganizer.exe").Hash) 'changed MO2'
  Save-Preview 'retained' $true
  # MO2 itself was not replaced here. A new icon on it must not look like a damaged install.
  $kept=[IO.File]::ReadAllBytes($exe)
  [Qa.Resources]::AddIcon($exe,(New-Object byte[] 40000))
  $newIcon=(Get-FileHash $exe).Hash
  $p=New-Plan
  Assert-Result ($p.KeptOrganizer -and !$p.OptionError -and !$p.Mo -and $p.Us -eq 4 -and $p.UndoOptions) "icon on the retained MO2: $($p.OptionError)"
  $null=$p.Execute('restore-options',$false)
  $p=New-Plan
  Assert-Result ($p.OfferOptions -and (Get-FileHash $exe).Hash -eq $newIcon -and !(Test-Path "$dir\SkyrimStartupBoost.backup-v1\usvfs-only.restore")) 'undo with a new icon on the retained MO2'
  $null=$p.Execute('install',$true)
  $broken=[byte[]]$kept.Clone();$broken[0x1000]=$broken[0x1000] -bxor 1
  [IO.File]::WriteAllBytes($exe,$broken)
  $p=New-Plan
  Assert-Result ($p.OptionError -and !$p.KeptOrganizer) 'changed code in the retained MO2 accepted'
  [IO.File]::WriteAllBytes($exe,$kept)
  $mark="$dir\SkyrimStartupBoost.backup-v1\usvfs-only.restore"
  $saved=Read-Text $mark
  Write-Text $mark ($saved+'!')
  $bad=New-Plan
  Assert-Result ($bad.OptionError -and !$bad.KeptOrganizer) 'corrupt selection record accepted'
  Test-Rejected {$p.Execute('restore-options',$false)}
  $null=$bad.Execute('restore-options',$false)
  $archived=@(Get-ChildItem "$mark.*.previous")
  Assert-Result ($archived.Count -eq 1 -and (Read-Text $archived[0].FullName) -ceq ($saved+'!')) 'damaged record not preserved'
  $null=(New-Plan).Execute('install',$true)
  $null=(New-Plan).Execute('restore-options',$false)
  Assert-Result (!(Test-Path $mark) -and (New-Plan).OfferOptions) 'restore did not clear the selection record'
  $null=(New-Plan).Execute('restore-core',$false)
  $p=New-Plan
  $null=$p.Execute('install-all',$true)
 }else{
  Test-Rejected {$p.Execute('install-all',$true)}
  $null=$p.Execute('install',$true)
 }
 $p=New-Plan
 Assert-Result ($p.Core.Active -and $p.Core.Exact -and $p.Core.Undo -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.CanStart($true)) 'full install'
 Assert-Result ((Read-Text $other) -eq '# other') 'other profile modified'
 Test-Rejected {$p.Execute('install',$true)}
 if($key -eq 'ae'){
  # An update of all five files must not end in the recommended four.
  [IO.File]::Copy($Earlier,$exe,$true)
  $p=New-Plan
  Assert-Result ($p.RecommendStock -and $p.OfferUpdate -and $p.CanStart($true)) 'no update on 1.7.104'
  Save-Preview 'update' $true
  Save-Preview 'updateenglish' $false
  $null=$p.Execute('install',$true)
  $p=New-Plan
  Assert-Result ((Get-FileHash $exe).Hash -eq $trial -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.OptionError -and !$p.OfferUpdate) 'update on 1.7.104'
  $null=$p.Execute('restore-core',$false)
  $p=New-Plan
  Assert-Result ($p.CanStart($false) -and !$p.CanStart($true) -and $p.UndoOptions) 'existing 5/5 not recognized'
  $null=$p.Execute('install',$false)
  $p=New-Plan
  Assert-Result ($p.Core.Active -and $p.UndoOptions -and $p.Mo -eq 1 -and $p.Us -eq 4 -and (Read-Text $list).Contains('-Old')) 'existing options changed'
  $activeHash=(Get-FileHash $list).Hash
  $recordHash=(Get-FileHash $journal).Hash
  $null=$p.Execute('restore-options',$false)
  $p=New-Plan
  Assert-Result ($p.Core.Active -and $p.CanStart($true) -and !$p.Mo -and !$p.Us) 'active core not retained'
  $null=$p.Execute('install',$true)
  $p=New-Plan
  Assert-Result ($p.KeptOrganizer -and !$p.Mo -and $p.Us -eq 4 -and $p.Core.Active -and $p.UndoOptions -and !$p.OptionError) 'switch from Refresh to stock failed'
  Assert-Result ((Get-FileHash $journal).Hash -eq $recordHash -and (Get-FileHash $list).Hash -eq $activeHash -and
   (Get-FileHash $exe).Hash -eq (Get-FileHash "$source\ModOrganizer.exe").Hash) 'switch changed core or MO2'
  'PASS upgrade retaining 5/5, restore shared only and apply USVFS 4/4 with an active core'
 }
 if($key -eq 'prev'){
  Assert-Result ((Read-Text $list).Contains('-Old')) 'previous still enabled'
  Save-Preview 'applied' $true
  Save-Preview 'english' $false
  $backup="$dir\SkyrimStartupBoost.backup-v1\usvfs_x64.dll"
  $bytes=[IO.File]::ReadAllBytes($backup)
  Write-Text $backup 'bad'
  $bad=New-Plan
  Assert-Result (!$bad.UndoOptions -and $bad.OptionError) 'backup not blocked'
  Test-Rejected {$bad.Execute('restore-options',$false)}
  Save-Preview 'damaged' $true
  [IO.File]::WriteAllBytes($backup,$bytes)
  $receipt=Read-Text $journal
  Write-Text $journal ($receipt+'!')
  $bad=New-Plan
  Assert-Result (!$bad.Core -and $bad.CoreError) 'corrupt journal not blocked'
  Test-Rejected {$bad.Execute('restore-core',$false)}
  Write-Text $journal $receipt
  # A copied/renamed profile gets its own recovery, without taking ownership of shared files.
  $activeHash=(Get-FileHash $list).Hash
  $copy="$dir\profiles\복제"
  $null=[IO.Directory]::CreateDirectory($copy)
  [IO.File]::Copy($list,"$copy\modlist.txt")
  [IO.File]::Copy($journal,"$copy\SkyrimStartupBoost-1240.restore")
  $cloned=[Activator]::CreateInstance($plan,[object[]]@($exe,$ini,'복제'))
  Assert-Result ($cloned.Core.Relocated -and $cloned.Core.Active) 'copied record'
  $null=$cloned.Execute('restore-core',$false)
  Assert-Result ((Get-FileHash "$copy\modlist.txt").Hash -eq $original -and
   (Get-FileHash $list).Hash -eq $activeHash -and (Test-Path $folder)) 'clone rollback changed original'
 }
 $null=(New-Plan).Execute('restore-options',$false)
 foreach($n in $names){
  Assert-Result ((Get-FileHash "$source\$n").Hash -eq (Get-FileHash "$dir\$n").Hash) "restore $n"
 }
 $null=(New-Plan).Execute('restore-core',$false)
 Assert-Result (!(Test-Path $folder) -and !(Test-Path $journal) -and (Get-FileHash -LiteralPath $list).Hash -eq $original) 'exact restore'
 "PASS $key full install, activation, idempotence, byte-exact profile and 5 options restored"
 if($key -eq 'prev'){
  Write-Text "$dir\mods\Old\other.esp" 'other'
  Assert-Result (!(New-Plan).CanStart($false)) 'multi-purpose previous mod accepted'
  [IO.File]::Move("$dir\mods\Old\other.esp","$dir\other.esp")
  $null=(New-Plan).Execute('install',$false)
  $cfg="$folder\SKSE\Plugins\ActiveStartupSuite.ini"
  $savedCfg=[IO.File]::ReadAllBytes($cfg)
  Write-Text $cfg 'custom'
  $modified=New-Plan
  Assert-Result ($modified.Core.Undo -and $modified.Core.Changed -and !$modified.Core.Active) 'modified release not protected'
  Save-Preview 'modified' $true
  $null=$modified.Execute('restore-core',$false)
  Assert-Result ((Read-Text $cfg) -eq 'custom' -and (Get-FileHash $list).Hash -eq $original) 'custom files damaged'
  [IO.File]::WriteAllBytes($cfg,$savedCfg)
  $null=(New-Plan).Execute('install',$false)
  [IO.File]::Move("$dir\mods\Old\SKSE\Plugins\ActiveStartupSuite.dll","$dir\old.dll")
  $unavailable=New-Plan
  Assert-Result ($unavailable.Core.SkipPrevious) 'missing predecessor detected'
  $null=$unavailable.Execute('restore-core',$false)
  Assert-Result (!(Test-Path $journal) -and (Read-Text $list).Contains('-Old')) 'missing old file was enabled'
  [IO.File]::Move("$dir\old.dll","$dir\mods\Old\SKSE\Plugins\ActiveStartupSuite.dll")
  Write-Text $list $old
  $null=(New-Plan).Execute('install',$false)
  Write-Text $list ($old.Replace('+Old','-Old'))
  $null=(New-Plan).Execute('restore-core',$false)
  Assert-Result (!(Test-Path $journal) -and (Test-Path $folder) -and (New-Plan).Core.CanInstall) 'missing entry blocks reinstall'
  Write-Text $list $old
  'PASS copied profile, custom configuration, removed previous DLL and missing entry recovery'
  $null=(New-Plan).Execute('install',$false)
  Write-Text $list ((Read-Text $list).Replace('-Disabled','+Disabled'))
  Write-Text $other "+$name"
  $null=(New-Plan).Execute('restore-core',$false)
  Assert-Result ((Read-Text $list) -ceq $old.Replace('-Disabled','+Disabled') -and (Test-Path $folder)) 'shared folder or unrelated edits lost'
  Write-Text "$dir\overwrite\marker" 'x'
  $null=[IO.Directory]::CreateDirectory("$dir\overwrite\SKSE\Plugins")
  Write-Text "$dir\overwrite\SKSE\Plugins\ActiveStartupSuite.ini" 'x'
  Assert-Result (!(New-Plan).CanStart($true)) 'split ini accepted'
  'PASS old version switch, changed order, shared folder, conflicts, stale preview, rollback and damaged records'
 }elseif($key -eq 'se'){
  [IO.File]::Move("$dir\usvfs_x64.dll","$dir\keep.dll")
  Write-Text "$dir\usvfs_x64.dll" 'unknown'
  $p=New-Plan
  Assert-Result ($p.CanStart($false) -and !$p.CanStart($true)) 'unsupported option isolation'
  Save-Preview 'partial' $true
  $null=$p.Execute('install',$false)
  Assert-Result ((Read-Text "$dir\usvfs_x64.dll") -ceq 'unknown') 'unknown was replaced'
  $null=(New-Plan).Execute('restore-core',$false)
  $manual="$dir\mods\Manual RC17"
  $stream=$asm.GetManifestResourceStream('Core.zip')
  $manualZip=New-Object IO.Compression.ZipArchive($stream)
  try{[IO.Compression.ZipFileExtensions]::ExtractToDirectory($manualZip,$manual)}
  finally{$manualZip.Dispose();$stream.Dispose()}
  Write-Text $list ("+Manual RC17"+[Environment]::NewLine+$old)
  $p=New-Plan
  Assert-Result ($p.Core.Active -and !$p.Core.Undo -and !$p.CanStart($false)) 'manual RC 17 duplicate'
  Write-Text $list $old
  Write-Text $ini ((Read-Text $ini).Replace('gamePath=@ByteArray(','gamePath=@ByteArray(Z:/missing/'))
  Assert-Result (!(New-Plan).CanStart($false)) 'missing game'
  'PASS unsupported shared file, core only, manual RC17 and missing game'
 }
}
# The reported modpack keeps MO2, the game and the mods in three places. Its loader has another icon too.
$dir="$Root\pack\MO2";$files="$Root\pack\File Mod";$game="$Root\pack\STOCK GAME\Skyrim Special Edition"
$exe="$dir\ModOrganizer.exe";$ini="$dir\ModOrganizer.ini";$list="$files\profiles\$profile\modlist.txt"
foreach($path in "$dir\dlls","$game\Data","$files\profiles\$profile","$files\overwrite","$files\mods\SKSE\Scripts","$files\mods\SKSE\SKSE\Plugins","$files\mods\Rooted\Root"){
 $null=[IO.Directory]::CreateDirectory($path)
}
foreach($n in $names){[IO.File]::Copy("$iconic\$n","$dir\$n")}
# Only the two DLLs were updated, to alpha.5. The proxies are still the ones of MO2 2.5.2.
$releases=Split-Path $Alpha
foreach($n in $names -like 'usvfs_*'){[IO.File]::Copy("$(if($n -like '*.dll'){"$releases\usvfs-alpha.5"}else{$Stock})\$n","$dir\$n",$true)}
[IO.File]::Copy($Qt,"$dir\dlls\Qt6Core.dll")
foreach($n in 'SkyrimSE.exe','skse64_1_5_97.dll','skse64_loader.exe'){[IO.File]::Copy("$Games\se\$n","$game\$n")}
[IO.File]::Copy("$Games\se\Data\SKSE\Plugins\version-1-5-97-0.bin","$files\mods\SKSE\SKSE\Plugins\version-1-5-97-0.bin")
Write-Text "$files\mods\SKSE\Scripts\SKSE.pex" 'x'
Write-Text $list "+Rooted$([Environment]::NewLine)+SKSE$([Environment]::NewLine)"
Write-Text $ini ("[General]~gameName=Skyrim Special Edition~gamePath=@ByteArray($($game.Replace('\','\\')))~[Settings]~base_directory=$($files.Replace('\','/'))~".Replace('~',[Environment]::NewLine))
$loader="$game\skse64_loader.exe"
[Qa.Resources]::AddIcon($loader,(New-Object byte[] 20000))
$before=@{};foreach($n in $names){$before[$n]=(Get-FileHash "$dir\$n").Hash}
$originalList=(Get-FileHash $list).Hash
Assert-Result ($before['ModOrganizer.exe'] -ne (Get-FileHash "$Alpha\ModOrganizer.exe").Hash -and (Get-FileHash $loader).Hash -ne (Get-FileHash "$Games\se\skse64_loader.exe").Hash) 'icons not changed'
$p=New-Plan
Assert-Result ($p.CanStart($true) -and $p.OwnIcon) ("changed icon rejected "+$p.CoreError+" "+$p.OptionError+" "+$p.Busy)
Assert-Result ($p.Facts.Contains('usvfs_x64.dll    USVFS 0.5.7.2-pr99-alpha.5    ') -and $p.Facts.Contains('usvfs_proxy_x64.exe    MO2 2.5.2 official    ')) 'the copied record lacks a USVFS release'
foreach($known in $before['ModOrganizer.exe'],(Get-FileHash $loader).Hash){Assert-Result $p.Facts.Contains($known) 'the copied record lacks a program'}
Assert-Result $p.Facts.Contains("skse64_loader.exe    SKSE 2.0.20 (공식 파일과 다름)") 'the copied record guesses why the loader differs'
Assert-Result (!$p.Facts.Contains($Root) -and !$p.Facts.Contains($profile)) 'the copied record names a path'
Save-Preview 'pack' $true
$null=$p.Execute('install',$true)
$p=New-Plan
Assert-Result ($p.Core.Active -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.OptionError) 'pack installation'
# A reported user put the icon back after the install, on the new MO2 or by copying the old one over it.
$boosted=[IO.File]::ReadAllBytes($exe)
$broken=[byte[]]$boosted.Clone();$broken[0x1000]=$broken[0x1000] -bxor 1
[IO.File]::WriteAllBytes($exe,$broken)
$p=New-Plan
Assert-Result ($p.OptionError -and !$p.Mo -and $p.FileIssues[0]) 'changed boosted MO2 code accepted'
[IO.File]::Copy("$iconic\ModOrganizer.exe",$exe,$true)
$p=New-Plan
Assert-Result ($p.OptionError -and !$p.Mo -and $p.Us -eq 4 -and $p.UndoOptions) 'old MO2 over the boosted one'
[IO.File]::WriteAllBytes($exe,$boosted)
[Qa.Resources]::AddIcon($exe,(New-Object byte[] 30000))
$known=(Get-FileHash $exe).Hash
$p=New-Plan
Assert-Result ($p.Core.Active -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and $p.OwnIcon -and !$p.OptionError) "icon on the boosted MO2: $($p.OptionError)"
Assert-Result $p.Facts.Contains("ModOrganizer.exe    적용 (아이콘 등 변경)    $known") 'the copied record hides the changed icon'
Save-Preview 'newicon' $true
$null=$p.Execute('restore-options',$false);$null=(New-Plan).Execute('restore-core',$false)
foreach($n in $names){Assert-Result ((Get-FileHash "$dir\$n").Hash -eq $before[$n]) "pack restore $n"}
Assert-Result ((Get-FileHash $list).Hash -eq $originalList -and (New-Plan).CanStart($true)) 'pack restore'
'PASS separate folders and changed icons, full install, icon changed again, own icon restored byte for byte'
# ModOrganizer.exe of an earlier release. Only that file may change, and the backup still holds the original.
function Get-Rest{(@(Get-ChildItem -LiteralPath $dir,$files -Recurse -File | Where-Object {$_.FullName -ne $exe} | Sort-Object FullName | ForEach-Object {$_.FullName+' '+(Get-FileHash -LiteralPath $_.FullName).Hash})) -join "`n"}
function Set-Older([int]$icon){[IO.File]::Copy($Earlier,$exe,$true);if($icon){[Qa.Resources]::AddIcon($exe,(New-Object byte[] $icon))}}
$older=(Get-FileHash $Earlier).Hash
$null=(New-Plan).Execute('install',$true)
Assert-Result ((Get-FileHash $exe).Hash -eq $trial -and $older -ne $trial) 'the earlier file is the new one'
$rest=Get-Rest
foreach($icon in 0,30000){
 Set-Older $icon
 $old=(Get-FileHash $exe).Hash
 $p=New-Plan
 Assert-Result ($p.Core.Active -and $p.OfferUpdate -and !$p.OfferOptions -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.OptionError -and $p.CanStart($true) -and !$p.CanStart($false)) "earlier MO2 ($icon): $($p.OptionError)"
 Assert-Result $p.Facts.Contains("ModOrganizer.exe    적용 (이전판)$(if($icon){' (아이콘 등 변경)'})    $old") 'the copied record hides the earlier MO2'
 # A file that cannot be replaced leaves everything as it was.
 $lock=[IO.File]::Open($exe,'Open','Read','Read')
 try{Test-Rejected {$p.Execute('install',$true)}}finally{$lock.Dispose()}
 Assert-Result ((Get-FileHash $exe).Hash -eq $old -and (Get-Rest) -ceq $rest) 'a failed update left something behind'
 $null=(New-Plan).Execute('install',$true)
 $p=New-Plan
 Assert-Result ((Get-FileHash $exe).Hash -eq $trial -and (Get-Rest) -ceq $rest -and $p.Mo -eq 1 -and !$p.OfferUpdate -and !$p.CanStart($true) -and !$p.OptionError) "update of the earlier MO2 ($icon)"
}
# Together with the core. A failure takes the core back out as well.
$null=(New-Plan).Execute('restore-core',$false)
Set-Older 0
$p=New-Plan
Assert-Result ($p.Core.CanInstall -and $p.OfferUpdate -and $p.CanStart($true) -and $p.CanStart($false)) 'core and update together'
$lock=[IO.File]::Open($exe,'Open','Read','Read')
try{Test-Rejected {$p.Execute('install',$true)}}finally{$lock.Dispose()}
$p=New-Plan
Assert-Result ($p.Core.CanInstall -and $p.OfferUpdate -and (Get-FileHash $exe).Hash -eq $older) 'a failed update left the core'
$null=$p.Execute('install',$false)
$p=New-Plan
Assert-Result ($p.Core.Active -and $p.OfferUpdate -and (Get-FileHash $exe).Hash -eq $older) 'the core alone changed MO2'
$null=$p.Execute('restore-core',$false)
# Windows may not delete the old file while another program reads it. The update is complete all the same.
$map=[Qa.Resources]::Map($exe);Assert-Result ($map -ne [IntPtr]::Zero) 'the old MO2 cannot be mapped'
try{$null=(New-Plan).Execute('install',$true)}finally{$null=[Qa.Resources]::FreeLibrary($map)}
Assert-Result ((New-Plan).Core.Active -and (Get-FileHash $exe).Hash -eq $trial) 'core and update'
$left=@(Get-ChildItem "$dir\SkyrimStartupBoost.backup-v1" -Filter *.tmp)
Assert-Result ($left.Count -eq 1 -and (Get-FileHash $left[0].FullName).Hash -eq $older) 'the old MO2 that was in use'
[IO.File]::Delete($left[0].FullName)
# What is not a complete install of an earlier release is not offered an update.
Set-Older 0
$bytes=[IO.File]::ReadAllBytes($exe);$bytes[0x1000]=$bytes[0x1000] -bxor 1;[IO.File]::WriteAllBytes($exe,$bytes)
$p=New-Plan
Assert-Result ($p.OptionError -and !$p.OfferUpdate) 'changed code in the earlier MO2 accepted'
Set-Older 0
$one="$dir\usvfs_x86.dll";$bytes=[IO.File]::ReadAllBytes($one)
[IO.File]::Copy("$dir\SkyrimStartupBoost.backup-v1\usvfs_x86.dll",$one,$true)
$p=New-Plan
Assert-Result ($p.OptionError -and !$p.OfferUpdate -and !$p.CanStart($true)) 'update of a partial install'
[IO.File]::WriteAllBytes($one,$bytes)
$save="$dir\SkyrimStartupBoost.backup-v1\ModOrganizer.exe";$bytes=[IO.File]::ReadAllBytes($save)
foreach($damage in 'missing','changed'){
 if($damage -eq 'missing'){[IO.File]::Delete($save)}else{Write-Text $save 'bad'}
 $p=New-Plan
 Assert-Result ($p.BackupProblem -and !$p.OfferUpdate -and !$p.UndoOptions -and !$p.CanStart($true)) "update without the original ($damage)"
 Test-Rejected {$p.Execute('install',$true)}
 Assert-Result ((Get-FileHash $exe).Hash -eq $older) 'updated without the original'
}
# A damaged original is not one with another icon. An update or an undo would leave an MO2 that does not start.
$pe=[BitConverter]::ToInt32($bytes,60)
foreach($at in 0,($pe+22),($pe+24),($pe+51),($pe+92),($pe+145),($pe+177)){ # MZ, kind, magic, address in memory, subsystem, imports, relocations
 $bad=[byte[]]$bytes.Clone();$bad[$at]=$bad[$at] -bxor 0x21;[IO.File]::WriteAllBytes($save,$bad)
 $p=New-Plan
 Assert-Result ($p.BackupProblem -and !$p.OfferUpdate -and !$p.UndoOptions -and !$p.CanStart($true)) "damaged header of the original accepted at $at"
 Test-Rejected {$p.Execute('install',$true)};Test-Rejected {$p.Execute('restore-options',$false)}
 Assert-Result ((Get-FileHash $exe).Hash -eq $older) "changed MO2 beside a damaged original at $at"
}
[IO.File]::WriteAllBytes($save,$bytes)
# Only the file that was checked may be replaced, and only our own file may be deleted. Another program may write there at any time.
$private=[Reflection.BindingFlags]'NonPublic,Instance';$boost=[Activator]::CreateInstance($asm.GetType('Boost'),[object[]]@($exe))
$update=$asm.GetType('Boost').GetMethod('Update',$private);$putBack=$asm.GetType('Boost').GetMethod('PutBack',$private)
$old="$dir\SkyrimStartupBoost.backup-v1\putback.tmp"
function Get-Aside{@(Get-ChildItem "$dir\SkyrimStartupBoost.backup-v1" -Filter ModOrganizer.exe.*.previous)}
function Invoke-PutBack{$null=$putBack.Invoke($boost,[object[]]@('ModOrganizer.exe',$old,$trial))}
$kept=(Get-Aside).Count
Write-Text $exe 'other';Test-Rejected {$update.Invoke($boost,[object[]]@('ModOrganizer.exe'))}
Assert-Result ((Read-Text $exe) -eq 'other') 'an unknown file was replaced'
Set-Older 0;Invoke-PutBack;Assert-Result ((Get-FileHash $exe).Hash -eq $older) 'nothing to put back'
[IO.File]::WriteAllBytes($exe,$boosted);[IO.File]::Copy($Earlier,$old);Invoke-PutBack
Assert-Result ((Get-FileHash $exe).Hash -eq $older -and !(Test-Path $old) -and (Get-Aside).Count -eq $kept) 'put back over the new file'
[IO.File]::Delete($exe);[IO.File]::Copy($Earlier,$old);Invoke-PutBack
Assert-Result ((Get-FileHash $exe).Hash -eq $older -and !(Test-Path $old) -and (Get-Aside).Count -eq $kept) 'put back to an empty place'
Write-Text $exe 'other';[IO.File]::Copy($Earlier,$old);Invoke-PutBack
$aside=@(Get-Aside | Where-Object {(Read-Text $_.FullName) -eq 'other'})
Assert-Result ((Get-FileHash $exe).Hash -eq $older -and !(Test-Path $old) -and $aside.Count -eq 1) 'put back over an unknown file'
[IO.File]::Delete($aside[0].FullName)
# An undo goes from the earlier release straight to the original.
Assert-Result ((New-Plan).OfferUpdate) 'earlier MO2 before the undo'
$null=(New-Plan).Execute('restore-options',$false);$null=(New-Plan).Execute('restore-core',$false)
foreach($n in $names){Assert-Result ((Get-FileHash "$dir\$n").Hash -eq $before[$n]) "undo of an earlier release $n"}
Assert-Result ((Get-FileHash $list).Hash -eq $originalList -and !(Get-ChildItem "$dir\SkyrimStartupBoost.backup-v1" -Filter *.tmp)) 'undo of an earlier release'
'PASS update of an earlier MO2 alone and with the core, own icon, failures, partial and damaged installs, undo'
# Everything except the icon still has to match.
$bytes=[IO.File]::ReadAllBytes($exe)
foreach($at in 0x1000,([int]($bytes.Length*0.5))){
 $edited=[byte[]]$bytes.Clone();$edited[$at]=$edited[$at] -bxor 1
 [IO.File]::WriteAllBytes($exe,$edited)
 $p=New-Plan
 Assert-Result (!$p.CanStart($true) -and $p.CanStart($false) -and $p.FileIssues[0]) "changed MO2 code accepted at $at"
 Assert-Result $p.Facts.Contains("ModOrganizer.exe    미지원 (2.5.2)    $((Get-FileHash $exe).Hash)") 'the copied record lacks the version of an unknown MO2'
}
Save-Preview 'othermo2' $true
# A version field that holds only spaces counts as no version.
$at=[Text.Encoding]::Unicode.GetString($edited).IndexOf('FileVersion');$at=[Text.Encoding]::Unicode.GetString($edited).IndexOf('2.5.2',$at)
foreach($i in 0..4){$edited[2*($at+$i)]=32}
[IO.File]::WriteAllBytes($exe,$edited)
Assert-Result (New-Plan).Facts.Contains('ModOrganizer.exe    미지원 (버전 정보 없음)') 'a blank version is shown as it is'
foreach($damaged in [byte[]]$bytes[0..99],[byte[]]$bytes[0..999999],[byte[]]@()){
 [IO.File]::WriteAllBytes($exe,$damaged)
 $p=New-Plan
 Assert-Result (!$p.CanStart($true) -and $p.Facts.Contains('ModOrganizer.exe    미지원 (버전 정보 없음)')) "incomplete MO2: $($p.Facts)"
}
[IO.File]::WriteAllBytes($exe,$bytes)
# A missing file and a wrong file need different answers, in the game folder and in a Root folder.
[IO.File]::Move($loader,"$Root\pack\own-loader.exe")
$p=New-Plan
Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains('skse64_loader.exe') -and $p.CoreError.Contains('없습니다') -and $p.Facts.Contains('없음')) "missing loader: $($p.CoreError)"
[IO.File]::Copy("$Root\pack\own-loader.exe","$files\mods\Rooted\Root\skse64_loader.exe")
Assert-Result (New-Plan).CanStart($true) 'loader in a Root folder rejected'
[IO.File]::Copy("$Games\prev\skse64_loader.exe",$loader)
$p=New-Plan
Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains('다릅니다(지금 2.2.8)')) "other loader: $($p.CoreError)"
Save-Preview 'otherskse' $true
[IO.File]::WriteAllBytes($loader,(New-Object byte[] 100))
$p=New-Plan
Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains('다릅니다(지금 버전 정보 없음)')) "loader without a version: $($p.CoreError)"
[IO.File]::Delete($loader);[IO.File]::Move("$Root\pack\own-loader.exe",$loader)
$dll="$game\skse64_1_5_97.dll";$bytes=[IO.File]::ReadAllBytes($dll);$bytes[0x1000]=$bytes[0x1000] -bxor 1;[IO.File]::WriteAllBytes($dll,$bytes)
$p=New-Plan
Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains('skse64_1_5_97.dll') -and $p.CoreError.Contains('다릅니다. ')) "changed SKSE: $($p.CoreError)"
'PASS changed or incomplete MO2, missing, moved, damaged and other SKSE files'
# Another Steam version, a changed original and a damaged file need different answers as well.
$image="$game\SkyrimSE.exe";$utf16=[Text.Encoding]::Unicode
function Set-Version([byte[]]$program,[string]$old,[string]$new){
 # Only the text is replaced. The numeric field of Steam 1.5.97 says 1.0.0.0.
 $text=[Text.Encoding]::GetEncoding(28591).GetString($program)
 $from=[Text.Encoding]::GetEncoding(28591).GetString($utf16.GetBytes($old));$to=[Text.Encoding]::GetEncoding(28591).GetString($utf16.GetBytes($new.PadRight($old.Length,[char]0)))
 Assert-Result $text.Contains($from) "no version text $old"
 return ,[Text.Encoding]::GetEncoding(28591).GetBytes($text.Replace($from,$to))
}
$ae=[IO.File]::ReadAllBytes("$Games\prev\SkyrimSE.exe");$se=[IO.File]::ReadAllBytes("$Games\se\SkyrimSE.exe")
$changed=[byte[]]$se.Clone();$changed[0x2000]=$changed[0x2000] -bxor 1
foreach($case in @(
 @('1.6.640',(Set-Version $ae '1.6.1170.0' '1.6.640.0'),'MO2에 연결된 게임은 1.6.640입니다. Steam 1.5.97, 1.6.1170, 1.7.104만 지원합니다.'),
 @('1.7.99',(Set-Version $ae '1.6.1170.0' '1.7.99.0'),'MO2에 연결된 게임은 1.7.99입니다. '),
 @('1.5.97',$changed,'SkyrimSE.exe는 1.5.97이지만 Steam 원본과 다릅니다. '),
 @('버전 정보 없음',(Set-Version $ae '1.6.1170.0' '          '),'게임 버전을 읽지 못했습니다. '),
 @('버전 정보 없음',[byte[]]$se[0..999999],'게임 버전을 읽지 못했습니다. '),
 @('버전 정보 없음',[byte[]]@(),'게임 버전을 읽지 못했습니다. '))){
 [IO.File]::WriteAllBytes($image,$case[1])
 $p=New-Plan
 Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains($case[2])) "game $($case[0]): $($p.CoreError)"
 Assert-Result $p.Facts.Contains("SkyrimSE.exe    미지원 ($($case[0]))    $((Get-FileHash $image).Hash)") "record of game $($case[0]): $($p.Facts)"
 if($case[0] -eq '1.6.640'){Save-Preview 'othergame' $true}
}
[IO.File]::WriteAllBytes($image,$se)
Assert-Result (New-Plan).Facts.Contains('SkyrimSE.exe    Steam 1.5.97    ') 'the original game is not recognized'
'PASS unsupported, changed and damaged game files'
# Steam 1.6.1170 has two accepted SKSE releases. Both files have to come from the same one.
[IO.File]::WriteAllBytes($image,$ae)
[IO.File]::Delete("$files\mods\Rooted\Root\skse64_loader.exe")
[IO.File]::Copy("$Games\prev\Data\SKSE\Plugins\versionlib-1-6-1170-0.bin","$files\mods\SKSE\SKSE\Plugins\versionlib-1-6-1170-0.bin")
$dll="$game\skse64_1_6_1170.dll";$skse=@{}
foreach($v in @('2.2.8','prev'),@('2.2.6','prev226')){$skse[$v[0]]=@([IO.File]::ReadAllBytes("$Games\$($v[1])\skse64_loader.exe"),[IO.File]::ReadAllBytes("$Games\$($v[1])\skse64_1_6_1170.dll"))}
function Set-Skse($start,$library){
 foreach($file in @($loader,$start),@($dll,$library)){if($null -eq $file[1]){[IO.File]::Delete($file[0])}else{[IO.File]::WriteAllBytes($file[0],[byte[]]$file[1])}}
}
function Set-Build([byte[]]$program,[byte]$build){
 # The last part of the numeric file version, 0.2.2.x.
 $text=[Text.Encoding]::GetEncoding(28591).GetString($program)
 $at=$text.IndexOf([Text.Encoding]::GetEncoding(28591).GetString([byte[]](0xBD,4,0xEF,0xFE)))
 Assert-Result ($at -gt 0 -and $program[$at+12] -in 6,8) 'no numeric SKSE version'
 $copy=[byte[]]$program.Clone();$copy[$at+12]=$build
 return ,$copy
}
$changed=[byte[]]$skse['2.2.6'][1].Clone();$changed[0x1000]=$changed[0x1000] -bxor 1
foreach($case in @(
 @('2.2.8 loader on 2.2.6',$skse['2.2.8'][0],$skse['2.2.6'][1],'skse64_loader.exe 파일이 SKSE 2.2.6의 공식 파일과 다릅니다(지금 2.2.8). '),
 @('2.2.6 loader on 2.2.8',$skse['2.2.6'][0],$skse['2.2.8'][1],'skse64_loader.exe 파일이 SKSE 2.2.8의 공식 파일과 다릅니다(지금 2.2.6). '),
 @('changed 2.2.6',$skse['2.2.6'][0],$changed,'skse64_1_6_1170.dll 파일이 SKSE 2.2.6의 공식 파일과 다릅니다. '),
 @('only the 2.2.6 loader',$skse['2.2.6'][0],$null,'skse64_1_6_1170.dll 파일이 없습니다. SKSE 2.2.6 파일을 '),
 @('only the 2.2.6 DLL',$null,$skse['2.2.6'][1],'skse64_loader.exe 파일이 없습니다. SKSE 2.2.6 파일을 '),
 @('no SKSE',$null,$null,'skse64_loader.exe 파일이 없습니다. SKSE 2.2.8 파일을 '),
 @('2.2.5',(Set-Build $skse['2.2.6'][0] 5),(Set-Build $skse['2.2.6'][1] 5),'skse64_loader.exe 파일이 SKSE 2.2.8의 공식 파일과 다릅니다(지금 2.2.5). '))){
 Set-Skse $case[1] $case[2]
 $p=New-Plan
 Assert-Result (!$p.CanStart($false) -and $p.CoreError.Contains($case[3])) "SKSE $($case[0]): $($p.CoreError)"
}
foreach($v in '2.2.8','2.2.6'){
 Set-Skse $skse[$v][0] $skse[$v][1]
 $p=New-Plan
 Assert-Result ($p.CanStart($true) -and $p.Facts.Contains("skse64_loader.exe    SKSE $v    ") -and $p.Facts.Contains("skse64_1_6_1170.dll    SKSE $v    ")) "SKSE $v rejected: $($p.CoreError) $($p.OptionError)"
}
$null=$p.Execute('install',$true);$p=New-Plan
Assert-Result ($p.Core.Active -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.CoreError) "installation on SKSE 2.2.6: $($p.CoreError)"
$null=$p.Execute('restore-options',$false);$null=(New-Plan).Execute('restore-core',$false)
Assert-Result ((Get-FileHash $list).Hash -eq $originalList) 'restore on SKSE 2.2.6'
[Qa.Resources]::AddIcon($loader,(New-Object byte[] 20000))
$p=New-Plan
Assert-Result ($p.CanStart($true) -and $p.Facts.Contains('skse64_loader.exe    SKSE 2.2.6 (공식 파일과 다름)')) "2.2.6 loader with another icon: $($p.CoreError)"
'PASS SKSE 2.2.6 and 2.2.8 on 1.6.1170, mixed, changed, missing and other SKSE releases'
# Every public release of the updated USVFS, complete and with only its two DLLs.
$labels=$asm.GetType('Pins').GetField('OriginalNames').GetValue($null).Values|Where-Object{$_ -like 'USVFS *'}|Sort-Object -Unique
foreach($label in $labels){
 $release="$releases\usvfs-"+$label.Substring($label.IndexOf('alpha.'))
 foreach($proxies in $release,$Stock){
  foreach($n in $names -like 'usvfs_*'){[IO.File]::Copy("$(if($n -like '*.dll'){$release}else{$proxies})\$n","$dir\$n",$true)}
  $before=@{};foreach($n in $names){$before[$n]=(Get-FileHash "$dir\$n").Hash}
  $p=New-Plan
  Assert-Result ($p.CanStart($true) -and $p.Facts.Contains("usvfs_x64.dll    $label    ")) "$label rejected: $($p.CoreError) $($p.OptionError) $($p.Busy)"
  $null=$p.Execute('install',$true);$p=New-Plan
  Assert-Result ($p.Core.Active -and $p.Mo -eq 1 -and $p.Us -eq 4 -and $p.UndoOptions -and !$p.OptionError) "$label installation: $($p.OptionError)"
  $null=$p.Execute('restore-options',$false);$null=(New-Plan).Execute('restore-core',$false)
  foreach($n in $names){Assert-Result ((Get-FileHash "$dir\$n").Hash -eq $before[$n]) "$label restore $n"}
 }
}
Assert-Result ($labels.Count -eq 9) "USVFS releases: $labels"
$unknown=[IO.File]::ReadAllBytes("$dir\usvfs_x64.dll");$unknown[0x1000]=$unknown[0x1000] -bxor 1
[IO.File]::WriteAllBytes("$dir\usvfs_x64.dll",$unknown)
$p=New-Plan
Assert-Result (!$p.CanStart($true) -and $p.CanStart($false) -and $p.FileIssues[1] -and $p.Facts.Contains('usvfs_x64.dll    미지원 (')) 'changed USVFS accepted'
'PASS nine USVFS releases, complete and DLL only, and a changed DLL'
if($Log){
 $buffer=New-Object Text.StringBuilder
 $status=$plan::ReadLog($Log,[datetime]::MinValue,$buffer)
 Assert-Result ($status.StartsWith([IO.File]::GetLastWriteTime($Log).ToString('MM-dd HH:mm')+' · ') -and $status.Contains('모드 전용 9') -and $buffer.ToString().Contains('OARNames')) "log $status"
 Assert-Result ($buffer.ToString().Contains('PluginFileMap') -and $buffer.ToString().Contains('DynamicCastCache')) 'missing loader'
 $test="$Root\log.txt"
 Write-Text $test ((Read-Text $Log).Replace('different=0','different=1'))
 Assert-Result ($plan::ReadLog($test,[datetime]::MinValue,$buffer).Contains('오류')) 'difference missed'
 Write-Text $test ((Read-Text $Log)+[Environment]::NewLine+'SUITE_TEXT feature=Modex state=active checked=1 used=3 different=0 restored=0')
 Assert-Result ($plan::ReadLog($test,[datetime]::MinValue,$buffer).Contains('오류')) 'text restoration missed'
 Assert-Result ($plan::ReadLog($Log,[datetime]::MaxValue,$buffer).Contains('확인 전')) 'stale log'
 Write-Text $test ((Read-Text $Log).Replace('reason=applied','reason=missing'))
 Assert-Result ($plan::ReadLog($test,[datetime]::MinValue,$buffer).Contains('모드 전용 1 ')) 'missing target shown as accelerated'
 'PASS real menu, compatibility rows, stale log, mismatch'
}
