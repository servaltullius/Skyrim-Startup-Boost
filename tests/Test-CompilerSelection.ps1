# Simulate the comparison entirely under a new, private scratch directory.
$ErrorActionPreference='Stop'
$testHome=Join-Path $PWD '.local'
$t=Join-Path $testHome ('compiler-test-'+[Guid]::NewGuid().ToString('N'))
if((Get-Item -LiteralPath $testHome).LinkType -or (Test-Path -LiteralPath $t)){throw 'study folder'}
$null=New-Item -ItemType Directory -Path $t
$root=Join-Path $t 'fixture'
$stage=Join-Path $t 'candidate'
$dest=Join-Path $root 'overwrite\SKSE\Plugins'
$others=Join-Path $t 'test-products'
$extras=[ordered]@{}
$plan=[ordered]@{mode='optimized';clients=[ordered]@{}}
$orig=[ordered]@{plugins=[ordered]@{}}
$changes=@()
foreach($dir in $stage,$dest,$others){$null=New-Item -ItemType Directory -Path $dir}
function Get-FileDigest([string]$file){(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash}
foreach($name in 'a.dll','b.dll'){
 $base=Join-Path $stage $name
 $new=Join-Path $others $name
 $extras[$name]=Join-Path $dest $name
 [IO.File]::WriteAllText($base,"base $name")
 [IO.File]::WriteAllText($new,"alternate $name")
 [IO.File]::Copy($base,$extras[$name],$false)
 $plan.clients[$name]=@{file=$new;sha256=Get-FileDigest $new;baseline=Get-FileDigest $base}
 $orig.plugins[$name]=Get-FileDigest $base
 $mark=Join-Path $t "$name.absent.json"
 @{absent=$true;path=$extras[$name]}|ConvertTo-Json|Out-File -FilePath $mark -NoClobber
 $changes+=@{path=$extras[$name];backup=$mark}
}
$plan|ConvertTo-Json -Depth 6 | Out-File "$t\compiler.json" -NoClobber
$orig|ConvertTo-Json -Depth 6 | Out-File "$t\before.json" -NoClobber
$pin=Get-FileDigest "$t\compiler.json"
function Get-GlobalStatus {return @{lock=@{changes=$changes}}}
function Assert-Idle {if($root -ne (Join-Path $t 'fixture')){throw 'not fixture'}}
function Assert-Control {Assert-Idle}
function Assert-Suite([string]$mode){
 if($mode -ne 'B'){throw 'not comparison'}
 $active=Test-Path -LiteralPath "$t\compiler-mode.txt"
 if($active -and [IO.File]::ReadAllText("$t\compiler-mode.txt") -cne $pin){throw 'pin'}
 if($active -and $rejectSwap){throw 'test rollback'}
 foreach($file in $extras.Keys){
  $goal=if($active){$plan.clients[$file].sha256}else{$orig.plugins[$file]}
  if((Get-FileDigest $extras[$file]) -ne $goal){throw 'fixture digest'}
 }
}
$rejectSwap=$true
$failed=$false
try{ & .\startup\compiler\select.ps1 B1 optimized $pin }catch{if($_.Exception.Message -ne 'test rollback'){throw};$failed=$true}
if(!$failed -or (Test-Path "$t\compiler-mode.txt")){throw 'rollback'}
$rejectSwap=$false
Assert-Suite B
foreach($i in 2..9){
 $mode=if($i -in 2,4,5,8){'optimized'}else{'baseline'}
 & .\startup\compiler\select.ps1 -Tag "B$i" -Select $mode -PlanHash $pin
 $record=Get-Content "$t\compiler-B$i\selection.json" -Raw|ConvertFrom-Json
 if($record.selection -cne $mode){throw 'selection'}
}
Assert-Suite B
if((Test-Path -LiteralPath "$t\compiler-mode.txt") -or @($extras.Keys|Where-Object {(Get-FileDigest $extras[$_]) -ne $orig.plugins[$_]}).Count -ne 0){throw 'leftovers'}
'Comparison and rollback verified on local text fixtures'
