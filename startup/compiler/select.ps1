# Only switches the bench's temporary copies, under its existing lock.
param([Parameter(Mandatory)][ValidatePattern('^B[1-9]$')][string]$Tag,
      [Parameter(Mandatory)][ValidateSet('baseline','optimized')][string]$Select,
      [Parameter(Mandatory)][ValidatePattern('^[A-F0-9]{64}$')][string]$PlanHash)
$ErrorActionPreference='Stop'
Assert-Idle
Assert-Control
Assert-Suite B
$owner=Get-GlobalStatus
$planFile=Join-Path $t 'compiler.json'
if((Get-FileDigest $planFile) -ne $PlanHash){throw 'changed input'}
$plan=Get-Content -LiteralPath $planFile -Raw|ConvertFrom-Json -AsHashtable
$record=Get-Content -LiteralPath "$t\before.json" -Raw|ConvertFrom-Json -AsHashtable
$flag=Join-Path $t 'compiler-mode.txt'
$previous=if(Test-Path -LiteralPath $flag){'optimized'}else{'baseline'}
$rootTrial=Join-Path $PWD '.local'
if($plan.mode -ne 'optimized' -or !$plan.clients.Count -or $t -ne (Join-Path $rootTrial (Split-Path $t -Leaf)) -or
   $Tag -eq 'B9' -and $Select -ne 'baseline' -or $dest -ne (Join-Path $root 'overwrite\SKSE\Plugins')){throw 'test scope'}
foreach($dir in @($rootTrial,$t,$stage,$root,"$root\overwrite","$root\overwrite\SKSE",$dest)){
 $folder=Get-Item -LiteralPath $dir
 if(!$folder.PSIsContainer -or $folder.LinkType -or $folder.FullName -ne $dir){throw 'unexpected link or location'}
}
$saveCopy=Join-Path $t "compiler-$Tag"
if((Test-Path -LiteralPath $saveCopy) -or (Test-Path -LiteralPath "$t\$Tag")){throw 'tag already used'}
function Require-Copy([string]$p,[string]$sha) {
 $item=Get-Item -LiteralPath $p
 if($item.LinkType -or $item.PSIsContainer -or $item.FullName -ne $p -or
   (Get-FileDigest $p) -ne $sha){throw "unexpected file $p"}
}
$swaps=[ordered]@{}
$modules=[ordered]@{}
foreach($file in $plan.clients.Keys){
 $source=$plan.clients[$file]
 $current=Join-Path $dest $file
 $mark=Join-Path $t "$file.absent.json"
 $backup=Get-Content -LiteralPath $mark -Raw | ConvertFrom-Json
 $standard=Join-Path $stage $file
 if($file -notmatch '^[a-zA-Z0-9_]+[.]dll$' -or $extras[$file] -ne $current -or $backup.absent -ne $true -or
    $backup.path -ne $current -or !($owner.lock.changes|Where-Object {$_.path -eq $current -and $_.backup -eq $mark}) -or
    $record.plugins[$file] -ne $source.baseline -or !$source.file.StartsWith("$rootTrial\") -or
    [IO.Path]::GetFullPath($source.file) -cne $source.file -or (Split-Path $source.file -Leaf) -cne $file){throw "non-trial target $file"}
 Require-Copy $standard $source.baseline
 Require-Copy $source.file $source.sha256
 $old=if($previous -eq 'baseline'){$source.baseline}else{$source.sha256}
 $new=if($Select -eq 'baseline'){$source.baseline}else{$source.sha256}
 $src=if($Select -eq 'baseline'){$standard}else{$source.file}
 Require-Copy $current $old
 $swaps[$file]=@{current=$current;source=$src;prior=(Join-Path $saveCopy $file);old=$old;new=$new}
 $modules[$file]=$new
}
Assert-Idle
$null=New-Item -ItemType Directory -Path $saveCopy
$previousFlag=Join-Path $saveCopy 'previous-mode.txt'
$updated=[System.Collections.Generic.List[string]]::new()
$written=$false
try {
 if($previous -ne $Select){
  foreach($file in $swaps.Keys){
   $p=$swaps[$file]
   Require-Copy $p.current $p.old
   Move-Item -LiteralPath $p.current -Destination $p.prior
   $updated.Add($file)
   [IO.File]::Copy($p.source,$p.current,$false)
   Require-Copy $p.current $p.new
  }
  if($Select -eq 'optimized'){
   $tmp=Join-Path $saveCopy 'new-mode.txt'
   [IO.File]::WriteAllText($tmp,$PlanHash)
   Move-Item -LiteralPath $tmp -Destination $flag
  }else{
   Move-Item -LiteralPath $flag -Destination $previousFlag
  }
  $written=$true
 }
 Assert-Idle
 Assert-Control
 Assert-Suite B
 $log=[ordered]@{tag=$Tag;previous=$previous;selection=$Select;plan=$PlanHash;modules=$modules;confirmed=[DateTimeOffset]::Now.ToString('o')}
 $log|ConvertTo-Json -Depth 5|Out-File -FilePath "$saveCopy\selection.json" -Encoding utf8NoBOM -NoClobber
 "Verified $Tag $Select $($swaps.Count)"
} catch {
 Assert-Idle
 if($written){
  if($Select -eq 'optimized'){
   if([IO.File]::ReadAllText($flag) -cne $PlanHash){throw 'unexpected mode'}
   Move-Item -LiteralPath $flag -Destination (Join-Path $saveCopy 'failed-mode.txt')
  }else{
   Move-Item -LiteralPath $previousFlag -Destination $flag
  }
 }
 foreach($file in $updated){
  $p=$swaps[$file]
  Require-Copy $p.prior $p.old
  if(Test-Path -LiteralPath $p.current){
   Require-Copy $p.current $p.new
   Move-Item -LiteralPath $p.current -Destination (Join-Path $saveCopy "failed-$file")
  }
  Move-Item -LiteralPath $p.prior -Destination $p.current
 }
 Assert-Suite B
 throw
}
