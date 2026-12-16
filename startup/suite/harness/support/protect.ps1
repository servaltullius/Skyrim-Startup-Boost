param([string]$Name,[ValidateSet('before','restore')]$Action)
. ".local/opt2p1$Name/common.ps1"
$lease=Update-Lease
Assert-Idle
function Invoke-Snapshot([string]$mode){
    python -B -X utf8 "$PSScriptRoot/snapshot.py" $mode $t
    if($LASTEXITCODE){throw "Snapshot $mode failed"}
}
if($Action -eq 'before'){
    Invoke-Snapshot before
    foreach($item in (Read-Record "$t/register.json")){Add-TrialRecord $item.path $item.backup 'Reinstate tool configuration or log after non-destructive test'}
    foreach($scope in @('mods','overwrite',("profiles\$prof"),'logs','overwrite\UpscalerBasePlugin\Apex Neural Rendering FG\dlssg')){
        Add-TrialRecord "$root\$scope" "$t\before.gz" 'Extended audit and mutable file backups by SHA256(relative path) under backup/extra'
    }
    if($Name -eq 'Smoke'){
        foreach($scope in 'SSEEdit (4.1.5)','PG Patcher','SSE-AT'){
            Add-TrialRecord "$root\TOOLS\$scope" "$t\before.gz" 'Full tool backup by SHA256(logical path) under backup/extra'
        }
    }
}else{
    Invoke-Snapshot natural
    foreach($item in (Read-Record "$t/newlogs.json")){
        $path=$item.path
        if(!$path.StartsWith("$root\") -or [IO.Path]::GetExtension($path) -ne '.log' -or (Get-Digest $item.backup) -ne (Get-Digest $path)){throw 'Unexpected new file'}
        [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($path,'OnlyErrorDialogs','SendToRecycleBin')
        if(Test-Path -LiteralPath $path){throw 'New log still present'}
    }
    Invoke-Snapshot restored
}
Assert-Idle
