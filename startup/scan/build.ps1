# Same x64 MSVC / Ninja environment as startup/lookup/build.ps1.
# Use the local, verified tkl.2 source archive. No deployment or downloads.
[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet(0,1,2,3)][int]$Mode,[int]$Jobs=4, [string]$Vcpkg=$env:VCPKG_ROOT)
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '..\..')
try {
    $installed = (Resolve-Path -LiteralPath '.local\lookupBuild\vcpkg_installed').ProviderPath
    $toolchain = (Resolve-Path -LiteralPath "$Vcpkg\scripts\buildsystems\vcpkg.cmake").ProviderPath
    if (!(Test-Path -LiteralPath "$installed\x64-windows-static-md")) {
        throw 'Build the lookup project dependencies first.'
    }
    python -X utf8 startup\scan\prepare.py $Mode
    if ($LASTEXITCODE) { throw 'Preparation failed' }
    cmake -S .local/usvfsScan -B .local/scanBuild -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$toolchain" "-DVCPKG_INSTALLED_DIR=$installed" -DVCPKG_MANIFEST_INSTALL=OFF -DVCPKG_TARGET_TRIPLET=x64-windows-static-md -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUSVFS_BUILD_BENCHMARKS=OFF '-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj'
    if ($LASTEXITCODE) { throw 'Configuration failed' }
    cmake --build .local/scanBuild --target usvfs_dll -j $Jobs
    if ($LASTEXITCODE) { throw 'Compilation failed' }
    $binary=(Get-Item '.local\usvfsScan\lib\usvfs_x64.dll').FullName
    $dest="$PWD\.local\scan-$Mode.dll"
    if(Test-Path -LiteralPath $dest){throw "Already saved $dest"}
    [IO.File]::Copy($binary,$dest,$false)
    (Get-FileHash -LiteralPath $dest).Hash
} finally {
    Pop-Location
}
