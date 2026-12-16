param([switch]$Abort)
. "$PSScriptRoot\common.ps1"
$lease=Update-Lease
Assert-Idle
$baseline=Read-Record "$t\baseline.json"
if(!$Abort){
    foreach($tag in $tags){
        $done=Read-Record "$t\$tag\complete.json"
        $closed=Read-Record "$t\$tag\shutdown.json"
        if(!$done.ready -or $done.timeout -or $done.crashes -or !$closed.rootbuilder_clear){throw "Review $tag"}
    }
}
$recycled=@()
foreach($n in $files.Keys){
    if(Test-Path -LiteralPath "$dest\$n"){$recycled+=,(Remove-ToRecycleBin "$dest\$n" $files[$n])}
}
Confirm-Mode $false
$null=New-Item -ItemType Directory -Path "$t\final\logs" -Force
$suitePath="$logdir\$suiteLog"
if((Test-Path -LiteralPath $suitePath) -and !$baseline.suite_log.exists){
    [IO.File]::Copy($suitePath,"$t\final\logs\$suiteLog",$true)
}
foreach($n in $saveFiles){
    if(Test-Path -LiteralPath "$saves\$n"){[IO.File]::Copy("$saves\$n","$t\final\$n",$true)}
}
$runFiles=Restore-RunFiles 'final'
$cacheRestore=[ordered]@{}
$cp=Get-CachePaths
foreach($k in $cp.Keys){
    $initial=$baseline.caches[$k]
    $now=Get-FileState $cp[$k]
    $same=($now.exists -eq $initial.exists) -and ($now.sha256 -eq $initial.sha256) -and ($now.mtime_utc_ticks -eq $initial.mtime_utc_ticks)
    $cacheRestore[$k]=[ordered]@{changed=!$same;before=$initial;trial_end=$now}
    if(!$same){
        if(Get-Process -Name SkyrimSE -ErrorAction SilentlyContinue){throw 'Game running'}
        if($now.exists){
            $target="$held\final-cache-$k.bin"
            if(Test-Path -LiteralPath $target){throw 'Held cache exists'}
            Move-Item -LiteralPath $cp[$k] -Destination $target
            if((Get-Digest $target) -ne $now.sha256){throw "Cache move failed: $k"}
        }
        if($initial.exists){
            if((Get-Digest "$bak\cache-$k.bin") -ne $initial.sha256){throw "Cache backup changed: $k"}
            [IO.File]::Copy("$bak\cache-$k.bin",$cp[$k],$false)
            [IO.File]::SetLastWriteTimeUtc($cp[$k],[datetime]::new($initial.mtime_utc_ticks,[DateTimeKind]::Utc))
        }
        $restored=Get-FileState $cp[$k]
        if($restored.exists -ne $initial.exists -or $restored.sha256 -ne $initial.sha256 -or $restored.mtime_utc_ticks -ne $initial.mtime_utc_ticks){throw "Cache not restored: $k"}
        $cacheRestore[$k].restored=$restored
    }
}
$optional="ActiveStartupSuite.Loader.log"
$target="$logdir\$optional"
$prior=Read-Record "$t\optional-before.json"
$current=Get-FileState $target
if($current.exists -and (!$prior.exists -or $current.sha256 -ne $prior.sha256 -or $current.mtime_utc_ticks -ne $prior.mtime_utc_ticks)){
    if(!(Test-Path "$t\B1\logs\$optional")){[IO.File]::Copy($target,"$t\final\logs\$optional",$false);$copy="$t\final\logs\$optional"}else{$copy="$t\B1\logs\$optional"}
    if((Get-Digest $copy) -ne $current.sha256){throw 'Optional log drift'}
    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($target,'OnlyErrorDialogs','SendToRecycleBin')
}
if($prior.exists -and !(Test-Path $target)){
    if((Get-Digest "$bak\$optional") -ne $prior.sha256){throw 'Changed optional backup'}
    [IO.File]::Copy("$bak\$optional",$target,$false)
    [IO.File]::SetLastWriteTimeUtc($target,[datetime]::new($prior.mtime_utc_ticks,[DateTimeKind]::Utc))
}
$after=Get-FileState $target
if($after.exists -ne $prior.exists -or $after.sha256 -ne $prior.sha256 -or $after.mtime_utc_ticks -ne $prior.mtime_utc_ticks){throw 'Restore optional log'}
Write-Record "$t\optional-after.json" $after
$delta=Get-IniDelta
$launches=@(Get-ChildItem -LiteralPath $t -Directory | Where-Object {Test-Path -LiteralPath "$($_.FullName)\launch.json"}).Count
$delta.launches=$launches
if($delta.delta -ne $launches){throw "MO2 counter delta $($delta.delta) does not match launches $launches"}
Assert-Idle
if(!$delta.only_counter -or $delta.sha256 -ne (Get-Digest $cfg)){throw 'Unverified INI delta'}
$bytes=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes("$bak\ModOrganizer.ini.dpapi"),$null,'CurrentUser')
[IO.File]::WriteAllBytes($cfg,$bytes)
[IO.File]::SetLastWriteTimeUtc($cfg,[datetime]::new($baseline.cfgTicks,[DateTimeKind]::Utc))
$delta.exact=((Get-Digest $cfg) -eq $baseline.ini.sha256 -and (Get-Item $cfg).LastWriteTimeUtc.Ticks -eq $baseline.cfgTicks)
if(!$delta.exact){throw 'Failed exact INI restore'}
$after=Get-Crashes
$new=@($after.Keys | Where-Object {$after[$_] -ne $baseline.crashes[$_]})
$tAfter=Get-TulliusAll
$tChanged=@($tAfter.Keys | Where-Object {$tAfter[$_] -ne $baseline.tullius[$_]})
$nowSaves=Get-SaveListing
$saveDrift=@(@($nowSaves.Keys)+@($baseline.saves.Keys) | Sort-Object -Unique | Where-Object {$nowSaves[$_] -ne $baseline.saves[$_]})

& "$t\support\protect.ps1" -Name @ROUND@ -Action restore
python -B -X utf8 "$t\check.py" after
$snapshotOk=($LASTEXITCODE -eq 0)
git -C (Split-Path (Split-Path $t)) status --short --branch | Set-Content -LiteralPath "$t\git-after.txt" -Encoding utf8NoBOM
$gitSame=((Get-Digest "$t\git-before.txt") -eq (Get-Digest "$t\git-after.txt"))
$state=[ordered]@{
    time=(Get-Date -Format o);aborted=[bool]$Abort;ini=$delta;ime=(Get-FileState $ime);caches=$cacheRestore
    suite_log=(Get-FileState $suitePath);recycled_deployment_at_finish=$recycled;run_files=$runFiles;new_crashes=$new;tullius_changed=$tChanged
    save_drift=$saveDrift;saves_count=$nowSaves.Count;deployment_absent=$true;snapshot_unchanged=$snapshotOk;git_status_unchanged=$gitSame
    snapshot_sha256=$(if(Test-Path -LiteralPath "$t\invariants-after.json"){Get-Digest "$t\invariants-after.json"}else{$null})
}
Write-Record "$t\final.json" $state
Write-Output "FINAL snapshot=$snapshotOk git=$gitSame ini_delta=$($delta.delta) only_counter=$($delta.only_counter) crashes=$($new.Count) tullius_count=$($tChanged.Count) save_drift=$($saveDrift.Count) caches_changed=$(@($cacheRestore.Keys | Where-Object {$cacheRestore[$_].changed}) -join ',')"
if(!$snapshotOk -or $saveDrift.Count -or $new.Count -or !$delta.only_counter){throw 'Review final state before release'}
Assert-Idle
$rel=powershell.exe -NoProfile -File $lock release -Id $lease -Restored | ConvertFrom-Json
if($LASTEXITCODE -or !$rel.released){throw "Lease release failed ($($rel.exit))"}
$status=Get-LockState
$session=powershell.exe -NoProfile -File $db Status | ConvertFrom-Json
Write-Record "$t\lock-after.json" $status
Write-Record "$t\session-after.json" $session
if($status.locked -or $session.locked -or $session.running.Count -or @(Get-Process -Name $procs -ErrorAction SilentlyContinue).Count){throw 'Check post-release state'}
Write-Output "RELEASED locked=$($status.locked) running=$($session.running.Count)"
