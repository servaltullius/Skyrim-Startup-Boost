$ErrorActionPreference='Stop'
$t=$PSScriptRoot
$root=$env:SPS_HARNESS_MO2
$prof=$env:SPS_HARNESS_PROFILE
$pf="$root\profiles\$prof"
$dest="$root\overwrite\SKSE\Plugins"
$lock="$root\TOOLS\mo2-lock.ps1"
$db="$HOME\.agents\skills\skyrim-devbench\scripts\session.ps1"
$build=$env:SPS_HARNESS_SUITE
$purpose='Beta 2 opt2p1@ROUND@ + first load without saving'
$logdir=[Environment]::GetFolderPath('MyDocuments')+'\My Games\Skyrim Special Edition\SKSE'
$tullius="$root\overwrite\SKSE\Plugins\Tullius Ctd Logs"
$ime="$root\mods\SimpleIME-v2.2.1-140136-2-2-1-1776645991\interface\SimpleIME\SimpleIME.toml"
$cfg="$root\ModOrganizer.ini"
$saves="$pf\saves"
$bak="$t\backup"
$held="$t\held"
$procs='ModOrganizer','SkyrimSE','skse64_loader','usvfs_proxy_x64','usvfs_proxy_x86','SSEEdit','SSEEdit64','PGPatcher','pgtools','SSE-AT','BodySlide x64','Pandora Behaviour Engine+','Nemesis Unlimited Behavior Engine'
$files=[ordered]@{
    'ActiveStartupSuite.dll'='6BD1A0BC1E09EEFF7BE454B5F0362845A4AF5C426E0DE7F5A4FE861B4D0BB005'
    'ActiveStartupSuite.ini'='33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493'
}
$suiteLog='ActiveStartupSuite.log'
$legacyLogs='ActiveStartup.log','ActiveToolhelpFast.log','SkyrimChildWalk.log','SkyrimStartupPlacement.log','SkyrimStartupWait.log',
    'StartupD3DCache.log','StartupFontCache.log','StartupVMSync.log','SkyrimLoadTrace.log','SkyrimStartupForms.log'
$vanillaLogs='ActiveStartupSuite.Loader.log','skse64.log','FasterCellLookup.log','SkyPatcher.log','LoadAccel.log','EngineFixes.log','OpenAnimationReplacer.log',
    'po3_KeywordItemDistributor.log','po3_SpellPerkItemDistributor.log','zzzz_TypeMode.log','CommunityShaders.log','CrashLogger.log','CompassNavigationOverhaul.log','SkyrimUpscaler.log','Modex.log','PGLite.log'
$saveName='SPS_SuitePhase1_Verify'
$saveFiles=@('SPS_Settings_@ROUND@.ess','SPS_Settings_@ROUND@.skse')
$tags=@('B1')
Add-Type -AssemblyName Microsoft.VisualBasic

function Write-Record($path,$val) {
    $val | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $path -Encoding utf8NoBOM
}
function Read-Record($path) { Get-Content -LiteralPath $path -Raw | ConvertFrom-Json -AsHashtable -DateKind String }
function Get-Digest($path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash }
function Get-Fingerprint([string]$val) { [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($val))) }
function Get-FileState($path) {
    if(!(Test-Path -LiteralPath $path)){return [ordered]@{exists=$false}}
    $obj=Get-Item -LiteralPath $path -Force
    [ordered]@{exists=$true;bytes=$obj.Length;sha256=(Get-Digest $path);mtime_utc_ticks=$obj.LastWriteTimeUtc.Ticks}
}
function Get-CachePaths {
    [ordered]@{d3d="$env:LOCALAPPDATA\SkyrimStartup\D3DCache\startup-v1.bin"; fonts="$env:LOCALAPPDATA\SkyrimStartup\FontCache\fonts-v1.bin"}
}
function Get-Caches {
    $r=[ordered]@{}
    $c=Get-CachePaths
    foreach($k in $c.Keys){$r[$k]=Get-FileState $c[$k]}
    return $r
}
# Crash evidence only: SKSE crash logs and SkyrimDiag crash/hang/incident outputs.
function Get-Crashes {
    $result=[ordered]@{}
    foreach($f in Get-ChildItem -LiteralPath $logdir -File -Filter 'crash-*.log' -Force){
        $result['skse/'+(Get-Fingerprint $f.Name)]=[string]$f.LastWriteTimeUtc.Ticks+'-'+$f.Length
    }
    if(Test-Path -LiteralPath $tullius){
        foreach($f in Get-ChildItem -LiteralPath $tullius -File -Force){
            if($f.Name -match '(?i)(crash|hang|incident|secondfault|postexit)' -or $f.Extension -eq '.dmp'){
                $result['tullius/'+(Get-Fingerprint $f.Name)]=[string]$f.LastWriteTimeUtc.Ticks+'-'+$f.Length
            }
        }
    }
    return $result
}
function Get-TulliusAll {
    $result=[ordered]@{}
    if(Test-Path -LiteralPath $tullius){
        foreach($f in Get-ChildItem -LiteralPath $tullius -File -Force){$result[(Get-Fingerprint $f.Name)]=[string]$f.LastWriteTimeUtc.Ticks+'-'+$f.Length}
    }
    return $result
}
function Get-SaveListing {
    $r=[ordered]@{}
    foreach($f in Get-ChildItem -LiteralPath $saves -File -Force | Sort-Object Name){$r[(Get-Fingerprint $f.Name)]=[string]$f.Length+'-'+$f.LastWriteTimeUtc.Ticks}
    return $r
}
function Get-LockState {
    $s=powershell.exe -NoProfile -File $lock status | ConvertFrom-Json
    if($LASTEXITCODE -ne 0 -or $s.exit -ne 0){throw 'Lock status failed'}
    return $s
}
function Get-OurLease {
    $s=Get-LockState
    $mark=Read-Record "$t\lock-acquired.json"
    if(!$s.locked -or $s.expired -or $s.lock.owner -cne $mark.owner -or $s.lock.profile -cne $prof -or (Get-Fingerprint $s.lock.id) -cne $mark.fingerprint){throw 'Lease identity mismatch or expiration'}
    return $s.lock.id
}
function Update-Lease {
    $id=Get-OurLease
    $r=powershell.exe -NoProfile -File $lock renew -Id $id -LeaseMinutes 60 | ConvertFrom-Json
    if($LASTEXITCODE -ne 0){throw "Lease renew failed ($($r.exit))"}
    return $id
}
function Assert-Idle {
    $id=Get-OurLease
    if($id -cne $lease -or @(Get-Process -Name $procs -ErrorAction SilentlyContinue).Count){throw 'Instance is busy or lease changed'}
}
function Add-TrialRecord($path,$backup,$note){
    $r=powershell.exe -NoProfile -File $lock add-change -Id $lease -Path $path -Backup $backup -Note $note | ConvertFrom-Json
    if($LASTEXITCODE -ne 0 -or !$r.added){throw "Lock add-change failed for $(Split-Path $path -Leaf)"}
}
function Add-AbsentRecord($path,$name,$note){
    if(Test-Path -LiteralPath $path){throw "Not absent: $name"}
    $mark="$t\absent\$name.absent.json"
    Write-Record $mark ([ordered]@{absent=$true;path_hash=(Get-Fingerprint $path);checked=(Get-Date -Format o)})
    Add-TrialRecord $path $mark $note
}
function Get-IniDelta {
    $src=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes("$bak\ModOrganizer.ini.dpapi"),$null,'CurrentUser')
    $before=[Text.Encoding]::Latin1.GetString($src)
    $now=[Text.Encoding]::Latin1.GetString([IO.File]::ReadAllBytes($cfg))
    $rx='(?m)^EndorseAll\\launchCount=([0-9]+)(?=\r?$)'
    $a=[regex]::Matches($before,$rx)
    $b=[regex]::Matches($now,$rx)
    if($a.Count -ne 1 -or $b.Count -ne 1){throw 'Missing or duplicate launch count'}
    $normalized=$now.Remove($b[0].Index,$b[0].Length).Insert($b[0].Index,$a[0].Value)
    [ordered]@{only_counter=$before.Equals($normalized,[StringComparison]::Ordinal);delta=([int]$b[0].Groups[1].Value-[int]$a[0].Groups[1].Value);sha256=(Get-Digest $cfg)}
}
function Confirm-Stock {
    $stock=@{
        'usvfs_proxy_x64.exe'='996622D4DEA22E8CD9EA0437B63942BB70D2567FACCC9ED47462ABDD2D929E94'
        'usvfs_proxy_x86.exe'='7393C8F90C9F492A4E249CB5A5BFBD8EA5AC83AB24435C8C0EB3CC8D2C0EDBA3'
        'usvfs_x64.dll'='46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1'
        'usvfs_x86.dll'='39A60B09340E10A68E9AE57F68C0715AAF356B72B2F13D0618D9F311CE633060'
    }
    if ($script:useCandidate) {
        $ids=Read-Record "verification/usvfsOptional2p/revision1/identity.json"
        foreach($f in @($stock.Keys)){$stock[$f]=$ids[$f].candidate.sha256}
    }
    foreach($f in $stock.Keys){
        if((Get-Digest "$root\$f") -cne $stock[$f]){throw "Stock VFS mismatch: $f"}
    }
    if((Get-Digest "$root\plugins\rootbuilder\plugin\rootbuilder\modules\rootbuilder_paths.py") -cne '08AADCE0B0CCE62CAE991D666EA59E79732F5D05EBF3C286754CD1D096897646'){throw 'RootBuilder drift'}
}
function Confirm-Mode([bool]$custom){
    Confirm-Stock
    foreach($f in $files.Keys){
        $p="$dest\$f"
        if((Test-Path -LiteralPath $p) -ne $custom){throw "Unexpected deployment state: $f"}
        if($custom -and (Get-Digest $p) -cne $files[$f]){throw "Hash mismatch: $f"}
        if(Test-Path -LiteralPath "$root\Stock Game\Data\SKSE\Plugins\$f"){throw "Real Stock Game copy present: $f"}
    }
}
function Move-ToHeld($path,$name){
    $source=Get-Item -LiteralPath $path -Force
    if($source.PSIsContainer -or $source.LinkType -or $source.DirectoryName -ne $logdir -or $source.Name -ne $suiteLog){throw 'Out of trial scope'}
    $target=[IO.Path]::GetFullPath((Join-Path $held $name))
    if([IO.Path]::GetDirectoryName($target) -ne $held -or (Test-Path -LiteralPath $target)){throw 'Invalid held destination'}
    $hash=Get-Digest $path
    Move-Item -LiteralPath $path -Destination $target
    if((Get-Digest $target) -cne $hash -or (Test-Path -LiteralPath $path)){throw "Move failed: $name"}
}
function Test-RecycleBin([string]$path){
    try {
        $shell=New-Object -ComObject Shell.Application
        $bin=$shell.Namespace(10)
        $leaf=Split-Path $path -Leaf
        $dir=Split-Path $path -Parent
        foreach($item in $bin.Items()){
            if($item.Name -eq $leaf -or $item.Name -eq [IO.Path]::GetFileNameWithoutExtension($leaf)){
                if($bin.GetDetailsOf($item,1) -eq $dir){return $true}
            }
        }
        return $false
    } catch { return $null }
}
function Remove-ToRecycleBin([string]$path,[string]$expected){
    $leaf=Split-Path $path -Leaf
    $dir=Split-Path $path -Parent
    if($dir -eq $dest){if($leaf -notin $files.Keys){throw "Recycle out of scope: $path"}}
    elseif($dir -eq $saves){if($leaf -notin $saveFiles){throw "Recycle out of scope: $path"}}
    else{throw "Recycle out of scope: $path"}
    if(Get-Process -Name SkyrimSE -ErrorAction SilentlyContinue){throw 'Game running'}
    $state=Get-FileState $path
    if(!$state.exists){throw "Missing: $path"}
    if($expected -and $state.sha256 -cne $expected){throw "Unexpected content before recycle: $leaf"}
    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($path,'OnlyErrorDialogs','SendToRecycleBin')
    if(Test-Path -LiteralPath $path){throw "Recycle failed: $path"}
    $state.path_hash=Get-Fingerprint $path
    $state.recycled_at=Get-Date -Format o
    $state.in_recycle_bin=Test-RecycleBin $path
    return $state
}
function Restore-ImeTime {
    $initial=(Read-Record "$t\baseline.json").ime
    $now=Get-FileState $ime
    if($now.sha256 -ne $initial.sha256){throw 'Unexpected SimpleIME content change'}
    if($now.mtime_utc_ticks -ne $initial.mtime_utc_ticks){
        [IO.File]::SetLastWriteTimeUtc($ime,[datetime]::new($initial.mtime_utc_ticks,[DateTimeKind]::Utc))
    }
    if((Get-Item -LiteralPath $ime).LastWriteTimeUtc.Ticks -ne $initial.mtime_utc_ticks){throw 'IME time not restored'}
    return ($now.mtime_utc_ticks -ne $initial.mtime_utc_ticks)
}
# Restores the trial-scoped files that the game run may leave behind: the suite log and the temp saves.
function Restore-RunFiles([string]$label) {
    Assert-Idle
    $baseline=Read-Record "$t\baseline.json"
    $out=[ordered]@{suite_log=$null;saves=@();ime_mtime_reset=$false}
    $path="$logdir\$suiteLog"
    $initial=$baseline.suite_log
    $actual=Get-FileState $path
    if($actual.exists -and (!$initial.exists -or $actual.sha256 -ne $initial.sha256 -or $actual.mtime_utc_ticks -ne $initial.mtime_utc_ticks)){
        $copy="$t\$label\logs\$suiteLog"
        if(!(Test-Path -LiteralPath $copy) -or (Get-Digest $copy) -ne $actual.sha256){throw 'Archive the suite log before moving it'}
        Move-ToHeld $path "$label-$suiteLog"
        $out.suite_log="held/$label-$suiteLog"
    }
    if($initial.exists -and !(Test-Path -LiteralPath $path)){
        if((Get-Digest "$bak\$suiteLog") -ne $initial.sha256){throw 'Suite log backup changed'}
        [IO.File]::Copy("$bak\$suiteLog",$path,$false)
        [IO.File]::SetLastWriteTimeUtc($path,[datetime]::new($initial.mtime_utc_ticks,[DateTimeKind]::Utc))
    }
    $after=Get-FileState $path
    if($after.exists -ne $initial.exists -or $after.sha256 -ne $initial.sha256){throw 'Suite log not restored'}
    foreach($n in $saveFiles){
        $p="$saves\$n"
        if(Test-Path -LiteralPath $p){
            $copy="$t\$label\$n"
            if(!(Test-Path -LiteralPath $copy) -or (Get-Digest $copy) -ne (Get-Digest $p)){throw "Archive $n before recycling"}
            $out.saves+=,(Remove-ToRecycleBin $p (Get-Digest $copy))
        }
    }
    $out.ime_mtime_reset=Restore-ImeTime
    return $out
}


function Confirm-Headroom {
    $m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $gb=($m.CommitLimit-$m.CommittedBytes)/1GB
    if($gb -lt 45){throw 'Insufficient commit headroom'}
    Write-Output "HEADROOM $gb GB"
}
