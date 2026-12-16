param([Parameter(Mandatory)][string]$Archive,[Parameter(Mandatory)][string]$StockFolder)
$ErrorActionPreference='Stop'
$case=Join-Path ([IO.Path]::GetTempPath()) ("StartupSmoke-"+[guid]::NewGuid())
$root=Join-Path $case 'MO2 sample'
$kit=Join-Path $case 'Install files'
New-Item -ItemType Directory -Path $root | Out-Null
try {
    Expand-Archive -LiteralPath $Archive -DestinationPath $kit
    $manager="$kit/Manage.ps1"
    $names=@('usvfs_x86.dll','usvfs_x64.dll','usvfs_proxy_x86.exe','usvfs_proxy_x64.exe','ModOrganizer.exe')
    foreach($n in $names){[IO.File]::Copy("$StockFolder/$n","$root/$n")}
    function Assert-SampleRestored {
        foreach($n in $names){
            if((Get-FileHash -LiteralPath "$StockFolder/$n").Hash -ne (Get-FileHash -LiteralPath "$root/$n").Hash){throw "Drift $n"}
        }
    }
    & $manager $root Status
    $guard=[IO.File]::Open("$root/usvfs_x64.dll",'Open','Read','Read')
    try {
        try{& $manager $root Install; throw 'unexpected install'}catch{if($_.Exception.GetBaseException() -isnot [IO.IOException]){throw}}
    } finally {$guard.Dispose()}
    Assert-SampleRestored
    & $manager $root Install
    & $manager $root Install
    foreach($file in Get-ChildItem -LiteralPath "$kit/manual" -File){
        if((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath "$root/$($file.Name)").Hash){throw $file.Name}
    }
    [IO.File]::Copy("$StockFolder/usvfs_x64.dll","$root/usvfs_x64.dll",$true)
    try{& $manager $root Install; throw 'unexpected install'}catch{if($_ -notmatch 'Mixed versions'){throw}}
    & $manager $root Restore
    & $manager $root Restore
    Assert-SampleRestored
    Add-Content -LiteralPath "$root/usvfs_x64.dll" -Value 'invalid'
    try{& $manager $root Install; throw 'unexpected install'}catch{if($_ -notmatch 'Unknown file'){throw}}
    [IO.File]::Copy("$StockFolder/usvfs_x64.dll","$root/usvfs_x64.dll",$true)
    & $manager $root Install
    & $manager $root Restore
    Assert-SampleRestored
    & $manager $root Status
    'PASS duplicate install, mixed restore, drift rejection, round trip'
} finally {
    if((Resolve-Path -LiteralPath $case).Path -eq $case -and (Split-Path $case -Leaf) -match '^StartupSmoke-[0-9a-f-]{36}$'){
        Remove-Item -LiteralPath $case -Recurse -Force
    }
}
