# Run from a Visual Studio x64 developer shell with xmake 3.x on PATH.
[CmdletBinding()]
param(
    [string]$CommonLibRoot = $env:COMMONLIBSSE_ROOT,
    [switch]$Configure,
    [switch]$Benchmark,
    [string]$BuildRoot,
    [switch]$LocalBuild,
    [switch]$SkipPackage
)
$ErrorActionPreference = 'Stop'
$previousRoot = $env:COMMONLIBSSE_ROOT
$previousConfig = $env:XMAKE_CONFIGDIR
. "$PSScriptRoot\startup\BuildRoot.ps1"
$buildDir = Get-SkyrimStartupBuildDirectory -BuildRoot $BuildRoot -Component native -LocalBuild:$LocalBuild
Push-Location -LiteralPath $PSScriptRoot
try {
    if (!$CommonLibRoot) { $CommonLibRoot = 'lib\commonlibsse-ng' }
    $env:COMMONLIBSSE_ROOT = (Resolve-Path -LiteralPath $CommonLibRoot).ProviderPath
    if (!(Test-Path -LiteralPath "$env:COMMONLIBSSE_ROOT\src\REL\IDDB.cpp") -or $env:COMMONLIB_PREBUILT) {
        throw 'Use the CommonLibSSE-NG v12.1.0 source tree with COMMONLIB_PREBUILT unset.'
    }
    $tool = Get-Command -Name 'xmake.exe' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $xmake = if ($tool) { $tool.Source } else { Join-Path $env:ProgramFiles 'xmake\xmake.exe' }
    if (!(Test-Path -LiteralPath $xmake -PathType Leaf)) { throw 'Install xmake 3.x or add it to PATH.' }
    $legacy = $buildDir -eq (Join-Path $PSScriptRoot 'build')
    $env:XMAKE_CONFIGDIR = if ($legacy) { $PSScriptRoot } else { $buildDir }
    $conf = Join-Path $env:XMAKE_CONFIGDIR '.xmake\windows\x64\xmake.conf'
    $where = if ($legacy) { 'build' } else { $buildDir }
    Write-Output "Native build directory $buildDir"
    if ($Configure -or !(Test-Path -LiteralPath $conf)) {
        & $xmake f -y -m releasedbg --skyrim_vr=n --vs=2026 --vs_toolset=14.50 "--builddir=$where"
        if ($LASTEXITCODE) { throw 'Configure failed.' }
    }
    $out = Join-Path $buildDir 'windows\x64\releasedbg'
    & $xmake build -y -j 8 commonlibsse-ng
    if ($LASTEXITCODE) { throw 'CommonLib compilation failed.' }

    # Some xmake/lib.exe combinations omit non-ASCII paths in long response
    # files. Re-archive the current build's objects in UTF-16 if necessary.
    $lib = "$out\commonlibsse-ng.lib"
    $members = @(lib.exe /nologo /list $lib)
    if ($LASTEXITCODE) { throw 'Unable to inspect the CommonLib archive.' }
    if (!($members -match 'IDDB\.cpp\.obj$')) {
        $objects = @(Get-ChildItem -LiteralPath (Join-Path $buildDir '.objs\commonlibsse-ng\windows\x64\releasedbg') -File -Recurse -Filter '*.obj')
        if (@($objects | Where-Object Name -eq 'IDDB.cpp.obj').Count -ne 1) {
            throw 'Expected a single compiled CommonLib source tree. Use a fresh build directory.'
        }
        $rsp = Join-Path $buildDir 'commonlib-local.rsp'
        $objects | Sort-Object FullName | ForEach-Object { '"' + $_.FullName + '"' } |
            Set-Content -LiteralPath $rsp -Encoding Unicode
        lib.exe /nologo /machine:x64 "/out:$lib" "@$rsp"
        if ($LASTEXITCODE) { throw 'Archive failed.' }
    }
    foreach ($target in @('SkyrimFastCRC', 'crc_tests')) {
        & $xmake build -y $target
        if ($LASTEXITCODE) { throw "$target build failed." }
    }
    & "$out\crc_tests.exe"
    if ($LASTEXITCODE) { throw 'Unit tests failed.' }
    if ($Benchmark) {
        & $xmake build -y crc_bench
        if ($LASTEXITCODE) { throw 'Benchmark build failed.' }
        & "$out\crc_bench.exe"
        if ($LASTEXITCODE) { throw 'Benchmark failed.' }
    }

    $dll = (Resolve-Path -LiteralPath "$out\SkyrimFastCRC.dll").ProviderPath
    $exports = @(dumpbin.exe /nologo /exports $dll)
    foreach ($symbol in @('SKSEPlugin_Load', 'SKSEPlugin_Query', 'SKSEPlugin_Version')) {
        if (!($exports -match "\b$symbol\b")) { throw "Missing export $symbol" }
    }

    if ($SkipPackage) {
        Get-FileHash -LiteralPath $dll
        return
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $dir = [IO.Directory]::CreateDirectory((Join-Path $PSScriptRoot 'dist'))
    $hash = (Get-FileHash -LiteralPath $dll).Hash
    $zip = Join-Path $dir.FullName "SkyrimFastCRC-1.0.0-AE1170-MO2-$($hash.Substring(0,8)).zip"
    $entry = 'SKSE/Plugins/SkyrimFastCRC.dll'
    if (!(Test-Path -LiteralPath $zip)) {
        $archive = [IO.Compression.ZipFile]::Open($zip, 'Create')
        try {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $dll, $entry)
        } finally { $archive.Dispose() }
    }
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        if ($archive.Entries.Count -ne 1 -or !$archive.GetEntry($entry)) { throw 'Unexpected ZIP contents.' }
        $stream = $archive.GetEntry($entry).Open()
        try {
            if ((Get-FileHash -InputStream $stream -Algorithm SHA256).Hash -ne $hash) { throw 'DLL hash mismatch.' }
        } finally { $stream.Dispose() }
    } finally { $archive.Dispose() }
    Write-Output "DLL SHA-256 $hash"
    Write-Output "Verified $zip"
} finally {
    $env:XMAKE_CONFIGDIR = $previousConfig
    $env:COMMONLIBSSE_ROOT = $previousRoot
    Pop-Location
}
