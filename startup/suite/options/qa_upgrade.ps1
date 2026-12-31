param(
 [Parameter(Mandatory)][string]$Old,
 [Parameter(Mandatory)][string]$New,
 [Parameter(Mandatory)][string]$Root,
 [Parameter(Mandatory)][string]$Stock,
 [Parameter(Mandatory)][string]$Qt,
 [Parameter(Mandatory)][string]$Games
)
# Install with an earlier Setup, update with this one, then undo each with the Setup that made it.
# The earlier one does not know the new ModOrganizer.exe. It still undoes its own core, and the new one undoes the MO2 boost.
# qa_full.ps1 starts from the files of an earlier core. Only this test uses the records an earlier Setup leaves.
# Only synthetic, newly created instances. Never run a real MO2 or edit game files.
$ErrorActionPreference='Stop'
if(Test-Path -LiteralPath $Root){throw "existing fixture root: $Root"}
$Root=[IO.Path]::GetFullPath($Root)
$utf=New-Object Text.UTF8Encoding($false)
$profile='시험 01'
function Assert-Result($condition,$label){if(!$condition){throw $label}}
function Get-Setup($file){
 $asm=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $file).Path)
 $asm.GetType('SetupIO').GetField('Korean').SetValue($null,$true)
 $pins=$asm.GetType('Pins')
 [pscustomobject]@{Plan=$asm.GetType('SetupPlan');Files=$pins.GetField('Selected').GetValue($null)
  Name=$asm.GetType('CoreInstall').GetField('Name').GetRawConstantValue();Release=$pins.GetField('Release').GetRawConstantValue();Mo2=$pins.GetField('Trial').GetValue($null)['ModOrganizer.exe']}
}
function New-Plan($setup){[Activator]::CreateInstance($setup.Plan,[object[]]@($exe,$ini,$profile))}
# The mod list, the five programs and every record in the profile and backup folders. Core keeps removed mod folders.
function Get-State([switch]$WithoutMo2){
 $found=@($list)+@($before.Files | ForEach-Object {"$dir\$_"})+@(Get-ChildItem -LiteralPath (Split-Path $list) -Filter *.restore | ForEach-Object FullName)
 if(Test-Path "$dir\SkyrimStartupBoost.backup-v1"){$found+=@(Get-ChildItem -LiteralPath "$dir\SkyrimStartupBoost.backup-v1" -Recurse -File | ForEach-Object FullName | Where-Object {!$_.Contains('.backup-v1\Core\')})}
 if($WithoutMo2){$found=$found -ne $exe}
 ($found | Sort-Object -Unique | ForEach-Object {$_.Substring($dir.Length)+' '+(Get-FileHash -LiteralPath $_).Hash}) -join "`n"
}
$before=Get-Setup $Old;$after=Get-Setup $New
$same=$before.Name -eq $after.Name # Only the MO2 boost is new then.
Assert-Result ($before.Mo2 -ne $after.Mo2) 'the two Setups install the same MO2'
foreach($case in 'prev full','se full','ae usvfs','ae full'){
 $key,$mode=$case.Split(' ')
 $dir="$Root\$key-$mode";$exe="$dir\ModOrganizer.exe";$ini="$dir\ModOrganizer.ini";$list="$dir\profiles\$profile\modlist.txt"
 foreach($path in 'mods',"profiles\$profile",'overwrite','dlls'){$null=[IO.Directory]::CreateDirectory("$dir\$path")}
 foreach($n in $before.Files){[IO.File]::Copy("$Stock\$n","$dir\$n")}
 [IO.File]::Copy($Qt,"$dir\dlls\Qt6Core.dll")
 $game=[IO.Path]::GetFullPath("$Games\$key").Replace('\','\\')
 [IO.File]::WriteAllText($ini,"[General]`r`ngameName=Skyrim Special Edition`r`ngamePath=@ByteArray($game)`r`nselected_profile=@ByteArray(\xec\x8b\x9c\xed\x97\x98 01)`r`n[Settings]`r`nmod_directory=%BASE_DIR%/mods`r`n",$utf)
 [IO.File]::WriteAllText($list,"# Mod Organizer`r`n+Other`r`n*DLC: Dawnguard`r`n-Disabled",$utf)
 $clean=Get-State
 $install=if($mode -eq 'full' -and $key -eq 'ae'){'install-all'}else{'install'}
 $null=(New-Plan $before).Execute($install,$true)
 $p=New-Plan $before
 Assert-Result ($p.Core.Active -and $p.Core.Undo -and $p.Us -eq 4 -and $p.Mo -eq [int]($mode -eq 'full') -and !$p.OptionError) "$case earlier install $($p.CoreError) $($p.OptionError)"
 $installed=Get-State -WithoutMo2

 # The update replaces ModOrganizer.exe if the earlier Setup did, and keeps the record of the MO2 boost.
 $full=$mode -eq 'full'
 $p=New-Plan $after
 Assert-Result ($p.CanStart($false) -eq !$same -and $p.CanStart($true) -eq $full -and $p.OfferUpdate -eq $full -and $p.UndoOptions -and !$p.OptionError -and $p.Us -eq 4 -and $p.Mo -eq [int]$full) "$case not ready $($p.CoreError) $($p.OptionError)"
 if($key -eq 'se' -and !$same){
  # The core first, and the MO2 boost on another day.
  $null=$p.Execute('install',$false)
  $p=New-Plan $after
  Assert-Result ($p.Core.Active -and $p.OfferUpdate -and $p.CanStart($true) -and (Get-FileHash $exe).Hash -eq $before.Mo2) "$case the refused MO2 changed"
 }
 if($full -or !$same){$null=$p.Execute('install',$full)}
 $p=New-Plan $after
 $text=[IO.File]::ReadAllText($list,$utf)
 Assert-Result ($p.Core.Active -and $p.Core.Exact -and $p.Core.Undo -and $p.UndoOptions -and !$p.OptionError -and !$p.OfferUpdate -and $p.Us -eq 4 -and $p.Mo -eq [int]$full) "$case update $($p.CoreError) $($p.OptionError)"
 if($full){Assert-Result ((Get-FileHash $exe).Hash -eq $after.Mo2) "$case MO2 is not the new one"}
 if(!$same){
  Assert-Result ($p.Core.Previous -eq $before.Name -and $text.Contains('-'+$before.Name) -and $text.Contains('+'+$after.Name)) "$case both cores or none enabled"

  # Undoing the core returns the exact state of the earlier install, so the earlier Setup can still undo that.
  $said=$p.Execute('restore-core',$false)
  Assert-Result ($said.Contains('FasterSaveAndStartupLoading') -eq ([int]($before.Release -replace '.*RC ') -lt 15)) "$case the undo names the wrong versions: $said"
  Assert-Result (!(Test-Path "$dir\mods\$($after.Name)")) "$case the new core is left"
 }
 Assert-Result ((Get-State -WithoutMo2) -ceq $installed) "$case the update left more than a new MO2"
 $p=New-Plan $before
 Assert-Result ($p.Core.Active -and $p.Core.Undo -and [bool]$p.OptionError -eq $full) "$case earlier record $($p.CoreError) $($p.OptionError)"
 if($full){
  # An earlier Setup may refuse the MO2 that it does not know, but it must not change anything then.
  $all=Get-State
  try{$null=$p.Execute('restore-options',$false)}catch{}
  Assert-Result ((Get-State) -ceq $all) "$case the earlier Setup changed files that it does not know"
 }

 $null=(New-Plan $after).Execute('restore-options',$false)
 foreach($n in $before.Files){Assert-Result ((Get-FileHash "$Stock\$n").Hash -eq (Get-FileHash "$dir\$n").Hash) "$case restore $n"}
 $null=(New-Plan $before).Execute('restore-core',$false)
 Assert-Result (!(Test-Path "$dir\mods\$($before.Name)")) "$case earlier core left behind"
 [IO.Directory]::Delete("$dir\SkyrimStartupBoost.backup-v1",$true)
 Assert-Result ((Get-State) -ceq $clean) "$case the profile or the programs differ from the start"
 "PASS $case $($before.Release) to $($after.Release) and back"
}
