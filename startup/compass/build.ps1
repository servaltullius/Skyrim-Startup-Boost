# Build pinned sources in a separate local folder. No installation or deployment.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$CommonLibRepo,
    [string]$PluginRepo = (Join-Path $PSScriptRoot '..\..\.local\cno-source'),
    [string]$VcpkgRoot = $env:VCPKG_ROOT,
    [ValidateRange(1,64)][int]$Jobs = 4
)
$ErrorActionPreference='Stop'
foreach ($exe in @('git.exe','cmake.exe','ninja.exe','cl.exe','dumpbin.exe','python.exe')) {
    $null=Get-Command $exe -CommandType Application
}
$common=(Resolve-Path -LiteralPath $CommonLibRepo).ProviderPath
$source=(Resolve-Path -LiteralPath $PluginRepo).ProviderPath
$vc=(Resolve-Path -LiteralPath $VcpkgRoot).ProviderPath
$w=Join-Path (Resolve-Path "$PSScriptRoot\..\..").ProviderPath '.local\cno'
if (Test-Path -LiteralPath "$w\upstream") {
    throw 'An earlier build is present. Use a clean project copy to preserve it.'
}
$null=[IO.Directory]::CreateDirectory($w)
$manifest="$PSScriptRoot\dependencies.json"
if (!(Test-Path -LiteralPath "$w\vcpkg.json")) {
    [IO.File]::Copy($manifest,"$w\vcpkg.json",$false)
}
if ((Get-FileHash $manifest).Hash -ne (Get-FileHash "$w\vcpkg.json").Hash) {
    throw 'Unexpected local manifest'
}
$beforeJobs=$env:VCPKG_MAX_CONCURRENCY
Push-Location $w
try {
    $env:VCPKG_MAX_CONCURRENCY=$Jobs
    & "$vc\vcpkg.exe" install --triplet x64-windows-static-md "--x-buildtrees-root=$w\trees" "--x-packages-root=$w\packages" "--x-install-root=$w\vcpkg_installed"
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
    python -X utf8 "$PSScriptRoot\prepare.py" $source $common
    if ($LASTEXITCODE) { throw 'Source preparation failed' }
    $flags='/permissive- /Zc:preprocessor /EHsc /utf-8 /bigobj /DWIN32_LEAN_AND_MEAN /DNOMINMAX /DUNICODE /D_UNICODE'
    cmake -S "$w\upstream" -B "$w\out" -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$vc\scripts\buildsystems\vcpkg.cmake" "-DVCPKG_INSTALLED_DIR=$w\vcpkg_installed" -DVCPKG_MANIFEST_INSTALL=OFF -DVCPKG_TARGET_TRIPLET=x64-windows-static-md -DCMAKE_BUILD_TYPE=RelWithDebInfo "-DCMAKE_CXX_FLAGS=$flags"
    if ($LASTEXITCODE) { throw 'Configuration failed' }
    cmake --build "$w\out" --target CompassNavigationOverhaul -j $Jobs
    if ($LASTEXITCODE) { throw 'Compile failed' }
    $binary="$w\out\plugin\CompassNavigationOverhaul.dll"
    $exports=dumpbin.exe /nologo /exports $binary
    foreach ($item in 'SKSEPlugin_Load','SKSEPlugin_Query','SKSEPlugin_Version') {
        if (!($exports -match "\b$item\b")) {throw "Missing $item"}
    }
    Get-FileHash $binary
} finally {
    Pop-Location
    $env:VCPKG_MAX_CONCURRENCY=$beforeJobs
}
