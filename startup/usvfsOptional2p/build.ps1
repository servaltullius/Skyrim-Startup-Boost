# SPDX-License-Identifier: GPL-3.0-or-later
# Use a dedicated build directory. Never installs into MO2.
param(
    [Parameter(Mandatory)][string]$Root,
    [string]$Vcpkg = "$HOME\vcpkg",
    [string]$VisualStudio,
    [ValidateSet('both','x86','x64')][string]$Arch='both',
    [int]$Jobs=4,
    [switch]$QA
)
$ErrorActionPreference='Stop'
$Root=[IO.Path]::GetFullPath($Root)
$pin='5f803d57295c6e485ca094e225b4bc03ab18d48a'
if(!$VisualStudio){
    $where="${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $VisualStudio = & $where -version '[17.0,18.0)' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$VisualStudio){throw 'Provide -VisualStudio with x64 and x86 MSVC tools installed'}
}
if($Arch -eq 'both'){
    foreach($a in 'x64','x86'){
        pwsh -NoProfile -File $PSCommandPath -Root $Root -Vcpkg $Vcpkg -VisualStudio $VisualStudio -Arch $a -Jobs $Jobs -QA:$QA
        if($LASTEXITCODE){throw "Build failed for $a"}
    }
    return
}
function Invoke-CheckedBuild([string]$Program,[string[]]$Arguments) {
    & $Program @Arguments
    if($LASTEXITCODE){throw "$Program failed ($LASTEXITCODE)"}
}
if ($QA) { $Root = "$Root\qa" }
$src="$Root\src"
if (!$QA -and (Test-Path "$Root\stock")) {throw 'Use a clean release root'}
if(!(Test-Path -LiteralPath $src)){
    if(Test-Path -LiteralPath "$PSScriptRoot\src\CMakeLists.txt"){
        if($QA){throw 'QA builds require the repository scripts and a new root'}
        $null=New-Item -ItemType Directory -Force -Path $Root
        Copy-Item -LiteralPath "$PSScriptRoot\src" -Destination $src -Recurse
    }else{
        Invoke-CheckedBuild git @('clone','--depth','1','--branch','v0.5.7.2-pr99-alpha.9','https://github.com/Illustar0/usvfs.git',$src)
        if((git -C $src rev-parse HEAD) -ne $pin){throw 'Wrong alpha.9 revision'}
        Invoke-CheckedBuild git @('-C',$src,'apply',"$PSScriptRoot\optional.patch")
    }
}
if($QA -and !(Test-Path "$Root\stock")){
    $null=New-Item -ItemType Directory -Path "$Root\stock"
    git -C $src show HEAD:src/shared/tree_container.h | Set-Content "$Root\stock\stock_tree_container.h"
    git -C $src show HEAD:src/shared/directory_tree.h | Set-Content "$Root\stock\directory_tree.h"
    Add-Content "$src\CMakeLists.txt" '
if(DEFINED OPTIONAL_QA)
  include("${OPTIONAL_QA}/qa.cmake")
endif()'
}
$expected='alpha.9-opt.2p.1'
if(!(Select-String -LiteralPath "$src\include\usvfs\usvfs_version.h" -SimpleMatch $expected -Quiet)){throw 'Use a fresh dedicated build root'}
$env:PATH="${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer;$env:PATH"
Import-Module "$VisualStudio\Common7\Tools\Microsoft.VisualStudio.DevShell.dll"
Enter-VsDevShell -VsInstallPath $VisualStudio -SkipAutomaticLocation -DevCmdArguments "-arch=$Arch -host_arch=x64 -vcvars_ver=14.44" | Out-Null
if($env:VCToolsVersion -notlike '14.44.*' -or $env:VisualStudioVersion -ne '17.0'){throw 'Requires VS 2022 v143 14.44'}
$env:VCPKG_VISUAL_STUDIO_PATH=$VisualStudio
$env:VCPKG_ROOT=(Resolve-Path -LiteralPath $Vcpkg).Path
$env:VCPKG_DISABLE_METRICS=1
$env:VCPKG_MAX_CONCURRENCY="$Jobs"
$options=@('-S',$src,'-B',"$Root\$Arch",'-G','Ninja',
    "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake",
    "-DVCPKG_OVERLAY_TRIPLETS=$PSScriptRoot\triplets",
    "-DVCPKG_TARGET_TRIPLET=$Arch-windows-static-md",'-DCMAKE_BUILD_TYPE=Release',
    '-DCMAKE_SHARED_LINKER_FLAGS=/SUBSYSTEM:CONSOLE /PDBALTPATH:%_PDB%','-DCMAKE_EXE_LINKER_FLAGS=/PDBALTPATH:%_PDB%',
    '-DBUILD_TESTING=OFF','-DUSVFS_BUILD_BENCHMARKS=OFF','-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj')
$targets=@('usvfs_proxy')
if($QA){
    $options+=@("-DOPTIONAL_QA:PATH=$PSScriptRoot","-DOPTIONAL_STOCK:PATH=$Root\stock")
    $targets=@('tree_stock','tree_candidate','Edge','Controller','Boundary','Recovery')
    if($Arch -eq 'x64'){$targets+=@('tree_refusal','BoundaryDouble')}
}
Invoke-CheckedBuild cmake $options
Invoke-CheckedBuild cmake (@('--build',"$Root\$Arch",'--target')+$targets+@('-j',"$Jobs"))
if ($QA) { return }
$null=New-Item -ItemType Directory -Force -Path "$Root\candidate"
foreach($file in "$src\lib\usvfs_$Arch.dll","$src\bin\usvfs_proxy_$Arch.exe"){
    Copy-Item -LiteralPath $file -Destination "$Root\candidate"
    Get-FileHash -LiteralPath $file
}
