param([Parameter(Mandatory)][ValidateSet('B1')][string]$Tag,
    [ValidateSet('All','Run','Integrity','QuitCollect')][string]$Action='All',
    [switch]$LoadProbe)
. "$PSScriptRoot\common.ps1"
$script:useCandidate=$true
$lease=Update-Lease
$d="$t\$Tag"
$custom=$Tag.StartsWith('B')
$index=[array]::IndexOf($tags,$Tag)
function Get-ValidatedProbe($s) {
    $probe=powershell.exe -NoProfile -File $db Probe -Profile $prof -LockId $lease -Mo2ProcessId $s.mo_pid -ExpectedGame $s.gameStamp -Readiness | ConvertFrom-Json
    if($LASTEXITCODE -or $probe.status -ne 'connected' -or $probe.gameStamp -cne $s.gameStamp -or
        $probe.mo2ProcessId -ne $s.mo_pid -or $probe.gameProcessId -ne $s.game_pid -or $probe.port -ne $s.port){throw 'Probe ownership mismatch'}
    return $probe
}
function Test-Ready($pr){
    return ($pr.atMainMenu -and $pr.controlsReady -and $pr.inputReady -and $pr.messageBoxOpen -eq $false -and
        ('Main Menu' -in $pr.openMenus) -and ('Loading Menu' -notin $pr.openMenus))
}
function Start-TrialRun {
    Assert-Idle
    if($index -gt 0 -and !(Test-Path -LiteralPath "$t\$($tags[$index-1])\complete.json")){throw 'Incomplete prior run'}
    if(Test-Path -LiteralPath $d){throw 'Run folder already exists'}
    $desk=python -B -X utf8 "$t\check.py" desktop
    if($LASTEXITCODE){throw 'Wrong launch desktop'}
    $null=New-Item -ItemType Directory -Path $d,"$d\logs"
    Write-Record "$d\crashes-before.json" (Get-Crashes)
    Write-Record "$d\tullius-before.json" (Get-TulliusAll)
    $payload=[ordered]@{}
    if($index -eq 0){
        Confirm-Mode $false
        Assert-Idle
        foreach($n in $files.Keys){
            if((Get-Digest "$t\staging\$n") -cne $files[$n]){throw "Staging changed: $n"}
            if(Get-Process -Name SkyrimSE,ModOrganizer -ErrorAction SilentlyContinue){throw 'Game or MO2 running'}
            [IO.File]::Copy("$t\staging\$n","$dest\$n",$false)
        }
    }
    Confirm-Mode $custom
    if($custom){foreach($n in $files.Keys){$payload[$n]=Get-Digest "$dest\$n"}}
    $invariants=Read-Record "$t\invariants-before.json"
    $unchanged=[ordered]@{}
    foreach($n in $invariants.providers_in_priority_order.Keys){
        $p=$invariants.providers_in_priority_order[$n][0]
        if(!$providers){
            $providers=@{}
            foreach($line in Get-Content "$pf\modlist.txt" -Encoding utf8){if($line.StartsWith('+')){$providers[(Get-Fingerprint $line.Substring(1))]="$root\mods\$($line.Substring(1))\SKSE\Plugins"}}
            $providers[(Get-Fingerprint 'overwrite')]=$dest
            $providers[(Get-Fingerprint 'Data')]="$root\Stock Game\Data\SKSE\Plugins"
        }
        $path=Join-Path $providers[$p.provider] $n
        $unchanged[$n]=Get-Digest $path
        if($unchanged[$n] -ne $p.sha256){throw "Provider drift: $n"}
    }
    Write-Record "$d\deployment.json" ([ordered]@{desktop=$desk;stock_usvfs=(!$script:useCandidate);stock_rootbuilder=$true;payload=$payload;providers=$unchanged;caches=Get-Caches})
    $history=@()
    do {
        $sample = python -B -m startup.mo2native.preflight | ConvertFrom-Json -AsHashtable -DateKind String
        if(!$sample -or $LASTEXITCODE -notin 0,2){throw "System CPU measurement failed"}
        Write-Output "SYSTEM cores=$($sample.background_cores)"
        Write-Record "$d\bgload-launch.json" $sample
        $history+=,(Read-Record "$d\bgload-launch.json")
        Write-Record "$d\bgload-history.json" ([ordered]@{samples=$history})
        if($history[-1].within_two_cores){break}
        if($history.Count -ge 24){throw "Background load still above two cores"}
        Start-Sleep -Seconds 5
        $null=Update-Lease
    }while($true)
    Assert-Idle
    $cpu=(Get-CimInstance Win32_Processor).LoadPercentage
    $pyCnt=@(Get-Process python* -ErrorAction SilentlyContinue).Count
    Confirm-Headroom
    $mem=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $headroom=($mem.CommitLimit-$mem.CommittedBytes)/1GB
    if($headroom -lt 45){throw 'Commit limit'}
    Write-Record "$d\memory.json" ([ordered]@{gib=$headroom;time=(Get-Date -Format o)})
    if($unchanged['po3_keyworditemdistributor.dll'] -ne 'E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE'){throw 'KID changed'}
    if($unchanged['fastercelllookup.dll'] -ne 'D254A8040307E7EB54AA27496578C765CE26075042F65169281E629827F1EEFD' -or $unchanged['fastercelllookup.ini'] -ne '29DB0DF628325816E79533186AC4078B5CF5F1C1DFA6EC5053969CDC230E87FC' -or $unchanged['openanimationreplacer.dll'] -ne 'A433CF83AF7878DCAD14177FD6FF209FBE5DBA5059741F18B4DF82E24400AF4E'){throw 'Provider drift'}
    $launch=powershell.exe -NoProfile -File $db Start -Profile $prof -LockId $lease | ConvertFrom-Json
    if($LASTEXITCODE -ne 0 -or !$launch.mo2ProcessId -or $launch.profile -ne $prof){throw 'MO2 Start failed; inspect before acting'}
    $mo=Get-Process -Id $launch.mo2ProcessId
    $rec=[ordered]@{tag=$Tag;profile=$prof;mo_pid=$mo.Id;mo=$mo.StartTime.ToString('o');cpu_at_launch=$cpu;python_procs=$pyCnt}
    Write-Record "$d\launch.json" $rec
    Write-Output "$Tag MO2 start=$($rec.mo) pid=$($mo.Id) payload=$($payload.Count) cpu=$cpu% python=$pyCnt"
    $limit=(Get-Date).AddSeconds(120)
    do {
        if($mo.HasExited){throw 'MO2 exited before connection'}
        $s=powershell.exe -NoProfile -File $db Probe -Profile $prof -LockId $lease -Mo2ProcessId $mo.Id | ConvertFrom-Json
        if($LASTEXITCODE){throw 'First probe failed'}
        if($s.status -eq 'connected'){break}
        if((Get-Date) -gt $limit){throw 'Timeout during connection'}
        Start-Sleep -Milliseconds 1500
    }while($true)
    if(!$s.gameStamp -or $s.mo2ProcessId -ne $mo.Id -or $s.profile -ne $prof){throw 'Could not verify first connection'}
    $g=Get-Process -Id $s.gameProcessId
    $rec.game_pid=$g.Id
    $rec.game=$g.StartTime.ToString('o')
    $rec.gameStamp=$s.gameStamp
    $rec.port=$s.port
    $rec.connected_at=Get-Date -Format o
    Write-Record "$d\session.json" $rec
    $observer=(Resolve-Path 'startup/dispatch/observe.py').ProviderPath
    $script:arrival=Start-Process -FilePath (Get-Command python.exe).Source -WindowStyle Hidden -PassThru -ArgumentList ('-B -X utf8 "{0}" "{1}" "{2}"' -f $observer,$logdir,$d) -RedirectStandardOutput "$d/observe.txt" -RedirectStandardError "$d/observe.err"
    $desktops=[ordered]@{}
    foreach($p in $mo,$g){
        $ids=@($p.Threads | ForEach-Object Id)
        $desktops[$p.Name]=python -B -X utf8 "$t\check.py" desktop @ids
        if($LASTEXITCODE -or $p.SessionId -ne (Get-Process -Id $PID).SessionId){throw 'Desktop check failed'}
    }
    Write-Record "$d\desktops.json" $desktops
    Write-Output "$Tag connected game=$($g.Id) MO2=$($desktops['ModOrganizer']) game=$($desktops['SkyrimSE'])"
}
function Wait-TrialMenu {
    $sess=Read-Record "$d\session.json"
    $g=Get-Process -Id $sess.game_pid
    $gStart=[DateTimeOffset]::Parse($sess.game).LocalDateTime
    $moStart=[DateTimeOffset]::Parse($sess.mo).LocalDateTime
    $typ="$logdir\zzzz_TypeMode.log"
    $until=(Get-Date).AddSeconds(480)
    do {
        $g.Refresh()
        if($g.HasExited){throw 'Game exited before readiness'}
        if((Test-Path -LiteralPath $typ) -and (Get-Item -LiteralPath $typ).LastWriteTime -ge $gStart -and
            (Select-String -LiteralPath $typ -Pattern 'Loading Menu is Closed' -Quiet)){break}
        if((Get-Date) -gt $until){throw 'Timeout before Loading Menu is Closed'}
        Start-Sleep -Milliseconds 500
    }while($true)
    $menuUntil=(Get-Date).AddSeconds(30)
    do {
        $check=Get-ValidatedProbe $sess
        if(Test-Ready $check){break}
        if((Get-Date) -gt $menuUntil){throw 'Timeout waiting for menu inputs'}
        Start-Sleep -Milliseconds 400
    }while($true)
    $readyAt=Get-Date
    if(!$script:arrival.WaitForExit(5000) -or $script:arrival.ExitCode){Write-Warning "Inspect observer"}
    $timing=[ordered]@{
        tag=$Tag;cpu_at_launch=$sess.cpu_at_launch;python_procs=$sess.python_procs
        mo_to_game_sec=[Math]::Round(($gStart-$moStart).TotalSeconds,3)
        game_to_ready_sec=[Math]::Round(($readyAt-$gStart).TotalSeconds,3)
        mo_to_ready_sec=[Math]::Round(($readyAt-$moStart).TotalSeconds,3)
        ready_at=$readyAt.ToString('o')
    }
    Write-Record "$d\timing.json" $timing
    Write-Record "$d\readiness.json" ($check | Select-Object status,profile,mo2ProcessId,gameProcessId,atMainMenu,openMenus,messageBoxOpen,controlsReady,keyboardReady,inputReady,inputTool)
    $null=New-Item -ItemType Directory -Path "$d\ready" -Force
    foreach($ln in @($suiteLog)){
        $p="$logdir\$ln"
        if((Test-Path -LiteralPath $p) -and (Get-Item -LiteralPath $p).LastWriteTime -ge $gStart){
            $src=[IO.File]::Open($p,'Open','Read','ReadWrite,Delete')
            try{$dst=[IO.File]::Create("$d\ready\$ln");try{$src.CopyTo($dst)}finally{$dst.Dispose()}}finally{$src.Dispose()}
        }
    }
    pwsh -NoProfile -File "$t\bgload.ps1" -OutPath "$d\bgload-ready.json"
    Write-Output "$Tag MENU_OK mo_to_game=$($timing.mo_to_game_sec) game_to_ready=$($timing.game_to_ready_sec) mo_to_ready=$($timing.mo_to_ready_sec)"
}
function Invoke-Integrity {
    if(!$LoadProbe){throw 'Integrity runs only in B1; A2 runs the load probe'}
    $sess=Read-Record "$d\session.json"
    if(!(Test-Path -LiteralPath "$d\timing.json")){throw 'Boot timing first'}
    $steps=@(@('menu'),@('load-settle',$env:SPS_HARNESS_SAVE,'35'))
    
    foreach($step in $steps){
        $null=Get-ValidatedProbe $sess
        $null=Update-Lease
        $args2=@("$t\integrity.py",$step[0],$sess.port,$d)+@($step | Select-Object -Skip 1)
        python -B -X utf8 @args2
        if($LASTEXITCODE){throw "Integrity step failed: $($step[0])"}
    }
    Write-Record "$d\integrity-done.json" ([ordered]@{time=(Get-Date -Format o);steps=$steps.Count})
}
function Stop-OwnGame([bool]$requireMenu) {
    $sess=Read-Record "$d\session.json"
    if(Test-Path -LiteralPath "$d\quit.json"){throw 'Quit already sent'}
    $pr=Get-ValidatedProbe $sess
    if($requireMenu -and !(Test-Ready $pr)){throw 'Game is no longer at main menu'}
    Write-Record "$d\quit.json" ([ordered]@{time=(Get-Date -Format o);command='qqq';pid=$pr.gameProcessId;owned=$true;atMainMenu=$pr.atMainMenu;openMenus=$pr.openMenus})
    try {
        $null=Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$($pr.port)/api/tool/console" -NoProxy -MaximumRedirection 0 -ContentType 'application/json' -Body '{"command":"qqq"}' -TimeoutSec 5
    }catch{Write-Output 'Checking process exit after console disconnect'}
}
function Save-TrialEvidence([bool]$failed) {
    $sess=Read-Record "$d\session.json"
    $moStart=[DateTimeOffset]::Parse($sess.mo)
    $gStart=[DateTimeOffset]::Parse($sess.game)
    $until=(Get-Date).AddSeconds(120)
    do {
        $alive=@(Get-Process -Name $procs -ErrorAction SilentlyContinue)
        if(!$alive.Count){break}
        if((Get-Date) -gt $until){throw "Timeout waiting for shutdown: $($alive.Name -join ',')"}
        Start-Sleep -Seconds 1
    }while($true)
    Start-Sleep -Seconds 2
    Assert-Idle
    $rb=$null
    foreach($line in (Select-String -LiteralPath "$root\logs\mo_interface.log" -SimpleMatch '[RootBuilder] Clear complete!')){
        if($line.Line -match '^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}) '){
            $at=[datetimeoffset]::ParseExact($Matches[1]+'Z','yyyy-MM-dd HH:mm:ss.fffK',[cultureinfo]::InvariantCulture)
            if($at -ge $moStart -and $at -le [DateTimeOffset]::Now){$rb=$line.Line}
        }
    }

    $archive=[ordered]@{}
    foreach($ln in ($vanillaLogs+@($suiteLog)+$legacyLogs)){
        $p="$logdir\$ln"
        $state=Get-FileState $p
        $state.current=$state.exists -and $state.mtime_utc_ticks -ge $gStart.UtcTicks
        if($state.current -and $ln -in @($suiteLog,'ActiveStartupSuite.Loader.log','skse64.log','LoadAccel.log','Modex.log','po3_KeywordItemDistributor.log','OpenAnimationReplacer.log','FasterCellLookup.log')){
            $target="$d\logs\$ln"
            if($ln -ne 'skse64.log' -and (Select-String -LiteralPath $p -Pattern '[A-Za-z]:[\\/]|/Users/' -Quiet)){throw "Review private log $ln"}
            if($ln -eq 'skse64.log'){
                $protected=[Security.Cryptography.ProtectedData]::Protect([IO.File]::ReadAllBytes($p),$null,'CurrentUser')
                [IO.File]::WriteAllBytes("$target.dpapi",$protected)
                $archive[$ln]=$state
                continue
            }
            if(!(Test-Path -LiteralPath $target)){[IO.File]::Copy($p,$target,$false)}
            if((Get-Digest $target) -ne $state.sha256){throw "Log copy failed: $ln"}
        }
        $archive[$ln]=$state
    }
    Write-Record "$d\logs.json" $archive
    python -B -X utf8 -c "import sys;from pathlib import Path;from datetime import datetime;from startup.oar.capture_oarfcl import archive, LOGS,FCL,load,encode;p=Path(sys.argv[1]);skse,h=archive(p,datetime.fromisoformat(load(p/'session.json')['game']).timestamp(),LOGS+(FCL,'ActiveStartupSuite.Loader'));(p/'hashes.json').write_bytes(encode(h))" $d
    $liveResult=$LASTEXITCODE
    $savesCopied=[ordered]@{}
    if($index -eq 0){
        foreach($n in $saveFiles){
            $p="$saves\$n"
            if(Test-Path -LiteralPath $p){
                if(!(Test-Path -LiteralPath "$d\$n")){[IO.File]::Copy($p,"$d\$n",$false)}
                if((Get-Digest "$d\$n") -ne (Get-Digest $p)){throw "Save archive failed: $n"}
                $savesCopied[$n]=Get-FileState $p
            }
        }
    }
    $startCrashes=Read-Record "$d\crashes-before.json"
    $endCrashes=Get-Crashes
    $new=@($endCrashes.Keys | Where-Object {$endCrashes[$_] -ne $startCrashes[$_]})
    $tb=Read-Record "$d\tullius-before.json"
    $ta=Get-TulliusAll
    $tchanged=@($ta.Keys | Where-Object {$ta[$_] -ne $tb[$_]})
    $baseSaves=(Read-Record "$t\baseline.json").saves
    $nowSaves=Get-SaveListing
    $saveDrift=@(@($nowSaves.Keys)+@($baseSaves.Keys) | Sort-Object -Unique | Where-Object {$_ -notin @($saveFiles | ForEach-Object {Get-Fingerprint $_}) -and $nowSaves[$_] -ne $baseSaves[$_]})
    $post=[ordered]@{tag=$Tag;failed=$failed;closed_at=(Get-Date -Format o);rootbuilder_clear=[bool]$rb;processes=0;new_crashes=$new;
        tullius_changed=$tchanged;saves_archived=$savesCopied;unexpected_save_changes=$saveDrift;ini=(Get-IniDelta);caches=Get-Caches}
    Write-Record "$d\shutdown.json" $post
    $legacyTouched=@($legacyLogs | Where-Object {$archive[$_].current})
    $recovered=Restore-RunFiles $Tag
    if($index -eq ($tags.Count-1) -or $failed){
        $recovered.deployment=@()
        foreach($n in $files.Keys){
            if(Test-Path -LiteralPath "$dest\$n"){$recovered.deployment+=,(Remove-ToRecycleBin "$dest\$n" $files[$n])}
        }
        Confirm-Mode $false
    }else{Confirm-Mode $custom}
    Write-Record "$d\restore.json" $recovered
    $suiteCurrent=$archive[$suiteLog].current
    $ok=@($vanillaLogs | Where-Object {$archive[$_].current}).Count
    Write-Output "$Tag COLLECT idle=true rb_clear=$([bool]$rb) crashes=$($new.Count) tullius_count=$($tchanged.Count) suite_log=$suiteCurrent legacy_logs_touched=$($legacyTouched.Count) common_logs=$ok saves_archived=$($savesCopied.Count) save_drift=$($saveDrift -join ',') ini_counter=$($post.ini.delta) only_counter=$($post.ini.only_counter) recycled=$(@($recovered.saves | Where-Object {$_}).Count+@($recovered.deployment | Where-Object {$_}).Count)"
    if(!$rb){throw 'Check RootBuilder clearance for current run'}
    if($new.Count){throw 'New crash evidence'}
    if($saveDrift.Count){throw 'Unexpected save directory change'}
    if($legacyTouched.Count){throw 'Legacy standalone log written'}
    if($suiteCurrent -ne $custom){throw 'Suite log presence does not match condition'}
    $launches=@(Get-ChildItem -LiteralPath $t -Directory | Where-Object {Test-Path -LiteralPath "$($_.FullName)\launch.json"}).Count
    if(!$post.ini.only_counter -or $post.ini.delta -ne $launches){throw "Unexpected MO2 delta (launches=$launches)"}
    if($liveResult){throw "live checks failed"}
    if($failed){throw 'Run failed; evidence collected'}
    Write-Record "$d\complete.json" ([ordered]@{tag=$Tag;ready=$true;timeout=$false;crashes=$new.Count;suite_log=$suiteCurrent;common_logs=$ok;stock_restored=($index -eq ($tags.Count-1))})
}
function Invoke-Emergency($err) {
    Write-Output "$Tag FAILED: $err"
    Write-Record "$d\failure.json" ([ordered]@{time=(Get-Date -Format o);action=$Action;error=(Get-Fingerprint ([string]$err))})
    if(Test-Path -LiteralPath "$d\session.json"){
        $g=Get-Process -Name SkyrimSE -ErrorAction SilentlyContinue
        if($g -and !(Test-Path -LiteralPath "$d\quit.json")){
            try{Stop-OwnGame $false}catch{Write-Output "Emergency quit refused: $_"}
        }
        if(!(Test-Path "$d\shutdown.json")){Save-TrialEvidence $true}
    }
}
try {
    if($Action -in 'All','Run'){Start-TrialRun; Wait-TrialMenu}
    $inWorld=($Tag -eq 'B1') -or $LoadProbe
    if($Action -eq 'Integrity' -or ($Action -eq 'All' -and $inWorld)){Invoke-Integrity}
    if($Action -in 'All','QuitCollect'){
        Stop-OwnGame (!$inWorld)
        Save-TrialEvidence $false
    }
} catch {
    $err=$_
    Invoke-Emergency $err
    throw $err
}
