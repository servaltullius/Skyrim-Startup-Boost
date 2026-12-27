# From the source root in a VS 2026 x64 developer shell after extracting the Test 6 dependencies.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$BuildRoot,
    [Parameter(Mandatory)][string]$PrebuiltLibDir,
    [switch]$Runtime170104
)
$ErrorActionPreference = 'Stop'
$inputs = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\.local\test6')
$zlib = Join-Path $inputs.ProviderPath 'zlib'
$dir = Join-Path $inputs.ProviderPath 'cmake-out'
if (Test-Path -LiteralPath $dir) { throw 'Use a fresh Test 6 dependency directory.' }
$null = New-Item -ItemType Directory -Path $dir
$units = 'adler32','crc32','inflate','inftrees','inffast','uncompr','zutil'
$files = @($units | ForEach-Object { Join-Path $zlib "$_.c" })
$objects = @($units | ForEach-Object { Join-Path $dir "$_.obj" })
Push-Location -LiteralPath $dir
try {
    cl.exe /nologo /c /MD /O2 /DNDEBUG "/I$zlib" @files
    if ($LASTEXITCODE) { throw 'zlib compile failed' }
    lib.exe /nologo /machine:x64 /out:cellz.lib @objects
    if ($LASTEXITCODE) { throw 'cellz.lib failed' }
} finally {
    Pop-Location
}
$build = @{
    ActiveStartupSuite = $true
    TestStartupSuite = $true
    NexusTrial = $true
    Universal = $true
    RaceProbeTrial = $true
    ArchiveTrial = $true
    OarNameTrial = $true
    ModexCellTrial = $true
    PgRuleTrial = $true
    ImageTrial = $true
    MenuFaceTrial = $true
    LiveWalkTrial = $true
    MissingFileTrial = $Runtime170104
    SteamInputTrial = $Runtime170104
    AddressListTrial = $Runtime170104
    PluginMemoryTrial = $Runtime170104
    Runtime170104 = $Runtime170104
    ImageRoot = Join-Path $inputs.ProviderPath 'nanosvg'
    CompressionRoot = $inputs.ProviderPath
    PrebuiltLibDir = $PrebuiltLibDir
    BuildRoot = $BuildRoot
}
& "$PSScriptRoot\..\trace\build-msvc.ps1" @build
