# Build from the pinned local clone with the trace project's x64 dependencies.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$CommonLibRoot,
    [Parameter(Mandatory)][string]$DirectXMathInclude,
    [Parameter(Mandatory)][string]$DirectXTKRoot,
    [Parameter(Mandatory)][string]$SpdlogRoot,
    [switch]$Audit
)
$ErrorActionPreference = 'Stop'
foreach ($key in 'CommonLibRoot','DirectXMathInclude','DirectXTKRoot','SpdlogRoot') {
    Set-Variable -Name $key -Value (Resolve-Path -LiteralPath (Get-Variable -Name $key -ValueOnly)).ProviderPath
}
$flags = @()
if ($Audit) { $flags += '--audit' }
python -X utf8 "$PSScriptRoot\prepare.py" @flags
if ($LASTEXITCODE) { throw 'Failed to prepare sources' }
Push-Location "$PSScriptRoot\..\..\.local\loadOut"
try {
    $out = '..\..\build\windows\x64\releasedbg'
    $compile = @('/nologo','/MD','/O2','/std:c++23preview','/MP4',
        "/I$CommonLibRoot\include",'/DNOMINMAX','/DWIN32_LEAN_AND_MEAN','/DHAS_SKYRIM_MULTI_TARGETING=1',
        '/DENABLE_SKYRIM_SE=1','/DENABLE_SKYRIM_AE=1','/DSKSE_SUPPORT_PATCH_SAFETY=1',
        '/DSPDLOG_COMPILED_LIB','/DSPDLOG_USE_STD_FORMAT','/DSPDLOG_WCHAR_TO_UTF8_SUPPORT',
        '/external:W0',"/external:I$DirectXMathInclude","/external:I$DirectXTKRoot\include",
        "/external:I$SpdlogRoot\include",'/EHsc','/permissive-','/Zc:preprocessor','/constexpr:steps2000000',
        '/DNDEBUG','/Isrc','/utf-8','/bigobj','/c','/DUNICODE','/D_UNICODE','/DLOADACCEL_STAGE=3',
        '/DLOADACCEL_B_STAGE=3','src\main.cpp','src\FileLists.cpp','src\LargeRefs.cpp','Version.cpp')
    cl.exe @compile
    if ($LASTEXITCODE) { throw 'LoadAccel compile failed' }
    $target = if ($Audit) { "LoadAccel-audit.dll" } else { "LoadAccel.dll" }
    $libs = @('/nologo','/machine:x64',"/libpath:$out","/libpath:$DirectXTKRoot\lib","/libpath:$SpdlogRoot\lib",
        '/opt:ref','/opt:icf','commonlibsse-ng.lib','DirectXTK.lib','spdlog.lib',
        'advapi32.lib','bcrypt.lib','d3d11.lib','d3dcompiler.lib','dbghelp.lib','dxgi.lib','ole32.lib',
        'shell32.lib','user32.lib','version.lib','/DLL',"/OUT:$target",
        'main.obj','FileLists.obj','LargeRefs.obj','Version.obj')
    link.exe @libs
    if ($LASTEXITCODE) { throw 'LoadAccel link failed' }
    $exports = dumpbin.exe /nologo /exports $target
    foreach ($item in 'SKSEPlugin_Load','SKSEPlugin_Query','SKSEPlugin_Version') {
        if (!($exports -match "\b$item\b")) { throw "Missing export $item" }
    }
    Get-FileHash -LiteralPath $target
} finally {
    Pop-Location
}
