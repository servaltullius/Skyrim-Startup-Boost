# Same x64 MSVC / Ninja environment as startup/lookup/build.ps1.
# Use the local, verified tkl.2 source archive. No deployment or downloads.
[CmdletBinding()]
param([int]$Jobs=3, [string]$Vcpkg=$env:VCPKG_ROOT)
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '..\..')
try {
    $installed = (Resolve-Path -LiteralPath '.local\lookupBuild\vcpkg_installed').ProviderPath
    $toolchain = (Resolve-Path -LiteralPath "$Vcpkg\scripts\buildsystems\vcpkg.cmake").ProviderPath
    if (!(Test-Path -LiteralPath "$installed\x64-windows-static-md")) {
        throw 'Build the lookup project dependencies first.'
    }
    python -X utf8 startup\trace\prepare_io.py
    if ($LASTEXITCODE) { throw 'Preparation failed' }
    cmake -S .local/usvfsIO -B .local/ioBuild -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$toolchain" "-DVCPKG_INSTALLED_DIR=$installed" -DVCPKG_MANIFEST_INSTALL=OFF -DVCPKG_TARGET_TRIPLET=x64-windows-static-md -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUSVFS_BUILD_BENCHMARKS=OFF '-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj'
    if ($LASTEXITCODE) { throw 'Configuration failed' }
    cmake --build .local/ioBuild --target usvfs_dll -j $Jobs
    if ($LASTEXITCODE) { throw 'Compilation failed' }
    cl.exe /nologo /EHsc /std:c++20 /O2 /utf-8 /Fo.local\ /Fe.local\lookup-self.exe .\tests\LookupProfileTest.cpp .\startup\trace\LookupProfile.cpp
    if ($LASTEXITCODE) { throw 'Test compilation failed' }
    & .\.local\lookup-self.exe
    if ($LASTEXITCODE) { throw 'Lookup profiler test failed' }
    Get-FileHash -LiteralPath '.local\usvfsIO\lib\usvfs_x64.dll'
} finally {
    Pop-Location
}
