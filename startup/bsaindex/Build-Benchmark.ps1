# From an x64 VS developer shell at the workspace root.
[CmdletBinding()]
param([string] $Out = '.local\bsa132')
$ErrorActionPreference = 'Stop'
$sdk = (Resolve-Path '.local\bpg59\vcpkg_installed\x64-windows-static').ProviderPath
$target = [IO.Path]::GetFullPath((Join-Path $PWD $Out))
$base = (Resolve-Path -LiteralPath '.local').ProviderPath
if ([IO.Path]::GetDirectoryName($target) -cne $base -or [IO.Path]::GetFileName($target) -notmatch '^[A-Za-z0-9_-]+$') {
    throw 'Expected a private build folder.'
}
if (!(Test-Path -LiteralPath $target)) { New-Item -ItemType Directory -Path $target | Out-Null }
$dir = Get-Item -LiteralPath $target
if (!$dir.PSIsContainer -or $dir.LinkType) { throw 'Invalid output path.' }
foreach ($name in 'ArchiveIndex', 'ArchiveIndexTable', 'ArchiveFixture') {
    foreach ($suffix in '.obj', '.exe') {
        if (Test-Path -LiteralPath "$target\$name$suffix") { throw 'Use a new build directory.' }
    }
    $compile = @('/nologo', '/std:c++20', '/MT', '/O2', '/W4', '/WX', '/permissive-', '/EHsc', '/utf-8',
        '/DNDEBUG', '/Istartup\bsaindex', "/external:I$sdk\include", '/external:W0', "/Fo$target\$name.obj",
        "/Fe$target\$name.exe", "tests\$name.cpp", '/link', "/LIBPATH:$sdk\lib", 'bsa.lib',
        'binary_io.lib', 'mmio.lib', 'zlib.lib', 'lz4.lib', 'psapi.lib')
    cl.exe @compile
    if ($LASTEXITCODE) { throw "Unable to compile $name." }
}
& "$target\ArchiveIndexTable.exe"
if ($LASTEXITCODE) { throw 'Directory table tests failed.' }
Get-FileHash -LiteralPath "$target\ArchiveIndex.exe", "$target\ArchiveIndexTable.exe"
