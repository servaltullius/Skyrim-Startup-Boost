# Developer PowerShell, x64. No install step.
param([string]$Vcpkg = "$HOME\vcpkg", [int]$Jobs = 4)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").ProviderPath
Push-Location -LiteralPath $root
try {
    function Invoke-VfsBuildStep {
        param([string]$Tool, [string[]]$Arguments)
        & $Tool @Arguments
        if ($LASTEXITCODE) { throw "$Tool failed ($LASTEXITCODE)" }
    }
    $env:VCPKG_ROOT = (Resolve-Path -LiteralPath $Vcpkg).ProviderPath
    if (!(Test-Path -LiteralPath "$env:VCPKG_ROOT\vcpkg.exe")) { throw "Missing vcpkg.exe" }
    if (!(Get-Command cl.exe -ErrorAction SilentlyContinue)) { throw 'Use x64 VS Developer PowerShell' }
    if (!(Get-Command rc.exe -ErrorAction SilentlyContinue)) {
        $sdk = 'C:\Program Files (x86)\Windows Kits\10'
        $ver = '10.0.26100.0'
        if (!(Test-Path -LiteralPath "$sdk\bin\$ver\x64\rc.exe")) { throw 'Set up the Windows SDK in the developer shell' }
        $env:Path = "$sdk\bin\$ver\x64;$env:Path"
        $env:LIB += ";$sdk\Lib\$ver\um\x64;$sdk\Lib\$ver\ucrt\x64"
        $env:INCLUDE += ";$sdk\Include\$ver\ucrt;$sdk\Include\$ver\um;$sdk\Include\$ver\shared;$sdk\Include\$ver\winrt;$sdk\Include\$ver\cppwinrt"
    }
    $checkout = "$root\.local\usvfs"
    if (!(Test-Path -LiteralPath $checkout)) {
        Invoke-VfsBuildStep git @('clone','--depth','1','-b','v0.5.7.2-pr99-alpha.9','https://github.com/Illustar0/usvfs.git',$checkout)
    }
    $env:VCPKG_MAX_CONCURRENCY = "$Jobs"
    $env:VCPKG_DISABLE_METRICS = '1'
    Invoke-VfsBuildStep python @('-X','utf8','startup/mo2/prepare.py')
    Invoke-VfsBuildStep cmake @('-S',$checkout,'-B','.local/vfsBuild','-G','Ninja',
        "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake",
        '-DVCPKG_TARGET_TRIPLET=x64-windows-static-md','-DCMAKE_BUILD_TYPE=Release',
        '-DBUILD_TESTING=OFF','-DUSVFS_BUILD_BENCHMARKS=OFF',
        '-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj',"-DUSVFS_TREE_TRIAL=$PSScriptRoot")
    Invoke-VfsBuildStep cmake @('--build','.local/vfsBuild','--target','tree_stock','tree_candidate','usvfs_dll','-j',"$Jobs")
    Get-FileHash -LiteralPath "$checkout\lib\usvfs_x64.dll"
} finally {
    Pop-Location
}
