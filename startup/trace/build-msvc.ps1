# Use an x64 developer shell and the same CommonLib and dependency builds as build.ps1.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$CommonLibRoot,
    [Parameter(Mandatory)][string]$DirectXMathInclude,
    [Parameter(Mandatory)][string]$DirectXTKRoot,
    [Parameter(Mandatory)][string]$SpdlogRoot,
    [switch]$WorldIds,
    [switch]$Breakdown,
    [switch]$CellDetail,
    [switch]$SpellCheck,
    [switch]$SpellAudit,
    [switch]$BeforeD3D,
    [switch]$IniAudit,
    [switch]$IniFast,
    [switch]$ScanTrial,
    [switch]$StartupSuite,
    [switch]$StartupIni,
    [switch]$StartupProfile,
    [switch]$StartupShaders,
    [switch]$StartupD3DCache,
    [switch]$TestD3DCache,
    [switch]$ChildWalk,
    [switch]$TestOptionalStorage,
    [switch]$SeparateLocalBuild,
    [switch]$SeparatePreparedBuild,
    [switch]$StartupForms,
    [switch]$StartupPixels,
    [switch]$StartupTraffic,
    [switch]$StartupCensus,
    [switch]$StartupFileCost,
    [switch]$StartupBlocks,
    [switch]$StartupOutlines,
    [string]$CompressionRoot,
    [switch]$StartupWait,
    [switch]$StartupBulk,
    [switch]$StartupSchedule,
    [switch]$StartupPlacement,
    [switch]$StartupHandoff,
    [switch]$StartupComplement,
    [switch]$EarlyPlacement,
    [switch]$EarlyCore,
    [string]$TrainingDirectory,
    [switch]$StartupPacing,
    [switch]$StartupPaths,
    [string]$BuildRoot,
    [switch]$LocalBuild
)
$ErrorActionPreference = 'Stop'
if ($TestD3DCache -and !$StartupD3DCache) { throw 'Use TestD3DCache with StartupD3DCache.' }
if ($StartupD3DCache) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'StartupD3DCache','TestD3DCache','LocalBuild') {
            throw 'Select the standalone D3D cache only.'
        }
    }
}
if ($EarlyCore -and (!$EarlyPlacement -or $TrainingDirectory)) {
    throw 'EarlyCore requires its own EarlyPlacement build without training.'
}
if ($TestOptionalStorage -and !($StartupForms -or $StartupPixels -or $StartupPacing)) {
    throw 'Select an optional integration to test.'
}
foreach ($key in 'CommonLibRoot','DirectXMathInclude','DirectXTKRoot','SpdlogRoot') {
    Set-Variable -Name $key -Value (Resolve-Path -LiteralPath (Get-Variable -Name $key -ValueOnly)).ProviderPath
}
. "$PSScriptRoot\..\BuildRoot.ps1"
$buildDir = Get-SkyrimStartupBuildDirectory -BuildRoot $BuildRoot -Component native -LocalBuild:$LocalBuild
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..\..')
try {
    $out = Join-Path $buildDir 'windows\x64\releasedbg'
    if ($SpellAudit) {
        if ($SpellCheck) { throw 'Choose one spell capture name.' }
        $SpellCheck = $true
    }
    if ($StartupIni) { $StartupSuite=$true }
    if ($CellDetail) { $Breakdown = $true }
    $stem = if ($CellDetail) { 'SkyrimLoadTraceCells' } elseif ($Breakdown) { 'SkyrimLoadTraceDetail' } elseif ($WorldIds) { 'SkyrimLoadTraceWorld' } else { 'SkyrimLoadTrace' }
    $source = '.\startup\trace\Plugin.cpp'
    if ($StartupOutlines) {
        if ($StartupTraffic -or $StartupBlocks) { throw 'Select StartupOutlines alone.' }
        $StartupTraffic = $true
    }
    if ($StartupBlocks) {
        if ($StartupTraffic -or !$CompressionRoot) { throw 'Select StartupBlocks alone and provide CompressionRoot.' }
        $CompressionRoot = (Resolve-Path -LiteralPath $CompressionRoot).ProviderPath
        foreach ($leaf in ('zlib\zlib.h','cmake-out\cellz.lib')) {
            if (!(Test-Path -LiteralPath (Join-Path $CompressionRoot $leaf) -PathType Leaf)) { throw "Missing $leaf" }
        }
        $StartupTraffic = $true
    }
    if ($StartupFileCost) {
        if ($StartupCensus) { throw 'Choose one file profiler.' }
        $StartupCensus = $true
    }
    if ($StartupComplement) {
        if ($StartupPlacement -or $EarlyPlacement -or $StartupSchedule -or $StartupHandoff) { throw 'Select a single CPU assignment build.' }
        $StartupPlacement = $true
    }
    if ($StartupHandoff) {
        if ($StartupPlacement -or $EarlyPlacement -or $StartupSchedule) { throw 'Select one scheduler build.' }
        $StartupPlacement = $true
    }
    if ($EarlyPlacement) {
        if ($StartupSchedule -or $StartupPlacement) { throw 'Select one scheduler.' }
        $StartupSchedule = $true
    }
    if ($StartupPlacement) {
        if ($StartupSchedule) { throw 'Select either placement or priority.' }
        $StartupSchedule = $true
    }
    if ($StartupTraffic -or $StartupCensus -or $StartupWait -or $StartupBulk -or $StartupSchedule -or $StartupPacing -or $StartupPaths) {
        if (([int][bool]$StartupTraffic + [int][bool]$StartupCensus + [int][bool]$StartupWait + [int][bool]$StartupBulk + [int][bool]$StartupSchedule + [int][bool]$StartupPacing + [int][bool]$StartupPaths) -ne 1) { throw 'Choose one profiler.' }
        if ($StartupForms -or $StartupPixels -or $ChildWalk -or $StartupSuite -or $StartupProfile -or $StartupShaders -or $ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Choose one startup probe.'
        }
        $stem = 'SkyrimStartupTraffic'
        $source = '.\startup\traffic\StartupTraffic.cpp'
        if ($StartupOutlines) {
            $stem = 'SkyrimStartupOutlines'
            $source = '.\startup\outlines\StartupOutlines.cpp'
        }
        if ($StartupBlocks) {
            $stem = 'SkyrimStartupBlocks'
            $source = '.\startup\inflate\StartupBlocks.cpp'
        }
        if ($StartupPaths) {
            $stem = 'SkyrimStartupPaths'
            $source = '.\startup\paths\StartupPaths.cpp'
        }
        if ($StartupPacing) {
            $stem = 'SkyrimStartupPacing'
            $source = '.\startup\pacing\StartupPacing.cpp'
        }
        if ($StartupSchedule) {
            $stem = if ($StartupPlacement) { 'SkyrimStartupPlacement' } else { 'SkyrimStartupSchedule' }
            if ($StartupHandoff) { $stem = 'SkyrimStartupHandoff' }
            if ($StartupComplement) { $stem = 'SkyrimStartupComplement' }
            $source = '.\startup\schedule\StartupSchedule.cpp'
            if ($EarlyPlacement) {
                $stem = 'ActiveStartup'
                if ($EarlyCore) { $stem = 'ActiveStartupCore' }
                $source = '.\startup\schedule\ActiveStartup.cpp'
            }
        }
        if ($StartupBulk) {
            $stem = 'SkyrimStartupBulk'
            $source = '.\startup\bulk\StartupBulk.cpp'
        }
        if ($StartupWait) {
            $stem = 'SkyrimStartupWait'
            $source = '.\startup\wait\StartupWait.cpp'
        }
        if ($StartupCensus) {
            $stem = if ($StartupFileCost) { 'ActiveFileCost' } else { 'SkyrimStartupCensus' }
            $source = '.\startup\census\StartupCensus.cpp'
        }
    }
    if ($StartupForms -or $StartupPixels) {
        if ($StartupForms -and $StartupPixels) { throw "Select one feature." }
        if ($ChildWalk -or $StartupSuite -or $StartupProfile -or $StartupShaders -or $ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Use StartupForms or StartupPixels alone.'
        }
        $stem = if ($StartupForms) { 'SkyrimStartupForms' } else { 'SkyrimStartupPixels' }
        $source = if ($StartupForms) { '.\startup\resolve\StartupForms.cpp' } else { '.\startup\pixels\StartupPixels.cpp' }
    }
    if ($ChildWalk) {
        if ($StartupSuite -or $StartupProfile -or $StartupShaders -or $ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Use ChildWalk alone.'
        }
        $stem = 'SkyrimChildWalk'
        $source = '.\startup\children\ChildWalk.cpp'
    }
    if ($StartupD3DCache) {
        $stem='StartupD3DCache'
        $source='.\startup\shaders\StartupD3DCache.cpp'
    }
    if ($StartupShaders) {
        if ($StartupSuite -or $StartupProfile -or $ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Use StartupShaders alone.'
        }
        $stem = 'SkyrimStartupShaders'
        $source = '.\startup\shaders\StartupShaders.cpp'
    }
    if ($StartupProfile) {
        if ($StartupSuite -or $ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Use StartupProfile alone.'
        }
        $stem = 'SkyrimStartupProfile'
        $source = '.\startup\perf\StartupProfile.cpp'
    }
    if ($StartupSuite) {
        if ($ScanTrial -or $IniFast -or $IniAudit -or $SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D) {
            throw 'Use StartupSuite alone.'
        }
        $stem = if ($StartupIni) { 'SkyrimLoadTraceIniPlus' } else { 'SkyrimLoadTraceSuite' }
        $source = '.\startup\trace\IniTrial.cpp'
    }
    if ($ScanTrial) {
        if ($SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D -or $IniAudit -or $IniFast) {
            throw 'ScanTrial is a separate test.'
        }
        $stem = 'SkyrimLoadTraceScan'
        $source = '.\startup\scan\ScanTrial.cpp'
    }
    if ($IniAudit -or $IniFast) {
        if ($SpellCheck -or $Breakdown -or $WorldIds -or $BeforeD3D -or ($IniAudit -and $IniFast)) {
            throw 'Select only one INI experiment.'
        }
        $stem = if ($IniFast) { 'SkyrimLoadTraceIniFast' } else { 'SkyrimLoadTraceIniAudit' }
        $source = '.\startup\trace\IniTrial.cpp'
    }
    if ($BeforeD3D) {
        if ($SpellCheck -or $Breakdown -or $WorldIds) { throw 'BeforeD3D is a separate test.' }
        $stem = 'SkyrimLoadTraceBeforeD3D'
        $source = '.\startup\trace\BeforeD3D.cpp'
    }
    if ($SpellCheck) {
        if ($Breakdown -or $WorldIds) { throw 'SpellCheck is a separate test.' }
        $stem = if ($SpellAudit) { 'SkyrimSpellAudit' } else { 'SkyrimLoadTraceSpells' }
        $source = '.\startup\trace\SpellCheck.cpp'
    }
    if ($SeparatePreparedBuild) {
        if ($SeparateLocalBuild -or $stem -notin 'SkyrimStartupForms','SkyrimStartupPixels') {
            throw 'Choose only a prepared optional client.'
        }
        $stem += 'Prepared'
    }
    if ($SeparateLocalBuild) {
        if ($stem -notin 'SkyrimStartupForms','SkyrimStartupPixels') { throw 'Select one local client.' }
        $stem += 'Local'
    }
    if ($TrainingDirectory) {
        $training = Get-Item -LiteralPath $TrainingDirectory
        $private = Get-Item -LiteralPath '.local'
        if ($stem -ne 'ActiveStartup' -or !$EarlyPlacement -or !$training.PSIsContainer -or $training.LinkType -or
            $training.Parent.FullName -ne $private.FullName -or
            !(Test-Path -LiteralPath (Join-Path $training.FullName 'TrainingTarget.h') -PathType Leaf)) {
            throw 'Compiler training requires a separate private build of ActiveStartup.'
        }
        $stem = 'ActiveStartupTraining'
    }
    $base = "$out\$stem"
    foreach ($file in @("$out\commonlibsse-ng.lib","$CommonLibRoot\include\RE\Skyrim.h",
            "$DirectXMathInclude\DirectXMath.h","$DirectXTKRoot\lib\DirectXTK.lib","$SpdlogRoot\lib\spdlog.lib")) {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing build dependency $file" }
    }
    $sdkFlags = Get-SkyrimStartupSdkFlags -BuildDirectory $buildDir
    $compile = @('/nologo','/MD','/Zi','/FS',"/Fd$out\compile.$stem.pdb",'/O2','/std:c++23preview',
        "/I$CommonLibRoot\include",'/DNOMINMAX','/DWIN32_LEAN_AND_MEAN','/DHAS_SKYRIM_MULTI_TARGETING=1',
        '/DENABLE_SKYRIM_SE=1','/DENABLE_SKYRIM_AE=1','/DSKSE_SUPPORT_PATCH_SAFETY=1',
        '/DSPDLOG_COMPILED_LIB','/DSPDLOG_USE_STD_FORMAT','/DSPDLOG_WCHAR_TO_UTF8_SUPPORT',
        '/external:W0',"/external:I$DirectXMathInclude","/external:I$DirectXTKRoot\include",
        "/external:I$SpdlogRoot\include",'/EHsc','/permissive-','/Zc:preprocessor','/constexpr:steps2000000',
        '/DNDEBUG','/Isrc','/utf-8','/bigobj','/c',"/Fo$base.obj",$source)
    if ($SeparatePreparedBuild) { $compile += '/DSTARTUP_PREPARE=1' }
    if ($TrainingDirectory) { $compile += @('/DSTARTUP_COMPILER_TRAINING=1',"/I$($training.FullName)") }
    if ($WorldIds -or $Breakdown) { $compile += '/DTRACE_WORLD_IDS=1' }
    if ($Breakdown) { $compile += '/DTRACE_BREAKDOWN=1' }
    if ($CellDetail) { $compile += '/DTRACE_CELLS=1' }
    if ($IniFast -or $StartupSuite) { $compile += '/DINI_FAST=1' }
    if ($StartupSuite) { $compile += '/DSTARTUP_SUITE=1' }
    if ($StartupIni) { $compile += '/DSTARTUP_TRAIN_INI=1' }
    if ($SpellAudit) { $compile += '/DSPELL_AUDIT=1' }
    if ($StartupPlacement) { $compile += '/DSTARTUP_PLACEMENT=1' }
    if ($StartupHandoff) { $compile += '/DSTARTUP_HANDOFF=1' }
    if ($StartupComplement) { $compile += '/DSTARTUP_COMPLEMENT=1' }
    if ($EarlyCore) { $compile += '/DSTARTUP_EARLY_CORE=1' }
    if ($StartupFileCost) { $compile += '/DSTARTUP_FILECOST=1' }
    if ($StartupBlocks) { $compile += "/I$CompressionRoot\zlib" }
    $compile += $sdkFlags.Include
    if ($StartupD3DCache) {
        $mh=@(Get-ChildItem -LiteralPath (Join-Path $buildDir '.gens\commonlibsse-ng\windows\x64\releasedbg') -Recurse -Filter 'MinHook.h' -File)
        if ($mh.Count -ne 1) { throw 'Missing the CommonLib MinHook dependency.' }
        $mhSrc=Join-Path $mh[0].Directory.Parent.FullName 'src'
        $compile+="/I$($mh[0].DirectoryName)"
        $mhObj=@()
        foreach ($unit in 'buffer','hook','trampoline') {
            $o="$base.$unit.obj"
            $flags=@('/nologo','/MD','/external:W0','/O2','/DNDEBUG','/c',"/Fo$o","$mhSrc\$unit.c") + $sdkFlags.Include
            cl.exe @flags
            if ($LASTEXITCODE) { throw "MinHook $unit compile failed" }
            $mhObj+=$o
        }
        if ($TestD3DCache) {
            $test="$base.Tests"
            $testFlags=@($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
            cl.exe @testFlags "/Fo$test.obj" tests\StartupD3DCache.cpp
            if ($LASTEXITCODE) { throw 'Compiler cache test compilation failed' }
            $testLink=@('/nologo','/machine:x64',"/out:$test.exe","$test.obj","/libpath:$out",'commonlibsse-ng.lib','bcrypt.lib','d3dcompiler.lib') + $mhObj + $sdkFlags.Library
            link.exe @testLink
            if ($LASTEXITCODE) { throw 'Compiler cache test link failed' }
            $testDir=Join-Path $out ("ShaderTest-"+[guid]::NewGuid().ToString('N'))
            [void][IO.Directory]::CreateDirectory($testDir)
            foreach ($mode in 'cold','hot') {
                & "$test.exe" $testDir $mode
                if ($LASTEXITCODE) { throw "Compiler cache test $mode failed" }
            }
        }
    }
    cl.exe @compile
    if ($LASTEXITCODE) { throw 'Trace compile failed' }
    $libs = @('/nologo','/machine:x64',"/libpath:$out","/libpath:$DirectXTKRoot\lib","/libpath:$SpdlogRoot\lib",
        '/opt:ref','/opt:icf','/debug',"/pdb:$base.pdb",'commonlibsse-ng.lib','DirectXTK.lib','spdlog.lib',
        'advapi32.lib','bcrypt.lib','d3d11.lib','d3dcompiler.lib','dbghelp.lib','dxgi.lib','ole32.lib',
        'shell32.lib','user32.lib','version.lib','/DLL',"/OUT:$base.dll","$base.obj")
    $libs += $sdkFlags.Library
    if ($StartupD3DCache) { $libs += $mhObj }
    if ($StartupBlocks) { $libs += "$CompressionRoot\cmake-out\cellz.lib" }
    if ($StartupForms -or $StartupPixels -or $StartupPacing) {
        # Compile a separate, checked library object for the three optional
        # integrations. No dependency checkout or other DLL is modified.
        $generated="$base.Optional.cpp"
        $hde=@(Get-ChildItem -LiteralPath (Join-Path $buildDir '.gens\commonlibsse-ng\windows\x64\releasedbg') -Recurse -Filter 'hde64.h' -File)
        if ($hde.Count -ne 1) { throw 'Expected the original CommonLib instruction-length decoder.' }
        $optionFlags=@($compile | Where-Object {$_ -ne $source -and $_ -ne "/Fo$base.obj"})
        $optionFlags+="/I$($hde[0].DirectoryName)"
        $optionFlags+='/Istartup\combo'
        if ($TestOptionalStorage) {
            $mock="$out\OptionalFailureTest.cpp"
            & "$PSScriptRoot\..\combo\prepare-optional.ps1" -CommonLibRoot $CommonLibRoot -Output $mock -SimulateFailure
            cl.exe @optionFlags "/Fo$out\OptionalFailureTest.obj" $mock
            if ($LASTEXITCODE) { throw 'Allocation failure model compile failed' }
            cl.exe @optionFlags "/Fo$out\OptionalStorageTest.obj" tests\OptionalStorage.cpp
            if ($LASTEXITCODE) { throw 'Allocation test compile failed' }
            $testLibs=@($libs | Where-Object {$_ -ne '/DLL' -and $_ -ne "$base.obj" -and $_ -notlike '/out:*' -and $_ -notlike '/pdb:*'})
            link.exe @testLibs "/out:$out\OptionalStorageTest.exe" "/pdb:$out\OptionalStorageTest.pdb" "$out\OptionalFailureTest.obj" "$out\OptionalStorageTest.obj"
            if ($LASTEXITCODE) { throw 'Allocation test link failed' }
            & "$out\OptionalStorageTest.exe"
            if ($LASTEXITCODE) { throw 'Allocation test failed' }
        }
        & "$PSScriptRoot\..\combo\prepare-optional.ps1" -CommonLibRoot $CommonLibRoot -Output $generated
        cl.exe @optionFlags "/Fo$base.Optional.obj" $generated
        if ($LASTEXITCODE) { throw 'Optional CommonLib object compile failed' }
        $libs+="$base.Optional.obj"
    }
    link.exe @libs
    if ($LASTEXITCODE) { throw 'Trace link failed' }
    $exports = dumpbin.exe /nologo /exports "$base.dll"
    foreach ($item in 'SKSEPlugin_Load','SKSEPlugin_Query','SKSEPlugin_Version') {
        if (!($exports -match "\b$item\b")) { throw "Missing export $item" }
    }
    Get-FileHash -LiteralPath "$base.dll"
} finally {
    Pop-Location
}
