# Dot-sourced only by the isolated public trial.
function Start-ProfileCopy {
    Assert-Idle
    if(!(Test-Path "$t/verified-backup.json")){throw 'Source saves not backed up'}
    foreach($flag in 'LocalSaves','LocalSettings'){
        $flags=@(Select-String -LiteralPath "$pf/settings.ini" -Pattern "^\s*$flag\s*=")
        if($flags.Count -ne 1 -or $flags[0].Line -cne "$flag=true"){throw "Missing or duplicate $flag"}
    }
    foreach($folder in "$root/profiles","$root/mods",$pf,$saves,$held){
        if((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unsafe folder'}
    }
    python -B -m startup.suite.harness.clone audit $pf $t $logdir
    if($LASTEXITCODE){throw 'Global checks failed'}
    $archive=Join-Path (Split-Path $env:SPS_HARNESS_BACKUP) 'diagnostics'
    python -B -m startup.suite.harness.diagnostics before $t $archive $root $logdir
    if($LASTEXITCODE){throw 'Diagnostic archive failed'}
    foreach($path in @($logdir,$tullius,"$root/overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg","$root/logs")){
        Add-TrialRecord $path "$t/diagnostic-backup.json" "Recover rotated logs from $archive"
    }
    Add-AbsentRecord $clone 'profile-copy' 'Move isolated session to held after exit'
    Add-AbsentRecord $modDir 'core-copy' 'Move original trial mod to held after exit'
    python -B -m startup.suite.harness.clone $pf $clone "$env:SPS_HARNESS_BACKUP" $t $modName $slot
    if($LASTEXITCODE){throw 'Copy verification failed'}
    Write-Record "$t/owned-clone.json" @{path=$clone;created=(Get-Item -LiteralPath $clone).CreationTimeUtc.Ticks}
    $new=New-Item -ItemType Directory -Path $modDir -ErrorAction Stop
    Write-Record "$t/owned-mod.json" @{path=$modDir;created=$new.CreationTimeUtc.Ticks}
    $null=New-Item -ItemType Directory -Path $dest
    foreach($n in $files.Keys){
        if(Test-Path -LiteralPath "$root/overwrite/SKSE/Plugins/$n"){throw 'Overwrite conflict'}
    }
    if($removed){
        foreach($n in $files.Keys){[IO.File]::Copy("$t/staging/$n","$dest/$n",$false)}
        Confirm-Mode $true
        $list="$clone/modlist.txt"
        $original=[IO.File]::ReadAllBytes("$pf/modlist.txt")
        if((Get-Content -LiteralPath $list)[1] -ne "+$modName"){throw 'Unexpected modlist'}
        [IO.File]::WriteAllBytes($list,$original)
        if((Get-Digest $list) -ne (Get-Digest "$pf/modlist.txt")){throw 'Removal failed'}
        [IO.Directory]::Move($modDir,"$held/removed-mod")
        Confirm-Mode $false
    }
}
function Assert-TrialFolder([string]$path,[string]$owner) {
    $entry=Get-Item -LiteralPath $path -Force
    $proof=Read-Record "$t/owned-$owner.json"
    if($entry.LinkType -or !$entry.PSIsContainer -or $proof.path -cne $path -or $proof.created -ne $entry.CreationTimeUtc.Ticks){
        throw "Not a verified trial directory: $owner"
    }
}
function Stop-ProfileCopy {
    Assert-Idle
    if(Test-Path "$t/diagnostic-backup.json"){
        $archive=Join-Path (Split-Path $env:SPS_HARNESS_BACKUP) 'diagnostics'
        python -B -m startup.suite.harness.diagnostics recover $t $archive $root $logdir
        if($LASTEXITCODE){throw 'Diagnostic recovery failed'}
    }
    if(Test-Path -LiteralPath $modDir){
        Assert-TrialFolder $modDir 'mod'
        [IO.Directory]::Move($modDir,"$held/installed-mod")
    }
    if(Test-Path -LiteralPath $clone){
        Assert-TrialFolder $clone 'clone'
        [IO.Directory]::Move($clone,"$held/profile")
    }
    if((Test-Path $modDir) -or (Test-Path $clone)){throw 'Temporary profile or mod remained'}
    python -B -m startup.suite.harness.clone audit $pf $t $logdir
    if($LASTEXITCODE){throw 'Source profile or global save/INI drift'}
}
