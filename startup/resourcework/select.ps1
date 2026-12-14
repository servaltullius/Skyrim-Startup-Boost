param([Parameter(Mandatory)][ValidateRange(1,9)][int]$Index,[switch]$Restore,[switch]$Study,[switch]$Direct,[switch]$Continuous)
$ErrorActionPreference='Stop'
Assert-Idle
Assert-Suite B
Assert-Control
$status=Get-GlobalStatus
if($dest -cne "$root\overwrite\SKSE\Plugins" -or $hold -cne "$t\held" -or
   (Get-Item -LiteralPath $dest).LinkType -or (Get-Item -LiteralPath $hold).LinkType){throw 'trial location'}
$meta="$PWD\verification\resourcework\build.json"
if((Get-FileDigest $meta) -cne '729B58391EDDAEFC61B1F9A19B08322921C0CB48A48A88A0D2A1723BC363C2E2'){throw 'trial sources changed'}
$build=Get-Content $meta -Raw|ConvertFrom-Json -AsHashtable
$origins=Get-Content "$t\before.json" -Raw|ConvertFrom-Json -AsHashtable
$steps=@(0,1,2,0,2,2,0,0,2,0)
if($Continuous){
 if($Study -or $Direct -or ($Index -eq 9 -and !$Restore)){throw 'invalid continuous step'}
 $steps=@(0,2,2,2,2,2,2,2,2,0)
}
if($Direct){
 if($Study -or $Index -gt 8 -or (!$Restore -and $Index -eq 8)){throw 'invalid direct step'}
 $steps=@(0,2,2,2,2,2,2,2,0)
}
if($Study){
 if((Split-Path -Leaf $t) -cne 'resourceWorkTrial' -or $Index -lt 3 -or $Index -gt 5 -or ($Index -eq 5 -and !$Restore)){throw 'unexpected study step'}
 $steps=@(0,1,2,1,1,0)
}
$old=$steps[$Index-1]
$mode=if($Restore){0}else{$steps[$Index]}
$label=if($Restore){'exit'}else{'B'+$Index}
if((!$Restore -and $Index -gt 8) -or (Test-Path "$t\resources-$label.json")){throw 'invalid step'}
$items=[ordered]@{}
foreach($name in $build.Keys){
  $m=$build[$name]
  if($m.original.sha -cne $origins.control[$name]){throw 'provider'}
  $items[$name]=@{src="$PWD\.local\staging123\$($m.build)\$name";sha=$m.trial.sha;prev=($old -gt 0);want=($mode -gt 0)}
}
foreach($marker in 'audit','fast'){
 $v=if($marker -eq 'audit'){1}else{2}
 $items["SkyrimStartupResources.$marker"]=@{src="$t\mode-fast";sha=Get-FileDigest "$t\mode-fast";prev=($old -eq $v);want=($mode -eq $v)}
}
foreach($name in $items.Keys){
 $key=$items[$name]
 $path=Join-Path $dest $name
 $record="$t\$name.absent.json"
 $abs=Get-Content $record -Raw|ConvertFrom-Json
 if(!$abs.absent -or $abs.path -cne $path -or !($status.lock.changes|Where-Object {$_.path -ceq $path -and $_.backup -ceq $record})){throw "unregistered $name"}
 if((Test-Path -LiteralPath "$root\Stock Game\Data\SKSE\Plugins\$name") -or (Get-Item -LiteralPath $key.src).LinkType -or (Get-FileDigest $key.src) -cne $key.sha){throw 'invalid source'}
 if((Test-Path -LiteralPath $path) -ne $key.prev -or ($key.prev -and ((Get-Item -LiteralPath $path).LinkType -or (Get-FileDigest $path) -cne $key.sha))){throw "previous state $name"}
 if(Test-Path -LiteralPath "$hold\$label-$name"){throw 'duplicate backup'}
}
Assert-Idle
$out=[ordered]@{}
foreach($name in $items.Keys){
 $key=$items[$name]
 $path=Join-Path $dest $name
 if($key.prev -and !$key.want){
    Move-Item -LiteralPath $path -Destination "$hold\$label-$name"
    if((Get-FileDigest "$hold\$label-$name") -cne $key.sha){throw 'backup'}
 }elseif(!$key.prev -and $key.want){[IO.File]::Copy($key.src,$path,$false)}
 if((Test-Path -LiteralPath $path) -ne $key.want){throw "selection changed $name"}
 if($key.want){
   if((Get-FileDigest $path) -cne $key.sha){throw 'copy mismatch'}
   $out[$name]=$key.sha
 }
}
Assert-Idle
[ordered]@{tag=$label;mode=$mode;files=$out}|ConvertTo-Json -Depth 4|Out-File -FilePath "$t\resources-$label.json" -NoClobber -Encoding utf8NoBOM
"Checked resource providers at $label mode $mode"
