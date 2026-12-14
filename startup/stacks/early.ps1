# Run beside the controlled launch. Both PIDs must belong to this test.
# Profile only the two processes started here. Do not start another instance.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Folder,
      [Parameter(Mandatory)][string]$Root,
      [Parameter(Mandatory)][string]$Profile,
      [Parameter(Mandatory)][string]$Diagnostics,
      [Parameter(Mandatory)][string]$CpuSettings,
      [switch]$FollowLoader)
$ErrorActionPreference='Stop'
function Read-NewMark([string]$file,[int]$seconds) {
    $until=(Get-Date).AddSeconds($seconds)
    $where=Join-Path $Folder $file
    do {
        if(Test-Path -LiteralPath $where -PathType Leaf){
            try{
                $data=Get-Content -LiteralPath $where -Raw -Encoding utf8|ConvertFrom-Json -DateKind String
                if($data){return $data}
            }catch{
                if((Get-Date) -gt $until){throw}
            }
        }
        Start-Sleep -Milliseconds 40
    }while((Get-Date) -lt $until)
    throw "Missing test mark $file"
}
function Get-Owned([int]$number,[string]$executable,[string]$stamp){
    $p=Get-Process -Id $number
    if(!$p -or $p.Path -ine $executable -or $p.StartTime.ToString('o') -cne $stamp -or $p.HasExited) {
        throw 'Identity check failed'
    }
    return $p
}
function Find-LaunchedGame($owner){
    # Require the complete live parent chain or the same MO2 launch log used by
    # DevBench, including the loader and the first game. Revalidate afterwards.
    $until=(Get-Date).AddSeconds(60)
    $loader=Join-Path $Root 'Stock Game\skse64_loader.exe'
    $game=Join-Path $Root 'Stock Game\SkyrimSE.exe'
    do{
        if($owner.HasExited){throw 'MO2 exited during collection'}
        $instances=@(Get-Process -Name SkyrimSE -ErrorAction SilentlyContinue)
        if($instances.Count -gt 1){throw 'Concurrent games'}
        if($instances.Count -eq 1){
            $p=$instances[0]
            if($p.Path -ine $game -or $p.StartTime -lt $owner.StartTime){throw 'Unexpected game'}
            $via=$p.Parent
            if($via -and $via.Path -ieq $loader -and $via.StartTime -ge $owner.StartTime -and
               $p.StartTime -ge $via.StartTime -and !$via.HasExited){
                $moParent=$via.Parent
                if($moParent -and $moParent.Id -eq $owner.Id -and $moParent.StartTime -eq $owner.StartTime -and
                   $moParent.Path -ieq $owner.Path -and !$owner.HasExited -and !$p.HasExited){
                    return [pscustomobject]@{pid=$p.Id;started=$p.StartTime.ToString('o');via=$via.Id;method='parent'}
                }
            }
            $logs=Get-ChildItem -LiteralPath (Join-Path $Root 'logs') -File -Filter 'usvfs-*.log' |
                Where-Object {$_.CreationTime -ge $owner.StartTime -and $_.CreationTime -le $p.StartTime}
            foreach($file in $logs){
                $lines=@(Get-Content -LiteralPath $file.FullName -Encoding utf8 -TotalCount 1024)
                if(!$lines.Count -or $lines[0] -notmatch ('initialized in process {0}$' -f $owner.Id)){continue}
                $idLoader=0
                foreach($line in $lines){
                    if($line -match ([regex]::Escape($loader+':')+'([0-9]+)\b')){
                        if($idLoader -and $idLoader -ne [int]$Matches[1]){throw 'Multiple loaders'}
                        $idLoader=[int]$Matches[1]
                    }
                    if($line -match ([regex]::Escape($game+':')+'([0-9]+)\b')){
                        if(!$idLoader -or $p.Id -ne [int]$Matches[1] -or $owner.HasExited -or $p.HasExited){
                            throw 'Different launch in MO2 log'
                        }
                        return [pscustomobject]@{pid=$p.Id;started=$p.StartTime.ToString('o');via=$idLoader;method='launch_log'}
                    }
                }
            }
            if(Test-Path -LiteralPath (Join-Path $Folder 'connected.json')){break}
        }
        Start-Sleep -Milliseconds 25
    }while((Get-Date) -lt $until)
}
$since=Get-Date
if(Test-Path -LiteralPath "$Folder\launch.json"){throw 'Attach only to a new test'}
if(!(Test-Path -LiteralPath $Diagnostics -PathType Leaf) -or
   !(Test-Path -LiteralPath $CpuSettings -PathType Leaf)){throw 'Profiler unavailable'}
$launch=Read-NewMark 'launch.json' 75
if($launch.profile -cne $Profile -or [datetime]$launch.mo -lt $since.AddSeconds(-1)){throw 'Not the new test profile'}
$mo=Get-Owned $launch.mo_pid (Join-Path $Root 'ModOrganizer.exe') $launch.mo
$trial=[guid]::NewGuid().ToString('B')
$trial|Out-File -LiteralPath "$Folder\collector-id.txt" -Encoding ascii -NoClobber
$session=Join-Path $Folder 'cpu.diagsession'
$scratch=Join-Path $Folder 'collector-scratch'
if(Test-Path -LiteralPath $session){throw 'Previous session'}
$null=New-Item -ItemType Directory -Path $scratch
$record=[ordered]@{mo_pid=$mo.Id;mo=$launch.mo;start=(Get-Date -Format o)}
& $Diagnostics start $trial "/attach:$($mo.Id)" "/loadConfig:$CpuSettings" "/scratchLocation:$scratch" *> "$Folder\cpu-start.txt"
if($LASTEXITCODE){throw "VS start $LASTEXITCODE"}
try{
    $record.began=Get-Date -Format o
    $conn=if($FollowLoader){Find-LaunchedGame $mo}
    if($conn){$record.loader=$conn.via;$record.proof=$conn.method}
    else{$conn=Read-NewMark 'connected.json' 75}
    $g=Get-Owned $conn.pid (Join-Path $Root 'Stock Game\SkyrimSE.exe') $conn.started
    $null=Get-Owned $mo.Id (Join-Path $Root 'ModOrganizer.exe') $launch.mo
    if($g.StartTime -lt $mo.StartTime){throw 'Earlier game'}
    $record.pid=$g.Id
    $record.stamp=$conn.started
    & $Diagnostics update $trial "/attach:$($g.Id)" *> "$Folder\cpu-attached.txt"
    if($LASTEXITCODE){throw "VS update $LASTEXITCODE"}
    $record.added=Get-Date -Format o
    if($record.loader){
        $verified=Read-NewMark 'connected.json' 75
        if($verified.pid -ne $g.Id -or $verified.started -cne $conn.started){throw 'DevBench identity mismatch'}
        $record.confirmed=Get-Date -Format o
    }
    $menu=Read-NewMark 'menu.json' 180
    if($menu.pid -ne $g.Id -or !$menu.main -or !$menu.controlsReady -or !$menu.inputReady -or $menu.messageBoxOpen){throw 'Menu status'}
    $null=Get-Owned $conn.pid (Join-Path $Root 'Stock Game\SkyrimSE.exe') $conn.started
    $null=Get-Owned $mo.Id (Join-Path $Root 'ModOrganizer.exe') $launch.mo
    $record.complete=$true
}finally{
    $record.end=Get-Date -Format o
    & $Diagnostics stop $trial "/output:$session" *> "$Folder\cpu-stop.txt"
    if($LASTEXITCODE -or !(Test-Path -LiteralPath $session -PathType Leaf)){throw 'Verify VS profiler session completion'}
    $record.flushed=Get-Date -Format o
    $record.bytes=(Get-Item -LiteralPath $session).Length
    $record|ConvertTo-Json|Out-File -LiteralPath "$Folder\collector.json" -Encoding utf8NoBOM -NoClobber
}
"Recorded $($record.bytes) bytes for MO2 $($mo.Id), game $($g.Id)"
