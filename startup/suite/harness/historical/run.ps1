param([Parameter(Mandatory)][string[]]$Names)
$ErrorActionPreference='Stop'
foreach($name in $Names){ if($name -ne '@ROUND@'){throw 'Wrong trial'}
    Write-Output "BEGIN $name $(Get-Date -Format o)"
    $folder=".local/opt2p1$name"
    $paths=[ordered]@{fcl="$env:SPS_HARNESS_MO2\overwrite\CellOffsets";stock="$env:SPS_HARNESS_MO2\Stock Game\Data\CellOffsets"}
    function Save-FclManifest($key,$when){
        python -B -X utf8 "$PSScriptRoot/support/fcl.py" $paths[$key] "$folder/$when-$key.json"
        if($LASTEXITCODE -or (Get-FileHash "$folder/$when-$key.json").Hash -ne (Get-FileHash (Join-Path $env:SPS_HARNESS_FCL "before-$key.json")).Hash){throw "FCL $key drift"}
    }
    & "$folder/init.ps1" | Where-Object {$_ -match 'HEADROOM|LOCK_ACQUIRED|INIT_OK'}
    try{
        & "$PSScriptRoot/support/protect.ps1" $name before
        & "$PSScriptRoot/support/vfs.ps1" $name setup
        foreach($k in $paths.Keys){Save-FclManifest $k before}
        if($name[0] -in 'B','C'){& "$PSScriptRoot/support/vfs.ps1" $name install}
        & "$PSScriptRoot/support/launcher.ps1" $name install
        & "$folder/round.ps1" -Tag B1 -LoadProbe
    } finally {
        if(Test-Path "$folder/launcher/initial.json"){& "$PSScriptRoot/support/launcher.ps1" $name restore}
        $failed=!(Test-Path -LiteralPath "$folder/B1/complete.json")
        if(Test-Path "$folder/stock.json"){& "$PSScriptRoot/support/vfs.ps1" $name restore}
        try{
            if(Test-Path "$folder/B1/launch.json"){& "$PSScriptRoot/support/vfs.ps1" $name archive}
            foreach($k in $paths.Keys){Save-FclManifest $k after}
        }finally{
            & "$folder/finish.ps1" -Abort:$failed | Where-Object {$_ -match '^FINAL|RELEASED|DRIFT|diff|COPY'}
        }
    }
}
