# SPDX-License-Identifier: GPL-3.0-or-later
# Use a dedicated build directory. Never installs into MO2.
param(
    [Parameter(Mandatory)][string]$Root,
    [string]$Vcpkg = "$HOME\vcpkg",
    [string]$VisualStudio,
    [ValidateSet('both','x86','x64')][string]$Arch='both',
    [int]$Jobs=4,
    [switch]$QA,
    [switch]$Serial
)
$ErrorActionPreference='Stop'
$Root=[IO.Path]::GetFullPath($Root)
$pin='5f803d57295c6e485ca094e225b4bc03ab18d48a'
if(!$VisualStudio){
    $where="${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $VisualStudio = & $where -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$VisualStudio){throw 'Provide -VisualStudio with x64 and x86 MSVC tools installed'}
}
if($Arch -eq 'both'){
    foreach($a in 'x64','x86'){
        pwsh -NoProfile -File $PSCommandPath -Root $Root -Vcpkg $Vcpkg -VisualStudio $VisualStudio -Arch $a -Jobs $Jobs -QA:$QA -Serial:$Serial
        if($LASTEXITCODE){throw "Build failed for $a"}
    }
    return
}
function Invoke-CheckedBuild([string]$Program,[string[]]$Arguments) {
    & $Program @Arguments
    if($LASTEXITCODE){throw "$Program failed ($LASTEXITCODE)"}
}
$src="$Root\src"
if(!(Test-Path -LiteralPath $src)){
    if(Test-Path -LiteralPath "$PSScriptRoot\src\CMakeLists.txt"){
        if($QA -or $Serial){throw 'QA and serial reference builds require the repository scripts and a new root'}
        $null=New-Item -ItemType Directory -Force -Path $Root
        Copy-Item -LiteralPath "$PSScriptRoot\src" -Destination $src -Recurse
    }else{
        Invoke-CheckedBuild git @('clone','--depth','1','--branch','v0.5.7.2-pr99-alpha.9','https://github.com/Illustar0/usvfs.git',$src)
        if((git -C $src rev-parse HEAD) -ne $pin){throw 'Wrong alpha.9 revision'}
        $patchArgs=@('-C',$src,'apply')
        if($Serial){$patchArgs+='--exclude=src/usvfs_dll/usvfs.cpp'}
        Invoke-CheckedBuild git ($patchArgs + "$PSScriptRoot\optional.patch")
        if($Serial){
            $version="$src\include\usvfs\usvfs_version.h"
            (Get-Content $version -Raw).Replace('opt.2b','opt.2a') | Set-Content $version -NoNewline
        }
        if($QA){
            $null=New-Item -ItemType Directory -Path "$Root\stock"
            git -C $src show HEAD:src/shared/tree_container.h | Set-Content "$Root\stock\stock_tree_container.h"
            git -C $src show HEAD:src/shared/directory_tree.h | Set-Content "$Root\stock\directory_tree.h"
            Add-Content "$src\CMakeLists.txt" '
if(DEFINED OPTIONAL_QA)
  include("${OPTIONAL_QA}/qa.cmake")
endif()'
        }
    }
}
$expected=if($Serial){'alpha.9-opt.2a'}else{'alpha.9-opt.2b'}
if(!(Select-String -LiteralPath "$src\include\usvfs\usvfs_version.h" -SimpleMatch $expected -Quiet)){throw 'Use a fresh dedicated build root'}
Import-Module "$VisualStudio\Common7\Tools\Microsoft.VisualStudio.DevShell.dll"
Enter-VsDevShell -VsInstallPath $VisualStudio -SkipAutomaticLocation -DevCmdArguments "-arch=$Arch -host_arch=x64" | Out-Null
$env:VCPKG_ROOT=(Resolve-Path -LiteralPath $Vcpkg).Path
$env:VCPKG_DISABLE_METRICS=1
$env:VCPKG_MAX_CONCURRENCY="$Jobs"
$options=@('-S',$src,'-B',"$Root\$Arch",'-G','Ninja',
    "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake",
    "-DVCPKG_TARGET_TRIPLET=$Arch-windows-static-md",'-DCMAKE_BUILD_TYPE=Release',
    '-DCMAKE_SHARED_LINKER_FLAGS=/PDBALTPATH:%_PDB%','-DCMAKE_EXE_LINKER_FLAGS=/PDBALTPATH:%_PDB%',
    '-DBUILD_TESTING=OFF','-DUSVFS_BUILD_BENCHMARKS=OFF','-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj')
$targets=@('usvfs_proxy')
if($QA){
    $options+=@("-DOPTIONAL_QA=$PSScriptRoot","-DOPTIONAL_STOCK=$Root\stock")
    $targets+=@('tree_stock','tree_candidate','Edge','Controller')
    if($Arch -eq 'x64'){$targets+='tree_refusal'}
}
Invoke-CheckedBuild cmake $options
Invoke-CheckedBuild cmake (@('--build',"$Root\$Arch",'--target')+$targets+@('-j',"$Jobs"))
$null=New-Item -ItemType Directory -Force -Path "$Root\candidate"
foreach($file in "$src\lib\usvfs_$Arch.dll","$src\bin\usvfs_proxy_$Arch.exe"){
    Copy-Item -LiteralPath $file -Destination "$Root\candidate"
    Get-FileHash -LiteralPath $file
}
