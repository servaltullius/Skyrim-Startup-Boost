# Local Ghidra for this workspace. The project is separate from all editor projects.
[CmdletBinding()]
param(
    [ValidateSet('Status','Start','Stop')][string]$Action='Status',
    [string]$Game='G:\TAKEALOOK\Stock Game\SkyrimSE.exe',
    [string]$Install="$env:USERPROFILE\Tools\ghidra_12.1.4_PUBLIC",
    [string]$Python="$env:APPDATA\uv\tools\ghidra-mcp\Scripts\python.exe"
)
$ErrorActionPreference='Stop'
$base=(Resolve-Path -LiteralPath "$PSScriptRoot\..\..").ProviderPath
$work=Join-Path $base 'build\Ghidra1170'
$entry=Join-Path $PSScriptRoot 'ghidra_local.py'
if(!(Test-Path -LiteralPath $work)){
    if($Action -ne 'Start'){return 'No workspace instance'}
    $null=New-Item -ItemType Directory -Path $work
}
if((Get-Item -LiteralPath (Split-Path $work)).LinkType -or (Get-Item -LiteralPath $work).LinkType){throw 'linked folder'}
function Get-LocalGhidra {
    $listeners=@(Get-NetTCPConnection -State Listen -LocalPort 8080 -ErrorAction SilentlyContinue)
    if($listeners.Count -eq 0){return}
    if($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1'){throw 'another service is active'}
    $ownerId=[int]$listeners[0].OwningProcess
    $proc=Get-CimInstance Win32_Process -Filter "ProcessId=$ownerId"
    if(!$proc -or $proc.Name -ne 'python.exe' -or !$proc.CommandLine.Contains($entry)){throw 'port in use by another process'}
    foreach($folder in Get-ChildItem -LiteralPath $work -Directory -Filter 'session-*'){
        if($folder.LinkType -or $folder.Name -cnotmatch '^session-\d{8}-\d{6}-\d{3}$' -or
           !$proc.CommandLine.Contains($folder.FullName)){continue}
        $ready=Join-Path $folder.FullName 'ready.json'
        if(!(Test-Path -LiteralPath $ready) -or (Get-Item -LiteralPath $ready).LinkType -or
           (Test-Path -LiteralPath "$($folder.FullName)\closed.json")){continue}
        $info=Get-Content -LiteralPath $ready -Raw|ConvertFrom-Json
        if($info.pid -eq $ownerId -and $info.port -eq 8080 -and $info.sha256 -cmatch '^[a-f0-9]{64}$' -and
           $proc.CommandLine.Contains($info.sha256)){
            return [pscustomobject]@{State=$folder.FullName;Instance=$folder.Name;Port=8080;Process=$ownerId;SHA256=$info.sha256;Project=$info.project}
        }
    }
    throw 'workspace instance unverified'
}
$instance=Get-LocalGhidra
if($Action -eq 'Stop'){
    if(!$instance){return 'No workspace instance'}
    $flag=[IO.File]::Open((Join-Path $instance.State 'stop'),'CreateNew')
    $flag.Close()
    $until=[DateTime]::UtcNow.AddSeconds(45)
    do {
        if(Test-Path -LiteralPath (Join-Path $instance.State 'closed.json')){
            if(Get-LocalGhidra){throw 'unexpected service'}
            return 'Ghidra workspace session closed'
        }
        Start-Sleep -Milliseconds 500
    }while([DateTime]::UtcNow -lt $until)
    throw 'Close requested, still pending'
}
if($Action -eq 'Start'){
    $pin=(Get-FileHash -LiteralPath $Game).Hash.ToLowerInvariant()
    if(!$instance){
        foreach($file in $entry,$Game,$Python,$Install){
            if(!(Test-Path -LiteralPath $file) -or $file.Contains('"')){throw 'missing input'}
        }
        $state=Join-Path $work ('session-'+(Get-Date -Format yyyyMMdd-HHmmss-fff))
        $null=New-Item -ItemType Directory -Path $state
        $arguments=@('-B','-X','utf8','-u')+(@($entry,$Game,$work,$Install,$state,$pin)|ForEach-Object{'"'+$_+'"'})
        $job=Start-Process -FilePath $Python -ArgumentList $arguments -WorkingDirectory $work -PassThru -WindowStyle Hidden -RedirectStandardOutput "$state\console.log" -RedirectStandardError "$state\stage.log"
        $until=[DateTime]::UtcNow.AddSeconds(180)
        do {
            if(Test-Path -LiteralPath "$state\ready.json"){$instance=Get-LocalGhidra;break}
            if($job.HasExited){throw 'Startup failed, see session stage.log'}
            Start-Sleep -Seconds 1
        }while([DateTime]::UtcNow -lt $until)
        if(!$instance -or $instance.State -cne $state){throw 'startup unconfirmed'}
    }
    if($pin -cne $instance.SHA256){throw 'different image already active'}
}
if($instance){$instance|Select-Object Instance,Port,Process,Project,SHA256}
else{'No workspace instance'}
