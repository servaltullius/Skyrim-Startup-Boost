. "$PSScriptRoot\common.ps1"
if(Test-Path -LiteralPath "$t\lock-acquired.json"){throw 'Trial already initialized'}
$paths=powershell.exe -NoProfile -File $db Paths | ConvertFrom-Json
if($paths.mo2_root -ne $root -or $paths.lock -ne $lock){throw 'Unexpected DevBench instance'}
$pre=Get-LockState
$sess=powershell.exe -NoProfile -File $db Status | ConvertFrom-Json
if($pre.locked -or $sess.locked -or $sess.running.Count -or @(Get-Process -Name $procs -ErrorAction SilentlyContinue).Count){throw 'Instance in use'}
Write-Record "$t\lock-before.json" $pre
Write-Record "$t\session-before.json" $sess
git -C (Split-Path (Split-Path $t)) status --short --branch | Set-Content -LiteralPath "$t\git-before.txt" -Encoding utf8NoBOM
if(!(Test-Path -LiteralPath "$t\staging")){
    python -B -X utf8 "$t\check.py" stage
    if($LASTEXITCODE){throw 'Staging failed'}
}
Confirm-Headroom
$owner="Codex-opt2p1@ROUND@-$PID"
$acq=powershell.exe -NoProfile -File $lock acquire -Owner $owner -Purpose $purpose -Profile $prof -LeaseMinutes 60 | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or !$acq.acquired -or !$acq.lock.id){throw "Not acquired ($($acq.exit))"}
$lease=$acq.lock.id
Write-Record "$t\lock-acquired.json" ([ordered]@{owner=$owner;profile=$prof;purpose=$purpose;fingerprint=(Get-Fingerprint $lease);started=$acq.lock.startedLocal;expires=$acq.lock.expiresLocal})
Assert-Idle
Write-Output "LOCK_ACQUIRED owner=$owner idle=true"
$null=New-Item -ItemType Directory -Path $bak,$held,"$t\absent" -Force
Confirm-Mode $false
if((Get-Item -LiteralPath "$root\Stock Game\SkyrimSE.exe").VersionInfo.FileVersion -ne '1.6.1170.0'){throw 'Unexpected runtime'}
if(!(Select-String -LiteralPath "$pf\modlist.txt" -Pattern '^\+DevBench' -Quiet)){throw 'DevBench not enabled'}
foreach($n in $files.Keys){if((Get-Digest "$t\staging\$n") -cne $files[$n] -or (Get-Digest "$build\$n") -cne $files[$n]){throw "Staging or build changed: $n"}}
python -B -X utf8 "$t\check.py" before
if($LASTEXITCODE){throw 'Baseline snapshot failed'}
$inv=Read-Record "$t\invariants-before.json"
if($inv.saves.count -ne 355 -or ($inv.screenshots.Values.files | Measure-Object -Sum).Sum -ne 288){throw 'Baseline count drift'}
$protected=[Security.Cryptography.ProtectedData]::Protect([IO.File]::ReadAllBytes($cfg),$null,'CurrentUser')
[IO.File]::WriteAllBytes("$bak\ModOrganizer.ini.dpapi",$protected)
Add-TrialRecord $cfg "$bak\ModOrganizer.ini.dpapi" 'Restore exact MO2 ini after verifying counter only'
[IO.File]::Copy($ime,"$bak\SimpleIME.toml",$false)
Add-TrialRecord $ime "$bak\SimpleIME.toml" 'Restore verified SimpleIME timestamp' 
$ini=Get-IniDelta
if(!$ini.only_counter -or $ini.delta -ne 0){throw 'MO2 backup mismatch'}
$suiteState=Get-FileState "$logdir\$suiteLog"
if($suiteState.exists){
    [IO.File]::Copy("$logdir\$suiteLog","$bak\$suiteLog",$false)
    if((Get-Digest "$bak\$suiteLog") -ne $suiteState.sha256){throw 'Suite log backup mismatch'}
}
$caches=Get-Caches
$cp=Get-CachePaths
foreach($k in $cp.Keys){
    if($caches[$k].exists){
        [IO.File]::Copy($cp[$k],"$bak\cache-$k.bin",$false)
        if((Get-Digest "$bak\cache-$k.bin") -ne $caches[$k].sha256){throw "Cache backup mismatch: $k"}
    }
}
$baseline=[ordered]@{time=(Get-Date -Format o);profile=$prof;runtime='1.6.1170.0';owner=$owner;suite_log=$suiteState;
    cfgTicks=(Get-Item $cfg).LastWriteTimeUtc.Ticks;ime=(Get-FileState $ime);ini=$ini;caches=$caches;crashes=(Get-Crashes);tullius=(Get-TulliusAll);saves=(Get-SaveListing)}
Write-Record "$t\baseline.json" $baseline
foreach($n in $files.Keys){Add-AbsentRecord "$dest\$n" $n 'Trial deployment; recycle after run'}
foreach($n in $saveFiles){Add-AbsentRecord "$saves\$n" $n 'Temporary B1 integrity save; recycle after archiving'}
if($suiteState.exists){Add-TrialRecord "$logdir\$suiteLog" "$bak\$suiteLog" 'Original suite log; restore after test'}
else{Add-AbsentRecord "$logdir\$suiteLog" $suiteLog 'Suite log created by B runs; move to held after archiving'}
foreach($k in $cp.Keys){
    if($caches[$k].exists){Add-TrialRecord $cp[$k] "$bak\cache-$k.bin" 'Warm startup cache; restore if a run rewrites it'}
}
$optional="ActiveStartupSuite.Loader.log"
$prior=Get-FileState "$logdir\$optional"
Write-Record "$t\optional-before.json" $prior
if($prior.exists){
    [IO.File]::Copy("$logdir\$optional","$bak\$optional",$false)
    if((Get-Digest "$bak\$optional") -ne $prior.sha256){throw 'Optional log copy'}
    Add-TrialRecord "$logdir\$optional" "$bak\$optional" 'Restore original optional log'
}else{Add-AbsentRecord "$logdir\$optional" $optional 'Recycle temporary optional log after capture'}
$registered=@((Get-LockState).lock.changes)
Assert-Idle
Write-Output "INIT_OK registrations=$($registered.Count) suite_log_existed=$($suiteState.exists) saves=$($baseline.saves.Count)"
$baseline.caches | ConvertTo-Json -Depth 4 -Compress
