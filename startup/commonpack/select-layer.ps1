# Called only from the leased workspace trial, after common.ps1 was loaded.
# The eight additional files are absent before the first run. Every transition is checked.
param([Parameter(Mandatory)][ValidateRange(1,8)][int]$Index)
$ErrorActionPreference='Stop'
Assert-Idle
Assert-Control
Assert-Suite B
Test-OriginalRule
$log=Get-GlobalStatus
$tag=if($Index -eq 8){'exit'}else{"B$Index"}
$before=($Index -gt 1 -and $selection.extended[$Index-2])
$want=($Index -le 7 -and $selection.extended[$Index-1])
$out="$t\layer-$tag.json"
if((Test-Path -LiteralPath $out) -or (Test-Path -LiteralPath "$t\$tag")){throw 'already selected'}
if($Index -gt 1){
 $previous="B$($Index-1)"
 if(!(Test-Path -LiteralPath "$t\$previous\result.json") -or
    (Get-Content "$t\layer-$previous.json" -Raw|ConvertFrom-Json).extended -ne $before){throw 'missing prior state'}
}
if((Get-Item -LiteralPath $dest).LinkType){throw 'unexpected junction'}
Confirm-SharedLayer $before
$matches=0
foreach($file in $selection.extra.Keys){
 $path=Join-Path $dest $file
 $archive=Join-Path $hold "$tag-$file"
 $proof="$t\$file.absent.json"
 if(!(Test-Path -LiteralPath $proof) -or (Test-Path -LiteralPath $archive) -or
    (Test-Path -LiteralPath "$root\Stock Game\Data\SKSE\Plugins\$file")){throw 'plan drift'}
 $rec=Get-Content -LiteralPath $proof -Raw|ConvertFrom-Json
 if(!$rec.absent -or $rec.path -cne $path -or
    @($log.lock.changes|Where-Object{$_.path -ceq $path -and $_.backup -ceq $proof}).Count -ne 1){
    throw "missing registration $file"
 }
 if((Get-FileDigest "$t\layers\$file") -cne $selection.extra[$file]){throw 'unverified extension'}
 $matches++
}
if($matches -ne 8){throw 'layout'}
if($before -ne $want){
 $done=[System.Collections.Generic.List[string]]::new()
 try{
  Assert-Idle
  foreach($file in $selection.extra.Keys){
   $path=Join-Path $dest $file
   if($want){[IO.File]::Copy("$t\layers\$file",$path,$false)}
   else{[IO.File]::Move($path,(Join-Path $hold "$tag-$file"))}
   $done.Add($file)
  }
  Confirm-SharedLayer $want
 }catch{
  Assert-Idle
  foreach($file in $done){
   $path=Join-Path $dest $file
   $old=Join-Path $hold "$tag-$file"
   if($want -and (Get-FileDigest $path) -ceq $selection.extra[$file]){[IO.File]::Move($path,$old)}
   elseif(!$want -and (Get-FileDigest $old) -ceq $selection.extra[$file]){[IO.File]::Move($old,$path)}
  }
  Confirm-SharedLayer $before
  throw
 }
}
Confirm-SharedLayer $want
$live=[ordered]@{}
foreach($file in $selection.vfs.Keys){$live[$file]=Get-FileDigest "$root\$file"}
foreach($file in $selection.core.Keys){$live[$file]=Get-FileDigest "$dest\$file"}
if($want){foreach($file in $selection.extra.Keys){$live[$file]=Get-FileDigest "$dest\$file"}}
$pattern='(?m)^RootBuilder\\exclusions="([^"\r\n]+)"(?=\r?$)'
$a=[Regex]::Matches([IO.File]::ReadAllText("$t\stock.ini",[Text.Encoding]::Latin1),$pattern)
$b=[Regex]::Matches([IO.File]::ReadAllText($config,[Text.Encoding]::Latin1),$pattern)
if($a.Count -ne 1 -or $b.Count -ne 1 -or $a[0].Value -cne $b[0].Value){throw 'photo configuration drift'}
Assert-Idle
Assert-Control
[ordered]@{label=$tag;extended=$want;files=$live;originalExclusions=$true;checked=(Get-Date -Format o)}|
 ConvertTo-Json -Depth 4|Out-File -LiteralPath $out -Encoding utf8NoBOM -NoClobber
"Checked $tag at $($live.Count) files with same Root Builder settings"
