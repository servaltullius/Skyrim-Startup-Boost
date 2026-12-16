param([string]$Name,[ValidateSet('setup','install','restore','archive','smoke86','smoke64','toolrestore')]$Action)
$ErrorActionPreference='Stop'
. ".local/opt2p1$Name/common.ps1"
$lease=Update-Lease
Assert-Idle
$idMap=Read-Record "verification/usvfsOptional2p/revision1/identity.json"
$bin=$env:SPS_HARNESS_USVFS
$toolDir="$root\TOOLS\SSEEdit (4.1.5)"
$toolLog="$toolDir\SSEEdit_log.txt"
if($Action -eq 'setup'){
    Confirm-Stock
    $prior=[ordered]@{}
    foreach($n in $idMap.Keys){
        $prior[$n]=Get-FileState "$root\$n"
        if($prior[$n].sha256 -ne $idMap[$n].stock.sha256 -or (Get-Digest "$bin\$n") -ne $idMap[$n].candidate.sha256){throw "Unexpected binary $n"}
        [IO.File]::Copy("$root\$n","$bak\$n",$false)
        if((Get-Digest "$bak\$n") -ne $prior[$n].sha256){throw 'Bad backup'}
        Add-TrialRecord "$root\$n" "$bak\$n" 'Restore original alpha.9 component'
    }
    Write-Record "$t\stock.json" $prior
    return
}
if($Action -in 'install','restore'){
    $prior=Read-Record "$t\stock.json"
    foreach($n in $idMap.Keys){
        if((Get-Digest "$bak\$n") -ne $idMap[$n].stock.sha256 -or (Get-Digest "$bin\$n") -ne $idMap[$n].candidate.sha256){throw 'Changed backup or candidate'}
        if((Get-Digest "$root\$n") -notin @($idMap[$n].stock.sha256,$idMap[$n].candidate.sha256)){throw 'Unknown user change'}
    }
    $useCandidate=$Action -eq 'install'
    if($useCandidate){$from=$bin}else{$from=$bak}
    Assert-Idle
    $result=[ordered]@{}
    foreach($n in $idMap.Keys){
        if((Get-Digest "$root\$n") -ne (Get-Digest "$from\$n")){
            [IO.File]::Copy("$from\$n","$root\$n",$true)
        }
        if(!$useCandidate){[IO.File]::SetLastWriteTimeUtc("$root\$n",[datetime]::new($prior[$n].mtime_utc_ticks,[DateTimeKind]::Utc))}
        $result[$n]=Get-FileState "$root\$n"
    }
    Confirm-Stock
    Write-Record "$t\$Action.json" $result
    Write-Output "4-file $Action verified"
    return
}
if($Action -eq 'archive'){
    $launch=Read-Record "$t\B1\launch.json"
    $matches2=@(Get-ChildItem "$root\logs" -Filter 'usvfs-*.log' | Where-Object {$_.LastWriteTimeUtc -ge [DateTimeOffset]::Parse($launch.mo).UtcDateTime -and (Select-String -LiteralPath $_.FullName -SimpleMatch "initialized in process $($launch.mo_pid)" -Quiet)})
    if($matches2.Count -ne 1){throw 'No unique VFS log'}
    [IO.File]::Copy($matches2[0].FullName,"$t\B1\usvfs.log",$false)
    if((Get-Digest $matches2[0].FullName) -ne (Get-Digest "$t\B1\usvfs.log")){throw 'Archive drift'}
    return
}
