# Build in an x64 Visual Studio developer shell. No install or game launch.
[CmdletBinding()]
param([string]$Vcpkg = "$HOME\vcpkg", [int]$Jobs = 6)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..").ProviderPath
$src = Join-Path $root '.local\oar'
$out = Join-Path $root '.local\oarOut'
$rev = 'db3cf0b552c273fb9140a6ecca296e5e88717dfa'
function Invoke-BatchTool([string]$tool, [string[]]$params) {
    & $tool @params
    if ($LASTEXITCODE) { throw "$tool failed ($LASTEXITCODE)" }
}
$env:VCPKG_ROOT = (Resolve-Path -LiteralPath $Vcpkg).ProviderPath
$env:VCPKG_MAX_CONCURRENCY = $Jobs
foreach ($binary in @('cl.exe','rc.exe','cmake.exe','git.exe','ninja.exe','dumpbin.exe')) {
    $null = Get-Command $binary -CommandType Application
}
if (!(Test-Path -LiteralPath $src)) {
    Invoke-BatchTool git @('clone','--no-checkout','https://github.com/ersh1/OpenAnimationReplacer.git',$src)
    Invoke-BatchTool git @('-C',$src,'checkout','--detach',$rev)
}
if ((git -C $src rev-parse HEAD) -ne $rev) { throw 'Expected original OAR 3.0.2 commit' }
if (!(Test-Path -LiteralPath "$src\extern\CommonLibSSE\.git")) {
    Invoke-BatchTool git @('-C',$src,'submodule','update','--init','--depth','1','extern/CommonLibSSE')
}
if (!(Test-Path -LiteralPath "$src\extern\CommonLibSSE\extern\openvr\.git")) {
    Invoke-BatchTool git @('-C',"$src\extern\CommonLibSSE",'submodule','update','--init','--depth','1','extern/openvr')
}
if ((git -C "$src\extern\CommonLibSSE" rev-parse HEAD) -ne '539d4ce50969e8d23f4d507a7bc3dd955a4de93f' -or
    (git -C "$src\extern\CommonLibSSE\extern\openvr" rev-parse HEAD) -ne 'ebdea152f8aac77e9a6db29682b81d762159df7e') {throw 'Different submodule versions'}
$patch = "$PSScriptRoot\oar.patch"
$header = "$PSScriptRoot\StartupBatch.h"
if (!(Test-Path -LiteralPath "$src\src\StartupBatch.h")) {
    Invoke-BatchTool git @('-C',$src,'diff','--quiet','HEAD')
    Invoke-BatchTool git @('-C',$src,'apply','--check',$patch)
    Invoke-BatchTool git @('-C',$src,'apply',$patch)
    [IO.File]::Copy($header,"$src\src\StartupBatch.h",$false)
}
if ((Get-FileHash -LiteralPath $header).Hash -ne (Get-FileHash -LiteralPath "$src\src\StartupBatch.h").Hash) {throw 'Different batch header'}
Invoke-BatchTool git @('-C',$src,'apply','--reverse','--check',$patch)
Invoke-BatchTool cmake @('-S',$src,'-B',$out,'-G','Ninja',
    "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake",
    "-DVCPKG_OVERLAY_PORTS=$src/cmake/ports", '-DVCPKG_TARGET_TRIPLET=x64-windows-static-md',
    '-DCMAKE_BUILD_TYPE=Release','-DCOPY_OUTPUT=OFF','-DCMAKE_POLICY_VERSION_MINIMUM=3.5',
    '-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /Zc:preprocessor')
Invoke-BatchTool cmake @('--build',$out,'--target','OpenAnimationReplacer','-j',$Jobs)
Get-FileHash -LiteralPath "$out\src\OpenAnimationReplacer.dll"
