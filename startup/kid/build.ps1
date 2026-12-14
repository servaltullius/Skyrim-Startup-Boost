# Developer PowerShell, x64. No install step.
param([string]$Vcpkg = "$HOME\vcpkg", [int]$Jobs = 6)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").ProviderPath
Push-Location -LiteralPath $root
try {
    function Invoke-KidBuildStep {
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
    $kidPath = "$root\.local\kid"
    if (!(Test-Path -LiteralPath $kidPath)) {
        Invoke-KidBuildStep git @('clone','--depth','1','-b','v3.4.0','https://github.com/powerof3/Keyword-Item-Distributor.git',$kidPath)
    }
    if (!(Test-Path -LiteralPath "$kidPath\extern\CommonLibSSE\.git")) {
        Invoke-KidBuildStep git @('-C',$kidPath,'submodule','update','--init','--depth','1','extern/CommonLibSSE')
    }
    Invoke-KidBuildStep python @('-X','utf8','startup/kid/prepare.py')
    Invoke-KidBuildStep cmake @('-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /DUNICODE /utf-8',
        '-S','.local/kid','-B','.local/kidVS','-G','Ninja','-DBUILD_SKYRIMAE=ON',
        '-DCOPY_BUILD=OFF','-DCMAKE_BUILD_TYPE=Release',"-DVCPKG_OVERLAY_PORTS=$kidPath\cmake\ports")
    Invoke-KidBuildStep cmake @('--build','.local/kidVS','-j',"$Jobs")
    Get-FileHash -LiteralPath "$root\.local\kidVS\po3_KeywordItemDistributor.dll"
} finally {
    Pop-Location
}
