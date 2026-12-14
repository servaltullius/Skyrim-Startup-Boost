# Uses a developer shell and separately obtained original SDK inputs.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Header,
    [Parameter(Mandatory)][string]$Table,
    [Parameter(Mandatory)][string]$Destination
)
$ErrorActionPreference='Stop'
$expected='A5CC27E6A94363F5092E2653F581B287BD53379E41DB157E1C305703311DF1AF'
$corpus='C4093C569A3C83B26587F4B9EA4C55DE9AE6E73B84A2AF9FB3FBD30E2FE0D452'
if((Get-FileHash -LiteralPath $Header).Hash -ne $expected -or
   (Get-FileHash -LiteralPath $Table).Hash -ne $corpus){throw 'Input version mismatch'}
if(Test-Path -LiteralPath $Destination){throw 'Use a new test folder'}
$out=(New-Item -ItemType Directory -Path $Destination).FullName
$folder=(New-Item -ItemType Directory -Path (Join-Path $out 'Data\SKSE\Plugins')).FullName
$localdb=Join-Path $folder 'versionlib-1-6-1170-0.bin'
$localheader=Join-Path $out 'versionlibdb.h'
[IO.File]::Copy((Resolve-Path -LiteralPath $Header).ProviderPath,$localheader,$false)
[IO.File]::Copy((Resolve-Path -LiteralPath $Table).ProviderPath,$localdb,$false)
if((Get-FileHash -LiteralPath $localdb).Hash -ne $corpus -or
   (Get-FileHash -LiteralPath $localheader).Hash -ne $expected){throw 'Copy mismatch'}
$test=(Resolve-Path -LiteralPath "$PSScriptRoot\..\..\tests\DbCopy.cpp").ProviderPath
Push-Location -LiteralPath $out
try{
    & cl.exe /nologo /EHsc /O2 /std:c++20 /MD /utf-8 /I. $test '/Fe:DbCopy.exe'
    if($LASTEXITCODE){throw 'compiler'}
    $report=& .\DbCopy.exe
    if($LASTEXITCODE -or $report.Count -ne 14){throw 'lookup comparison'}
    $report|Out-File -LiteralPath "$out\times.csv" -NoClobber -Encoding ascii
    $report
}finally{Pop-Location}
