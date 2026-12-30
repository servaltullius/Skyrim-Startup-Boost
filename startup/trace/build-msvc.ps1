# Use an x64 developer shell and the same CommonLib and dependency builds as build.ps1.
[CmdletBinding()]
param(
    [string]$CommonLibRoot = $env:COMMONLIBSSE_ROOT,
    [string]$DirectXMathInclude,
    [string]$DirectXTKRoot,
    [string]$SpdlogRoot,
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
    [switch]$StartupFontCache,
    [switch]$TestFontCache,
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
    [switch]$LocalBuild,
    [switch]$ActiveToolhelpFast,
    [switch]$TestToolhelpFast,
    [switch]$StartupVMSync,
    [switch]$TestVMSync,
    [switch]$ActiveStartupSuite,
    [switch]$TestStartupSuite,
    [switch]$OarTrial,
    [switch]$Beta1,
    [switch]$Beta2,
    [switch]$NexusTrial,
    [switch]$Universal,
    [switch]$RaceProbeTrial,
    [switch]$ArchiveTrial,
    [switch]$OarLengthTrial,
    [switch]$OarNameTrial,
    [switch]$ModexCellTrial,
    [switch]$PgRuleTrial,
    [switch]$LiveWalkTrial,
    [switch]$MissingFileTrial,
    [switch]$SteamInputTrial,
    [switch]$AddressListTrial,
    [switch]$PluginMemoryTrial,
    [switch]$Runtime170104,
    [string]$WalkTestImage,
    [string[]]$GameTestImages=@(),
    [switch]$MenuFaceTrial,
    [string[]]$MenuTestImage,
    [switch]$ImageTrial,
    [string]$ImageRoot,
    [string[]]$ImageTestFiles,
    [string]$PgTestImage,
    [string[]]$ModexTestImage,
    [string[]]$OarTestImages,
    [switch]$SceneRegistryTrial,
    [switch]$PipelineTrial,
    [switch]$Phase3,
    [switch]$QueryTrial,
    [switch]$LoaderStudy,
    [switch]$OverlapStudy,
    [switch]$AttrTrial,
    [switch]$ComboTrial,
    [switch]$EngineTrial,
    [switch]$OarFclTrial,
    [switch]$KidTrial,
    [switch]$RootTrial,
    [switch]$CastTrial,
    [switch]$FileTrial,
    [switch]$SourceTrial,
    [string]$PrebuiltLibDir
)
$ErrorActionPreference = 'Stop'
function Assert-LocationNodeUnwind([string]$Path) {
    $table = dumpbin.exe /nologo /unwindinfo $Path
    if ($LASTEXITCODE) { throw 'LocationNode unwind dump failed' }
    if ($Path.EndsWith('.obj')) {
        # COFF dumpbin lists the function table but does not decode UNWIND_INFO.
        # One code at offset 4, UWOP_ALLOC_SMALL with OpInfo 6 = (6+1)*8.
        $raw = dumpbin.exe /nologo /section:.xdata /rawdata $Path
        if ($LASTEXITCODE -or !($table -match 'Function Table #\d+ \(1\)') -or
            !($raw -match '^\s*00000000: 01 04 01 00 04 62 00 00\b')) {
            throw 'Invalid LocationNode object unwind data'
        }
    } else {
        $entry = '(?m)^[ \t]*(?:[0-9A-F]{8}\s+){4}LocationNode\s+' +
            'Unwind version: 1\s+Unwind flags: None\s+Size of prologue: 0x04\s+' +
            'Count of codes: 1\s+Unwind codes:\s+04: ALLOC_SMALL, size=0x38\b'
        if (($table -join "`n") -notmatch $entry) { throw 'Invalid LocationNode DLL unwind data' }
    }
    Write-Output "PASS dumpbin /unwindinfo $(Split-Path $Path -Leaf) LocationNode ALLOC_SMALL 0x38"
}

function Restore-SuiteFixtures($Fixtures) {
    $failed = 0
    foreach ($fixture in $Fixtures) {
        try {
            [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory(
                $fixture,'OnlyErrorDialogs','SendToRecycleBin')
        } catch {
            ++$failed
            Write-Warning "Cannot recycle $(Split-Path $fixture -Leaf) ($($_.Exception.GetType().Name))" -WarningAction Continue
        }
    }
    return $failed
}

if ($Runtime170104 -and (!$PluginMemoryTrial -or !$Universal)) { throw 'Runtime170104 requires the universal PluginMemory build.' }
if ($SteamInputTrial -and !$MissingFileTrial) { throw 'SteamInputTrial needs MissingFileTrial.' }
if ($AddressListTrial -and !$SteamInputTrial) { throw 'AddressListTrial needs SteamInputTrial.' }
if ($PluginMemoryTrial -and !$AddressListTrial) { throw 'PluginMemoryTrial needs AddressListTrial.' }
if ($MissingFileTrial -and !$LiveWalkTrial) { throw 'MissingFileTrial needs LiveWalkTrial.' }
if ($LiveWalkTrial -and !$MenuFaceTrial) { throw 'LiveWalkTrial needs MenuFaceTrial.' }
if ($MenuFaceTrial -and !$ImageTrial) { throw 'MenuFaceTrial needs ImageTrial.' }
if ($ImageTrial) {
    if (!$PgRuleTrial -or !$ImageRoot) { throw 'ImageTrial needs PgRuleTrial and external NanoSVG headers.' }
    $ImageRoot = (Resolve-Path -LiteralPath $ImageRoot).ProviderPath
    if ((Get-FileHash -LiteralPath "$ImageRoot\nanosvg.h").Hash -ne 'E1858FE42CB869109208A3D1BC8202F51617F6A88A95CBB2F9E20E24D151B75D' -or
        (Get-FileHash -LiteralPath "$ImageRoot\nanosvgrast.h").Hash -ne 'BA13345F9E18B030229F28FADB1D7D28E56613E0D867271CA3E79BEEBF025775') {
        throw 'Use the Wheeler PDB matched NanoSVG headers.'
    }
}
if ($PgRuleTrial -and !$ModexCellTrial) { throw 'PgRuleTrial needs ModexCellTrial.' }
if ($ModexCellTrial -and (!$OarNameTrial -or !$CompressionRoot -or
    !(Test-Path -LiteralPath "$CompressionRoot\zlib\zlib.h" -PathType Leaf) -or
    !(Test-Path -LiteralPath "$CompressionRoot\cmake-out\cellz.lib" -PathType Leaf))) {
    throw 'ModexCellTrial needs OarNameTrial and the external cellz library.'
}
if ($OarNameTrial -and (!$ArchiveTrial -or $OarLengthTrial)) { throw 'OarNameTrial needs ArchiveTrial, without OarLengthTrial.' }
if ($OarTestImages) {
    if (!$OarNameTrial -or !$TestStartupSuite -or $OarTestImages.Count -lt 2) {
        throw 'OarTestImages needs OarNameTrial, TestStartupSuite and local OAR images, 3.0.2 (BX) and 3.2.1 (DI) first.'
    }
    $OarTestImages = @($OarTestImages | ForEach-Object { (Resolve-Path -LiteralPath $_ -ErrorAction Stop).Path })
}
if ($OarLengthTrial -and !$ArchiveTrial) { throw 'OarLengthTrial requires ArchiveTrial.' }
if ($ArchiveTrial -and !$RaceProbeTrial) { throw 'ArchiveTrial requires RaceProbeTrial.' }
if ($RaceProbeTrial -and !$Universal) { throw 'RaceProbeTrial requires Universal.' }
if ($Universal -and (!$NexusTrial -or $SceneRegistryTrial -or $PipelineTrial)) { throw 'Universal requires NexusTrial alone.' }
if ($SceneRegistryTrial -and (!$NexusTrial -or $PipelineTrial)) { throw 'SceneRegistryTrial requires NexusTrial alone.' }
if ($PipelineTrial -and !$NexusTrial) { throw 'PipelineTrial requires NexusTrial.' }
if ($NexusTrial) {
    if ($Beta2) { throw 'Choose NexusTrial or Beta2.' }
    $Beta2 = $true
}
if ($Beta2) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'ActiveStartupSuite','TestStartupSuite','Beta2','NexusTrial','Universal','RaceProbeTrial','ArchiveTrial','OarLengthTrial','OarNameTrial','ModexCellTrial','PgRuleTrial','LiveWalkTrial','MissingFileTrial','SteamInputTrial','AddressListTrial','PluginMemoryTrial','Runtime170104','MenuFaceTrial','ImageTrial','SceneRegistryTrial','PipelineTrial') {
            throw 'Beta2 excludes other build modes and experiments.'
        }
    }
    $Beta1 = $true  # shared release sources, compiler flags and path maps
}
if ($EngineTrial) {
    if ($ComboTrial) { throw 'EngineTrial already includes ComboTrial.' }
    $ComboTrial = $true
}
if ($ComboTrial -and ($KidTrial -or $OarFclTrial)) { throw 'ComboTrial already includes KidTrial and OarFclTrial.' }
if ($OarFclTrial -and (!$Phase3 -or !$SourceTrial -or $KidTrial -or $AttrTrial -or $RootTrial -or $OverlapStudy -or $LoaderStudy -or $QueryTrial)) { throw 'OarFclTrial requires Phase3 and SourceTrial alone.' }
if (($KidTrial -or $ComboTrial) -and (!$Phase3 -or !$SourceTrial -or $AttrTrial -or $RootTrial -or $OverlapStudy -or $LoaderStudy -or $QueryTrial)) { throw 'KidTrial or ComboTrial requires Phase3 and SourceTrial alone.' }
if ($AttrTrial -and (!$Phase3 -or !$SourceTrial -or $RootTrial -or $OverlapStudy -or $LoaderStudy -or $QueryTrial)) { throw 'AttrTrial requires Phase3 and SourceTrial alone.' }
if ($RootTrial -and (!$Phase3 -or !$SourceTrial -or $OverlapStudy -or $LoaderStudy -or $QueryTrial)) { throw 'RootTrial requires Phase3 and SourceTrial alone.' }
if ($OverlapStudy -and (!$Phase3 -or !$SourceTrial -or $LoaderStudy -or $QueryTrial)) { throw 'OverlapStudy requires Phase3 and SourceTrial alone.' }
if ($LoaderStudy -and (!$Phase3 -or !$SourceTrial -or $QueryTrial)) { throw 'LoaderStudy requires Phase3 and SourceTrial alone.' }
if ($QueryTrial -and !$Phase3) { throw 'QueryTrial requires Phase3.' }
if ($Phase3) {
    if ($Beta1 -or $FileTrial -or $CastTrial) { throw 'Phase3 uses its own experimental build.' }
    $Beta1 = $true
    $OarTrial = $true
} elseif ($Beta1) {
    if ($FileTrial -or $CastTrial -or $SourceTrial) { throw 'Beta1 excludes isolated experiments.' }
    $OarTrial = $true
}
if ($OarTrial -and (!$ActiveStartupSuite -or !$BuildRoot)) { throw 'Use OarTrial with ActiveStartupSuite and a separate build root.' }
if ($SourceTrial -and (!$OarTrial -or $CastTrial -or $FileTrial)) { throw 'SourceTrial requires OarTrial without CastTrial or FileTrial.' }
if ($FileTrial -and (!$OarTrial -or $CastTrial)) { throw 'FileTrial requires OarTrial without CastTrial.' }
if ($CastTrial -and !$OarTrial) { throw 'Use CastTrial with OarTrial and a separate build root.' }
if ($TestStartupSuite -and !$ActiveStartupSuite) { throw 'Use TestStartupSuite with ActiveStartupSuite.' }
if ($ActiveStartupSuite) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'ActiveStartupSuite','TestStartupSuite','LocalBuild','OarTrial','CastTrial','FileTrial','SourceTrial','Beta1','Beta2','NexusTrial','Universal','RaceProbeTrial','ArchiveTrial','OarLengthTrial','OarNameTrial','ModexCellTrial','PgRuleTrial','LiveWalkTrial','MissingFileTrial','SteamInputTrial','AddressListTrial','PluginMemoryTrial','Runtime170104','MenuFaceTrial','ImageTrial','SceneRegistryTrial','PipelineTrial','Phase3','QueryTrial','LoaderStudy','OverlapStudy','RootTrial','AttrTrial','KidTrial','OarFclTrial','ComboTrial','EngineTrial') {
            throw 'Select the integrated startup suite only.'
        }
    }
}
if ($TestD3DCache -and !$StartupD3DCache) { throw 'Use TestD3DCache with StartupD3DCache.' }
if ($TestFontCache -and !$StartupFontCache) { throw 'Use TestFontCache with StartupFontCache.' }
if ($TestVMSync -and !$StartupVMSync) { throw 'Use TestVMSync with StartupVMSync.' }
if ($TestToolhelpFast -and !$ActiveToolhelpFast) { throw 'Use TestToolhelpFast with ActiveToolhelpFast.' }
if ($ActiveToolhelpFast) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'ActiveToolhelpFast','TestToolhelpFast','LocalBuild') {
            throw 'Select the standalone Toolhelp cache only.'
        }
    }
}
if ($StartupD3DCache) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'StartupD3DCache','TestD3DCache','LocalBuild') {
            throw 'Select the standalone D3D cache only.'
        }
    }
}
if ($StartupFontCache) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'StartupFontCache','TestFontCache','LocalBuild') {
            throw 'Select the standalone font cache only.'
        }
    }
}
if ($StartupVMSync) {
    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        if ($entry.Value -is [switch] -and $entry.Value -and $entry.Key -notin 'StartupVMSync','TestVMSync','LocalBuild') {
            throw 'Select the standalone VM sync plugin only.'
        }
    }
}
if ($EarlyCore -and (!$EarlyPlacement -or $TrainingDirectory)) {
    throw 'EarlyCore requires its own EarlyPlacement build without training.'
}
if ($TestOptionalStorage -and !($StartupForms -or $StartupPixels -or $StartupPacing)) {
    throw 'Select an optional integration to test.'
}
if ($PrebuiltLibDir) {
    $PrebuiltLibDir = (Resolve-Path -LiteralPath $PrebuiltLibDir).ProviderPath
}
. "$PSScriptRoot\..\BuildRoot.ps1"
$buildDir = Get-SkyrimStartupBuildDirectory -BuildRoot $BuildRoot -Component native -LocalBuild:$LocalBuild
$project = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").ProviderPath
$roots = @($buildDir)
if ($PrebuiltLibDir) {
    for ($dir = Get-Item -LiteralPath $PrebuiltLibDir; $dir; $dir = $dir.Parent) {
        $roots += $dir.FullName
    }
}
$roots = @($roots + 'G:\skyrim-build\SkyrimStartup\native' + "$project\build" | Select-Object -Unique)
function Find-StartupHeader([string]$Name) {
    foreach ($root in $roots) {
        $gens = Join-Path $root '.gens\commonlibsse-ng\windows\x64\releasedbg'
        if (!(Test-Path -LiteralPath $gens -PathType Container)) { continue }
        $found = @(Get-ChildItem -LiteralPath $gens -Recurse -Filter $Name -File)
        if ($found.Count -gt 1) { throw "Ambiguous $Name in $gens" }
        if ($found.Count) { return $found[0] }
    }
    throw "Missing CommonLib dependency $Name"
}

# Allow the short developer-shell commands to reuse the native build's exact
# xmake package variants. Read paths as data, never execute the Lua cache.
foreach ($root in $roots) {
    if ($CommonLibRoot -and $DirectXMathInclude -and $DirectXTKRoot -and $SpdlogRoot) { break }
    if ($root -eq "$project\build") { $root = $project }
    $cache = Join-Path $root '.xmake\windows\x64\cache'
    if (!$CommonLibRoot -and (Test-Path -LiteralPath "$cache\option" -PathType Leaf)) {
        $options = Get-Content -LiteralPath "$cache\option" -Raw
        if ($options -match '(?im)^\s*__scriptdir\s*=\s*\[\[([^\]\r\n]+\\commonlibsse-ng)\]\]') {
            $CommonLibRoot = $Matches[1]
        }
    }
    if (!(Test-Path -LiteralPath "$cache\package" -PathType Leaf)) { continue }
    $packages = Get-Content -LiteralPath "$cache\package" -Raw
    foreach ($pkg in 'directxmath','directxtk','spdlog') {
        if ($packages -match "(?ms)^    $pkg = \{(.*?)^    \}" -and
            $Matches[1] -match '(?m)^\s*installdir\s*=\s*\[\[([^\]\r\n]+)\]\]') {
            $install = $Matches[1]
            if ($pkg -eq 'directxmath' -and !$DirectXMathInclude) { $DirectXMathInclude = "$install\include\directxmath" }
            if ($pkg -eq 'directxtk' -and !$DirectXTKRoot) { $DirectXTKRoot = $install }
            if ($pkg -eq 'spdlog' -and !$SpdlogRoot) { $SpdlogRoot = $install }
        }
    }
}
foreach ($key in 'CommonLibRoot','DirectXMathInclude','DirectXTKRoot','SpdlogRoot') {
    $value = Get-Variable -Name $key -ValueOnly
    if (!$value) { throw "Supply -$key or configure the native xmake build." }
    Set-Variable -Name $key -Value (Resolve-Path -LiteralPath $value).ProviderPath
}
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..\..')
try {
    $out = Join-Path $buildDir 'windows\x64\releasedbg'
    $commonLibDir = if ($PrebuiltLibDir) { $PrebuiltLibDir } else { $out }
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
    if ($StartupFontCache) {
        $stem='StartupFontCache'
        $source='.\startup\fonts\StartupFontCache.cpp'
    }
    if ($StartupVMSync) {
        $stem='StartupVMSync'
        $source='.\startup\vmsync\StartupVMSync.cpp'
    }
    if ($ActiveToolhelpFast) {
        $stem='ActiveToolhelpFast'
        $source='.\startup\toolhelp\ActiveToolhelpFast.cpp'
    }
    if ($ActiveStartupSuite) {
        $stem='ActiveStartupSuite'
        $source='.\startup\suite\ActiveStartupSuite.cpp'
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
    foreach ($file in @("$commonLibDir\commonlibsse-ng.lib","$CommonLibRoot\include\RE\Skyrim.h",
            "$DirectXMathInclude\DirectXMath.h","$DirectXTKRoot\lib\DirectXTK.lib","$SpdlogRoot\lib\spdlog.lib")) {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing build dependency $file" }
    }
    $sdkFlags = Get-SkyrimStartupSdkFlags -BuildDirectory $buildDir
    if ($PrebuiltLibDir) { [void][IO.Directory]::CreateDirectory($out) }
    $compile = @('/nologo','/MD','/Zi','/FS',"/Fd$out\compile.$stem.pdb",'/O2','/std:c++23preview',
        "/external:I$CommonLibRoot\include",'/DNOMINMAX','/DWIN32_LEAN_AND_MEAN','/DHAS_SKYRIM_MULTI_TARGETING=1',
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
    if ($StartupBlocks -or $ModexCellTrial) { $compile += "/I$CompressionRoot\zlib" }
    $compile += $sdkFlags.Include
    if ($Beta1) {
        # Keep source locations useful without embedding checkout or user paths.
        $compile += @('/DSTARTUP_BETA1=1','/experimental:deterministic',
            "/pathmap:$CommonLibRoot=commonlibsse-ng", "/pathmap:$out=generated",
            "/pathmap:$((Get-Location).Path)=.")
    }
    if ($LoaderStudy) { $compile += '/DSTARTUP_LOADER_STUDY=1' }
    if ($AttrTrial) { $compile += '/DSTARTUP_ATTR_TRIAL=1' }
    if ($RootTrial) { $compile += '/DSTARTUP_ROOT_TRIAL=1' }
    if ($OverlapStudy) { $compile += '/DSTARTUP_OVERLAP_STUDY=1' }
    if ($EngineTrial) { $compile += '/DSTARTUP_ENGINE_TRIAL=1' }
    if ($Beta2) {
        $compile += '/DSTARTUP_BETA2=1'
        $ComboTrial = $true
    }
    if ($ComboTrial) {
        $compile += '/DSTARTUP_COMBO_TRIAL=1'
        $OarFclTrial = $KidTrial = $true
    }
    if ($OarFclTrial) { $compile += '/DSTARTUP_OAR_FCL_TRIAL=1' }
    if ($KidTrial) { $compile += '/DSTARTUP_KID_TRIAL=1','/DSTARTUP_QUERY_TRIAL=1' }
    if ($QueryTrial) { $compile += '/DSTARTUP_QUERY_TRIAL=1' }
    if ($NexusTrial) {
        $Phase3 = $true
        $compile += '/DSTARTUP_NEXUS_TRIAL=1'
        if ($Universal) { $compile += '/DSTARTUP_UNIVERSAL=1' }
        if ($RaceProbeTrial) { $compile += '/DSTARTUP_RACE_PROBE=1' }
        if ($ArchiveTrial) { $compile += '/DSTARTUP_ARCHIVE_TRIAL=1' }
        if ($Runtime170104) { $compile += '/DSTARTUP_RUNTIME_170104=1' }
        if ($LiveWalkTrial) { $compile += '/DSTARTUP_LIVE_WALK=1' }
        if ($MissingFileTrial) { $compile += '/DSTARTUP_MISSING_FILES=1' }
        if ($SteamInputTrial) { $compile += '/DSTARTUP_STEAM_INPUT=1' }
        if ($AddressListTrial) { $compile += '/DSTARTUP_ADDRESS_LISTS=1' }
        if ($PluginMemoryTrial) { $compile += '/DSTARTUP_PLUGIN_MEMORY=1' }
        if ($MenuFaceTrial) { $compile += '/DSTARTUP_MENU_FACES=1' }
        if ($ImageTrial) { $compile += '/DSTARTUP_IMAGE_TRIAL=1' }
        if ($PgRuleTrial) { $compile += '/DSTARTUP_PG_RULES=1' }
        if ($ModexCellTrial) { $compile += '/DSTARTUP_MODEX_CELLS=1' }
        if ($OarNameTrial) { $compile += '/DSTARTUP_OAR_NAME_SCAN=1' }
        if ($OarLengthTrial) { $compile += '/DSTARTUP_OAR_LENGTH=1' }
        if ($SceneRegistryTrial) { $compile += '/DSTARTUP_SCENE_REGISTRY=1' }
        if ($PipelineTrial) { $compile += '/DSTARTUP_PIPELINE_TRIAL=1' }
    }
    if ($Phase3) { $compile += '/DSTARTUP_PHASE3=1' }
    if ($OarTrial) { $compile += '/DSTARTUP_OAR_TRIAL=1' }
    if ($CastTrial) { $compile += '/DSTARTUP_CAST_TRIAL=1' }
    if ($SourceTrial) { $compile += '/DSTARTUP_SOURCE_TRIAL=1' }
    if ($FileTrial) { $compile += '/DSTARTUP_FILE_TRIAL=1' }
    if ($StartupD3DCache -or $ActiveToolhelpFast -or $ActiveStartupSuite) {
        $mh=Find-StartupHeader 'MinHook.h'
        $mhSrc=Join-Path $mh.Directory.Parent.FullName 'src'
        $compile+="/I$($mh.DirectoryName)"
        if ($RaceProbeTrial -or $ModexCellTrial -or $ImageTrial) { $compile += "/I$mhSrc\hde" }
        $mhObj=@()
        foreach ($unit in 'buffer','hook','trampoline') {
            $o="$base.$unit.obj"
            $flags=@('/nologo','/MD','/external:W0','/O2','/DNDEBUG','/c',"/Fo$o","$mhSrc\$unit.c") + $sdkFlags.Include
            if ($unit -eq 'hook') { $flags += "/FI$project\startup\suite\OwnThreads.h" }
            cl.exe @flags
            if ($LASTEXITCODE) { throw "MinHook $unit compile failed" }
            $mhObj+=$o
        }
        if ($OarNameTrial) {
            ml64.exe /nologo /c "/Fo$base.NameScan.obj" .\startup\oar\NameScan.asm
            if ($LASTEXITCODE) { throw 'OAR name assembly failed' }
        }
        if ($KidTrial) {
            ml64.exe /nologo /c "/Fo$base.KidLoops.obj" .\startup\kid\KidLoops.asm
            if ($LASTEXITCODE) { throw 'Kid loop assembly failed' }
            if ($TestStartupSuite) {
                $unwind = dumpbin.exe /unwindinfo "$base.KidLoops.obj"
                if ($LASTEXITCODE -or !($unwind -match 'Function Table #\d+ \(38\)')) { throw 'Missing KID unwind entries' }
                Write-Output 'PASS dumpbin /unwindinfo 38 KID stubs'
            }
        }
        if ($TestToolhelpFast -or $TestStartupSuite) {
            $test="$base.Tests"
            $hde="$test.hde64.obj"
            $flags=@('/nologo','/MD','/external:W0','/O2','/DNDEBUG','/c',"/Fo$hde","$mhSrc\hde\hde64.c") + $sdkFlags.Include
            cl.exe @flags
            if ($LASTEXITCODE) { throw 'MinHook hde64 compile failed' }
            $testFlags=@($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
            if ($ModexCellTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$test.CellInstall.obj" "tests\CellInstall.cpp"
                if ($LASTEXITCODE) { throw 'Cell installation test compile failed' }
                link.exe /nologo /machine:x64 "/out:$test.CellInstall.exe" "$test.CellInstall.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Cell installation test link failed' }
                & "$test.CellInstall.exe"
                if ($LASTEXITCODE) { throw 'Cell installation test failed' }
                cl.exe @testFlags /W4 /WX "/Fo$test.CellInput.obj" "tests\CellInput.cpp"
                if ($LASTEXITCODE) { throw 'Cell input test compile failed' }
                link.exe /nologo /machine:x64 "/out:$test.CellInput.exe" "$test.CellInput.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Cell input test link failed' }
                & "$test.CellInput.exe"
                if ($LASTEXITCODE) { throw 'Cell input test failed' }
            }
            if ($OarNameTrial) {
                if ($ImageTrial) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Icons.obj" "tests\PreparedIcons.cpp"
                    if ($LASTEXITCODE) { throw 'Icon test compilation failed' }
                    cl.exe @testFlags "/external:I$ImageRoot" /D_CRT_SECURE_NO_WARNINGS "/Fo$test.Render.obj" "startup\pixels\RenderIcon.cpp"
                    if ($LASTEXITCODE) { throw 'Icon renderer compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Icons.exe" "$test.Icons.obj" "$test.Render.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Icon test link failed' }
                    & "$test.Icons.exe"
                    if ($LASTEXITCODE) { throw 'Icon test failed' }
                    if ($ImageTestFiles) {
                        cl.exe @testFlags /W4 /WX "/Fo$test.ImageSite.obj" "tests\ImageSite.cpp"
                        if ($LASTEXITCODE) { throw 'Image site test compilation failed' }
                        link.exe /nologo /machine:x64 "/out:$test.ImageSite.exe" "$test.ImageSite.obj" $hde @($sdkFlags.Library)
                        if ($LASTEXITCODE) { throw 'Image site test link failed' }
                        & "$test.ImageSite.exe" @ImageTestFiles
                        if ($LASTEXITCODE) { throw 'Image site test failed' }
                    }
                }
                if ($LiveWalkTrial -and $WalkTestImage) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Walk.obj" "tests\LiveWalk.cpp"
                    if ($LASTEXITCODE) { throw 'Live walk test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Walk.exe" "$test.Walk.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Live walk test link failed' }
                    & "$test.Walk.exe" $WalkTestImage @GameTestImages
                    if ($LASTEXITCODE) { throw 'Live walk test failed' }
                }
                foreach ($plain in 'OwnThreads','ChildWalk') {
                    cl.exe @testFlags /W4 /WX "/Fo$test.$plain.obj" "tests\$plain.cpp"
                    if ($LASTEXITCODE) { throw "$plain test compilation failed" }
                    link.exe /nologo /machine:x64 "/out:$test.$plain.exe" "$test.$plain.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw "$plain test link failed" }
                    & "$test.$plain.exe"
                    if ($LASTEXITCODE) { throw "$plain test failed: $LASTEXITCODE" }
                }
                if ($MissingFileTrial) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Missing.obj" "tests\MissingFiles.cpp"
                    if ($LASTEXITCODE) { throw 'Missing file test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Missing.exe" "$test.Missing.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Missing file test link failed' }
                    & "$test.Missing.exe"
                    if ($LASTEXITCODE) { throw "Missing file test failed: $LASTEXITCODE" }
                    cl.exe @testFlags /W4 /WX /DPLUGIN "/Fo$test.ListPlugin.obj" "tests\DataList.cpp"
                    if ($LASTEXITCODE) { throw 'Data list plugin compilation failed' }
                    link.exe /nologo /machine:x64 /DLL "/out:$test.ListPlugin.dll" "$test.ListPlugin.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Data list plugin link failed' }
                    cl.exe @testFlags /W4 /WX "/Fo$test.DataList.obj" "tests\DataList.cpp"
                    if ($LASTEXITCODE) { throw 'Data list test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.DataList.exe" "$test.DataList.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Data list test link failed' }
                    & "$test.DataList.exe" "$test.ListPlugin.dll"
                    if ($LASTEXITCODE) { throw "Data list test failed: $LASTEXITCODE" }
                }
                if ($SteamInputTrial) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Steam.obj" "tests\SteamInput.cpp"
                    if ($LASTEXITCODE) { throw 'Steam Input test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Steam.exe" "$test.Steam.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Steam Input test link failed' }
                    & "$test.Steam.exe"
                    if ($LASTEXITCODE) { throw "Steam Input test failed: $LASTEXITCODE" }
                }
                if ($AddressListTrial) {
                    # The plugin in this test has its own C runtime, like the plugins that it stands for.
                    $ownRuntime=@($testFlags | Where-Object {$_ -ne '/MD'}) + '/MT'
                    cl.exe @ownRuntime /W4 /WX /DOLD_PLUGIN "/Fo$test.OldPlugin.obj" "tests\AddressLists.cpp"
                    if ($LASTEXITCODE) { throw 'Address list plugin compilation failed' }
                    link.exe /nologo /machine:x64 /DLL "/out:$test.OldPlugin.dll" "$test.OldPlugin.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Address list plugin link failed' }
                    cl.exe @testFlags /W4 /WX "/Fo$test.Lists.obj" "tests\AddressLists.cpp"
                    if ($LASTEXITCODE) { throw 'Address list test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Lists.exe" "$test.Lists.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Address list test link failed' }
                    & "$test.Lists.exe" "$test.OldPlugin.dll"
                    if ($LASTEXITCODE) { throw "Address list test failed: $LASTEXITCODE" }
                }
                if ($PluginMemoryTrial) {
                    cl.exe @ownRuntime /W4 /WX /DPLUGIN "/Fo$test.MemoryPlugin.obj" "tests\PluginMemory.cpp"
                    if ($LASTEXITCODE) { throw 'Plugin memory library compilation failed' }
                    link.exe /nologo /machine:x64 /DLL "/out:$test.MemoryPlugin.dll" "$test.MemoryPlugin.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Plugin memory library link failed' }
                    cl.exe @testFlags /W4 /WX "/Fo$test.Memory.obj" "tests\PluginMemory.cpp"
                    if ($LASTEXITCODE) { throw 'Plugin memory test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Memory.exe" "$test.Memory.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Plugin memory test link failed' }
                    & "$test.Memory.exe" "$test.MemoryPlugin.dll"
                    if ($LASTEXITCODE) { throw "Plugin memory test failed: $LASTEXITCODE" }
                }
                if ($MenuFaceTrial -and $MenuTestImage) {
                    cl.exe @testFlags /W4 /WX "/I$CompressionRoot\zlib" "/Fo$test.Menu.obj" "tests\MenuSite.cpp"
                    if ($LASTEXITCODE) { throw 'Menu face test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Menu.exe" "$test.Menu.obj" "$CompressionRoot\cmake-out\cellz.lib" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Menu face test link failed' }
                    & "$test.Menu.exe" @MenuTestImage
                    if ($LASTEXITCODE) { throw 'Menu face test failed' }
                }
                if ($PgRuleTrial -and $PgTestImage) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Pg.obj" "tests\PgRules.cpp"
                    if ($LASTEXITCODE) { throw 'PGLite rules compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Pg.exe" "$test.Pg.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'PGLite rules link failed' }
                    & "$test.Pg.exe" $PgTestImage
                    if ($LASTEXITCODE) { throw "PGLite rule test failed: $LASTEXITCODE" }
                }
                if ($ModexCellTrial -and $ModexTestImage) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.Modex.obj" "tests\ModexSite.cpp"
                    if ($LASTEXITCODE) { throw 'Modex site compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Modex.exe" "$test.Modex.obj" $hde @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Modex site link failed' }
                    & "$test.Modex.exe" @ModexTestImage
                    if ($LASTEXITCODE) { throw "Modex site test failed: $LASTEXITCODE" }
                }
                cl.exe @testFlags /W4 /WX "/Fo$test.Refresh.obj" "tests\OarRefresh.cpp"
                if ($LASTEXITCODE) { throw 'OAR refresh test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$test.Refresh.exe" "$test.Refresh.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'OAR refresh test link failed' }
                if ($OarTestImages) { & "$test.Refresh.exe" $OarTestImages[1] }
                else { & "$test.Refresh.exe" }
                if ($LASTEXITCODE) { throw 'OAR refresh test failed' }
                if ($OarTestImages) {
                    cl.exe @testFlags /W4 /WX "/Fo$test.NameSite.obj" "tests\OarNameSite.cpp"
                    if ($LASTEXITCODE) { throw 'OAR name site test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.NameSite.exe" "$test.NameSite.obj" $hde @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'OAR name site test link failed' }
                    & "$test.NameSite.exe" @OarTestImages
                    if ($LASTEXITCODE) { throw 'OAR name recognition test failed' }
                }
                ml64.exe /nologo /c "/Fo$base.NameCaller.obj" .\tests\OarNameCaller.asm
                if ($LASTEXITCODE) { throw 'OAR name test assembly failed' }
                cl.exe @testFlags /W4 /WX "/Fo$test.NameFrame.obj" "tests\OarNameFrame.cpp"
                if ($LASTEXITCODE) { throw 'OAR name frame test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$test.NameFrame.exe" "$test.NameFrame.obj" "$base.NameScan.obj" "$base.NameCaller.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'OAR name frame test link failed' }
                & "$test.NameFrame.exe"
                if ($LASTEXITCODE) { throw 'OAR name frame test failed' }
                cl.exe @testFlags /W4 /WX "/Fo$test.ExitGuard.obj" "tests\OarExitGuard.cpp"
                if ($LASTEXITCODE) { throw 'OAR exit test compilation failed' }
                $exitLink = @('/nologo','/machine:x64',"/out:$test.ExitGuard.exe","$test.ExitGuard.obj",$hde) + $mhObj + $sdkFlags.Library
                link.exe @exitLink
                if ($LASTEXITCODE) { throw 'OAR exit test link failed' }
                & "$test.ExitGuard.exe"
                if ($LASTEXITCODE) { throw 'OAR exit test failed' }
                cl.exe @testFlags /W4 /WX "/Fo$test.NameAttach.obj" "tests\OarNameAttach.cpp"
                if ($LASTEXITCODE) { throw 'OAR name session test compilation failed' }
                $attachLink = @('/nologo','/machine:x64',"/out:$test.NameAttach.exe","$test.NameAttach.obj",
                    "$base.NameScan.obj","$base.NameCaller.obj",$hde) + $mhObj + $sdkFlags.Library
                link.exe @attachLink
                if ($LASTEXITCODE) { throw 'OAR name session test link failed' }
                & "$test.NameAttach.exe"
                if ($LASTEXITCODE) { throw 'OAR name session test failed' }
            }
            if ($NexusTrial) {
                # The program, the DLL with PluginFileMap and a stand-in for StreamCeilingFix.dll.
                $streams="$test.Streams"
                python -B -m startup.suite.nexus_sources "$streams.sources"
                if ($LASTEXITCODE) { throw 'Nexus dependency verification failed' }
                $loader="$streams.sources\loader"
                [void][IO.Directory]::CreateDirectory("$streams.below")
                $streamFlags=$testFlags + '/W4','/WX','/wd4005','/D_CRT_SECURE_NO_WARNINGS',"/I$loader"  # These sources define NOMINMAX themselves.
                cl.exe @streamFlags /DLOADER "/Fo$streams.Loader.obj" "tests\PluginStreams.cpp"
                if ($LASTEXITCODE) { throw 'Plugin stream loader compilation failed' }
                cl.exe @streamFlags "/Fo$streams.Map.obj" "$loader\plugin_file_map\plugin_file_map.cpp"
                if ($LASTEXITCODE) { throw 'Plugin stream map compilation failed' }
                cl.exe @streamFlags "/Fo$streams.Table.obj" "$loader\plugin_file_map\mapped_stream_table.cpp"
                if ($LASTEXITCODE) { throw 'Plugin stream table compilation failed' }
                link.exe /nologo /machine:x64 /DLL "/out:$streams.Loader.dll" "$streams.Loader.obj" "$streams.Map.obj" "$streams.Table.obj" shell32.lib ole32.lib @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Plugin stream loader link failed' }
                cl.exe @streamFlags /DCEILING "/Fo$streams.Ceiling.obj" "tests\PluginStreams.cpp"
                if ($LASTEXITCODE) { throw 'Plugin stream stand-in compilation failed' }
                link.exe /nologo /machine:x64 /DLL "/out:$streams.below\StreamCeilingFix.dll" "$streams.Ceiling.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Plugin stream stand-in link failed' }
                cl.exe @streamFlags "/Fo$streams.obj" "tests\PluginStreams.cpp"
                if ($LASTEXITCODE) { throw 'Plugin stream test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$streams.exe" "$streams.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Plugin stream test link failed' }
                foreach ($case in @('-','on'),@("$streams.below\StreamCeilingFix.dll",'on'),@("$streams.below\StreamCeilingFix.dll",'aside')) {
                    & "$streams.exe" "$streams.Loader.dll" @case
                    if ($LASTEXITCODE) { throw "Plugin stream test failed: $LASTEXITCODE" }
                }
                cl.exe @streamFlags "/Fo$streams.Order.obj" "tests\FormOrder.cpp"
                if ($LASTEXITCODE) { throw 'Form order test compilation failed' }
                cl.exe @streamFlags "/Fo$streams.Forms.obj" "$loader\form_array_batch\form_array_batch.cpp"
                if ($LASTEXITCODE) { throw 'Form array compilation failed' }
                link.exe /nologo /machine:x64 "/out:$streams.Order.exe" "$streams.Order.obj" "$streams.Forms.obj" shell32.lib ole32.lib @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Form order test link failed' }
                & "$streams.Order.exe"
                if ($LASTEXITCODE) { throw 'Form order test failed' }
            }
            if ($Universal) {
                cl.exe @testFlags "/Fo$test.Universal.obj" "tests\Universal.cpp"
                if ($LASTEXITCODE) { throw 'Universal policy test compilation failed' }
                $policyLink = @('/nologo','/machine:x64',"/out:$test.Universal.exe","$test.Universal.obj") + $sdkFlags.Library
                link.exe @policyLink
                if ($LASTEXITCODE) { throw 'Universal policy test link failed' }
                & "$test.Universal.exe"
                if ($LASTEXITCODE) { throw 'Universal policy test failed' }
                if ($Runtime170104) {
                    cl.exe @testFlags "/Fo$test.Text.obj" "tests\UpdateText.cpp"
                    if ($LASTEXITCODE) { throw 'Mod text test compilation failed' }
                    link.exe /nologo /machine:x64 "/out:$test.Text.exe" "$test.Text.obj" @($sdkFlags.Library)
                    if ($LASTEXITCODE) { throw 'Mod text test link failed' }
                    & "$test.Text.exe"
                    if ($LASTEXITCODE) { throw 'Mod text test failed' }
                }
            }
            cl.exe @testFlags "/Fo$test.obj" "tests\$stem.cpp"
            if ($LASTEXITCODE) { throw "$stem test compilation failed" }
            $testLink=@('/nologo','/machine:x64',"/out:$test.exe","$test.obj",$hde) + $mhObj + $sdkFlags.Library
            link.exe @testLink
            if ($LASTEXITCODE) { throw "$stem test link failed" }
            if ($ComboTrial) { Add-Type -AssemblyName Microsoft.VisualBasic }
            $fixtures = @()
            try {
                & "$test.exe" | ForEach-Object {
                    if ($ComboTrial -and $_ -cmatch '^RECYCLE (SuiteTest-\d+-\d+)$') {
                        $fixtures += Join-Path $out $Matches[1]
                    } else { Write-Output $_ }
                }
                if ($LASTEXITCODE) { throw "$stem test failed" }
            } finally {
                $cleanupFailures = Restore-SuiteFixtures $fixtures
            }
            if ($cleanupFailures) { throw "$cleanupFailures suite fixture(s) not recycled" }
            if ($ComboTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\ComboTrialTest.obj" tests\ComboTrial.cpp
                if ($LASTEXITCODE) { throw 'Combo trial test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\ComboTrialTest.exe" "$out\ComboTrialTest.obj" "$base.KidLoops.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Combo trial test link failed' }
                & "$out\ComboTrialTest.exe"
                if ($LASTEXITCODE) { throw 'Combo trial tests failed' }
            }
            if ($OarFclTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\OarFclTrialTest.obj" tests\OarFclTrial.cpp
                if ($LASTEXITCODE) { throw 'OAR/FCL trial test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\OarFclTrialTest.exe" "$out\OarFclTrialTest.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'OAR/FCL trial test link failed' }
                & "$out\OarFclTrialTest.exe"
                if ($LASTEXITCODE) { throw 'OAR/FCL trial tests failed' }
            }
            if ($KidTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\KidTrialTest.obj" tests\KidTrial.cpp
                if ($LASTEXITCODE) { throw 'Kid trial test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\KidTrialTest.exe" "$out\KidTrialTest.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Kid trial test link failed' }
                & "$out\KidTrialTest.exe"
                if ($LASTEXITCODE) { throw 'Kid trial tests failed' }
            }
            if ($AttrTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\AttrTrialTest.obj" tests\AttrTrial.cpp
                if ($LASTEXITCODE) { throw 'Attr trial test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\AttrTrialTest.exe" "$out\AttrTrialTest.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Attr trial test link failed' }
                $fixture = Join-Path $out ("AttrTrial-" + [guid]::NewGuid())
                [void](New-Item -ItemType Directory -Path $fixture)
                Add-Type -AssemblyName Microsoft.VisualBasic
                try {
                    & "$out\AttrTrialTest.exe" $fixture
                    if ($LASTEXITCODE) { throw 'Attr trial tests failed' }
                } finally {
                    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($fixture,'OnlyErrorDialogs','SendToRecycleBin')
                }
            }
            if ($RootTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\RootTrialTest.obj" tests\RootTrial.cpp
                if ($LASTEXITCODE) { throw 'Root trial test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\RootTrialTest.exe" "$out\RootTrialTest.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Root trial test link failed' }
                $fixture = Join-Path $out ("RootTrial-" + [guid]::NewGuid())
                [void](New-Item -ItemType Directory -Path $fixture)
                Add-Type -AssemblyName Microsoft.VisualBasic
                try {
                    & "$out\RootTrialTest.exe" $fixture | ForEach-Object {
                        if ($_ -ceq 'RECYCLE fixture') {
                            [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile(
                                (Join-Path $fixture 'a.esp'),'OnlyErrorDialogs','SendToRecycleBin')
                        } else { Write-Output $_ }
                    }
                    if ($LASTEXITCODE) { throw 'Root trial tests failed' }
                } finally {
                    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($fixture,'OnlyErrorDialogs','SendToRecycleBin')
                }
            }
            if ($OverlapStudy) {
                cl.exe @testFlags /W4 /WX "/Fo$out\OverlapTest.obj" tests\OverlapStudy.cpp
                if ($LASTEXITCODE) { throw 'Overlap test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\OverlapTest.exe" "$out\OverlapTest.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Overlap test link failed' }
                & "$out\OverlapTest.exe" $out
                if ($LASTEXITCODE) { throw 'Overlap tests failed' }
            }
            if ($OarTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\OarProjectIndex.obj" tests\OarProjectIndex.cpp
                if ($LASTEXITCODE) { throw 'OAR index test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\OarProjectIndex.exe" "$out\OarProjectIndex.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'OAR index test link failed' }
                & "$out\OarProjectIndex.exe"
                if ($LASTEXITCODE) { throw 'OAR index tests failed' }
            }
            if ($Beta1) {
                cl.exe @testFlags /W4 /WX "/Fo$out\OarAttributes.obj" tests\OarAttributes.cpp
                if ($LASTEXITCODE) { throw 'OAR attributes test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\OarAttributes.exe" "$out\OarAttributes.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'OAR attributes test link failed' }
                & "$out\OarAttributes.exe"
                if ($LASTEXITCODE) { throw 'OAR attributes test failed' }
            }
            if ($CastTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\CastTable.obj" tests\CastTable.cpp
                if ($LASTEXITCODE) { throw 'Cast table test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\CastTable.exe" "$out\CastTable.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Cast table test link failed' }
                & "$out\CastTable.exe"
                if ($LASTEXITCODE) { throw 'Cast table tests failed' }
            }
            if ($SourceTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\SourceLists.obj" tests\SourceLists.cpp
                if ($LASTEXITCODE) { throw 'Source list test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\SourceLists.exe" "$out\SourceLists.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Source list test link failed' }
                & "$out\SourceLists.exe"
                if ($LASTEXITCODE) { throw 'Source list tests failed' }
            }
            if ($FileTrial) {
                cl.exe @testFlags /W4 /WX "/Fo$out\PluginFiles.obj" tests\PluginFiles.cpp
                if ($LASTEXITCODE) { throw 'Plugin file test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\PluginFiles.exe" "$out\PluginFiles.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Plugin file test link failed' }
                & "$out\PluginFiles.exe"
                if ($LASTEXITCODE) { throw 'Plugin file tests failed' }
                cl.exe @testFlags /W4 /WX /D_CRT_SECURE_NO_WARNINGS "/Fo$out\PluginFileStreams.obj" tests\PluginFileStreams.cpp
                if ($LASTEXITCODE) { throw 'Plugin stream test compilation failed' }
                link.exe /nologo /machine:x64 "/out:$out\PluginFileStreams.exe" "$out\PluginFileStreams.obj" @($sdkFlags.Library)
                if ($LASTEXITCODE) { throw 'Plugin stream test link failed' }
                & "$out\PluginFileStreams.exe"
                if ($LASTEXITCODE) { throw 'Plugin stream tests failed' }
            }
        }
        if ($TestD3DCache) {
            $test="$base.Tests"
            $testFlags=@($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
            cl.exe @testFlags "/Fo$test.obj" tests\StartupD3DCache.cpp
            if ($LASTEXITCODE) { throw 'Compiler cache test compilation failed' }
            $testLink=@('/nologo','/machine:x64',"/out:$test.exe","$test.obj","/libpath:$commonLibDir",'commonlibsse-ng.lib','bcrypt.lib','d3dcompiler.lib') + $mhObj + $sdkFlags.Library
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
    if ($StartupFontCache -and $TestFontCache) {
        $test="$base.Tests"
        $testFlags=@($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
        cl.exe @testFlags "/Fo$test.obj" tests\StartupFontCache.cpp
        if ($LASTEXITCODE) { throw 'Font cache test compilation failed' }
        $testLink=@('/nologo','/machine:x64',"/out:$test.exe","$test.obj",'bcrypt.lib') + $sdkFlags.Library
        link.exe @testLink
        if ($LASTEXITCODE) { throw 'Font cache test link failed' }
        $testDir=Join-Path $out ("FontTest-"+[guid]::NewGuid().ToString('N'))
        [void][IO.Directory]::CreateDirectory($testDir)
        & "$test.exe" $testDir
        if ($LASTEXITCODE) { throw 'Font cache test failed' }
    }
    if ($StartupVMSync -and $TestVMSync) {
        $test="$base.Tests"
        $testFlags=@($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
        cl.exe @testFlags "/Fo$test.obj" tests\StartupVMSync.cpp
        if ($LASTEXITCODE) { throw 'VM sync test compilation failed' }
        $testLink=@('/nologo','/machine:x64',"/out:$test.exe","$test.obj") + $sdkFlags.Library
        link.exe @testLink
        if ($LASTEXITCODE) { throw 'VM sync test link failed' }
        & "$test.exe"
        if ($LASTEXITCODE) { throw 'VM sync test failed' }
    }
    $objects = @("$base.obj")
    if ($ActiveStartupSuite) {
        $objects = @()
        $moduleFlags = @($compile | Where-Object { $_ -ne $source -and $_ -ne "/Fo$base.obj" })
        $moduleFlags += '/DSTARTUP_SUITE_MODULE=1'
        $suiteSources = @($source,'.\startup\schedule\ActiveStartup.cpp','.\startup\toolhelp\ActiveToolhelpFast.cpp',
                 '.\startup\children\ChildWalk.cpp','.\startup\resolve\StartupForms.cpp',
                 '.\startup\schedule\StartupSchedule.cpp','.\startup\wait\StartupWait.cpp',
                 '.\startup\shaders\StartupD3DCache.cpp','.\startup\fonts\StartupFontCache.cpp',
                 '.\startup\vmsync\StartupVMSync.cpp','.\startup\trace\IniTrial.cpp',
                 '.\startup\kid\SuiteKid.cpp','.\startup\compass\SuiteCompass.cpp')
        if ($OarFclTrial) { $suiteSources += '.\startup\progress\SuiteFcl.cpp' }
        if ($OarTrial) { $suiteSources += '.\startup\oar\SuiteOar.cpp' }
        if ($LoaderStudy) { $suiteSources += '.\startup\vmsync\LoaderStudy.cpp' }
        if ($AttrTrial) { $suiteSources += '.\startup\attributes\AttrTrial.cpp' }
        if ($RootTrial) { $suiteSources += '.\startup\walkcache\RootTrial.cpp' }
        if ($OverlapStudy) { $suiteSources += '.\startup\walkcache\OverlapStudy.cpp' }
        if ($KidTrial) { $objects += "$base.KidLoops.obj" }
        if ($EngineTrial) {
            $suiteSources += '.\startup\engine\EngineTrial.cpp'
            ml64.exe /nologo /c "/Fo$base.LocationNode.obj" .\startup\engine\LocationNode.asm
            if ($LASTEXITCODE) { throw 'Location node assembly failed' }
            if ($TestStartupSuite) { Assert-LocationNodeUnwind "$base.LocationNode.obj" }
            $objects += "$base.LocationNode.obj"
        }
        if ($QueryTrial -or $KidTrial) { $suiteSources += '.\startup\kid\SuiteQueries.cpp' }
        if ($Phase3) { $suiteSources += '.\startup\pixels\StartupPixels.cpp' }
        if ($Beta1) { $suiteSources += '.\startup\oar\SuiteAttributes.cpp' }
        if ($CastTrial) { $suiteSources += '.\startup\cast\SuiteCast.cpp' }
        if ($SourceTrial) { $suiteSources += '.\startup\sources\SuiteSources.cpp' }
        if ($FileTrial) { $suiteSources += '.\startup\pluginfiles\SuiteFiles.cpp' }
        if ($NexusTrial) {
            $vendor = Join-Path $out 'nexus-sources'
            python -B -m startup.suite.nexus_sources $vendor
            if ($LASTEXITCODE) { throw 'Nexus dependency verification failed' }
            $moduleFlags += "/pathmap:$vendor=thirdparty"
            $suiteSources += '.\startup\suite\NexusGraphics.cpp'
            $suiteSources += @(Get-ChildItem -LiteralPath $vendor -Recurse -Filter '*.cpp' -File |
                Sort-Object FullName | Select-Object -ExpandProperty FullName)
        }
        if ($Runtime170104) { $suiteSources += '.\startup\suite\UpdateText.cpp' }
        if ($RaceProbeTrial) { $suiteSources += '.\startup\suite\RaceModelProbe.cpp' }
        if ($OarNameTrial) {
            $suiteSources += '.\startup\oar\OarNameScan.cpp'
            if ($LiveWalkTrial) { $suiteSources += '.\startup\walkcache\LiveWalk.cpp' }
            if ($MissingFileTrial) { $suiteSources += '.\startup\missing\MissingFiles.cpp' }
            if ($SteamInputTrial) { $suiteSources += '.\startup\steam\SteamInput.cpp' }
            if ($AddressListTrial) { $suiteSources += '.\startup\lists\AddressLists.cpp' }
            if ($PluginMemoryTrial) { $suiteSources += '.\startup\memory\PluginMemory.cpp' }
            if ($MenuFaceTrial) { $suiteSources += '.\startup\fonts\MenuFaces.cpp' }
            if ($ImageTrial) { $suiteSources += '.\startup\pixels\Images.cpp','.\startup\pixels\RenderIcon.cpp' }
            if ($PgRuleTrial) { $suiteSources += '.\startup\patterns\PgRules.cpp' }
            if ($ModexCellTrial) { $suiteSources += '.\startup\records\ModexCells.cpp' }
            $objects += "$base.NameScan.obj"
        }
        if ($OarLengthTrial) { $suiteSources += '.\startup\oar\OarStringLength.cpp' }
        if ($ArchiveTrial) { $suiteSources += '.\startup\bsaindex\ArchivePrefetch.cpp' }
        foreach ($file in $suiteSources) {
            $unit = [IO.Path]::GetFileNameWithoutExtension($file)
            $obj = "$base.$unit.obj"
            $flags = $moduleFlags + "/Fo$obj"
            if ($NexusTrial -and ($unit -eq 'NexusGraphics' -or $file.StartsWith("$vendor\"))) {
                # Both upstream projects use common/logger.h and common/detour.h.
                $component = if ($file.StartsWith("$vendor\loader\")) { 'loader' } else { 'graphics' }
                $flags = @($flags | Where-Object { $_ -notin '/DNOMINMAX','/DWIN32_LEAN_AND_MEAN' })
                $flags += "/I$vendor\$component"
            }
            if ($unit -eq 'RenderIcon') { $flags += "/external:I$ImageRoot",'/D_CRT_SECURE_NO_WARNINGS' }
            if ($unit -eq 'StartupSchedule') { $flags += '/DSTARTUP_PLACEMENT=1' }
            if ($unit -eq 'IniTrial') { $flags += '/DINI_FAST=1','/DSTARTUP_TRAIN_INI=1' }
            cl.exe @flags $file
            if ($LASTEXITCODE) { throw "Suite compile failed for $unit" }
            $objects += $obj
        }
    } else {
        cl.exe @compile
        if ($LASTEXITCODE) { throw 'Trace compile failed' }
    }
    $libs = @('/nologo','/machine:x64',"/libpath:$commonLibDir","/libpath:$DirectXTKRoot\lib","/libpath:$SpdlogRoot\lib",
        '/opt:ref','/opt:icf','/debug',"/pdb:$base.pdb",'commonlibsse-ng.lib','DirectXTK.lib','spdlog.lib',
        'advapi32.lib','bcrypt.lib','d3d11.lib','d3dcompiler.lib','dbghelp.lib','dxgi.lib','ole32.lib',
        'shell32.lib','user32.lib','version.lib','/DLL',"/OUT:$base.dll") + $objects
    if ($Beta1) { $libs += '/PDBALTPATH:%_PDB%' }
    $libs += $sdkFlags.Library
    if ($StartupD3DCache -or $ActiveToolhelpFast -or $ActiveStartupSuite) { $libs += $mhObj }
    if ($StartupBlocks -or $ModexCellTrial) { $libs += "$CompressionRoot\cmake-out\cellz.lib" }
    if ($StartupForms -or $StartupPixels -or $StartupPacing -or $ActiveStartupSuite) {
        # Compile a separate, checked library object for the three optional
        # integrations. No dependency checkout or other DLL is modified.
        $generated="$base.Optional.cpp"
        $hde=Find-StartupHeader 'hde64.h'
        $optionFlags=@($compile | Where-Object {$_ -ne $source -and $_ -ne "/Fo$base.obj"})
        $optionFlags+="/I$($hde.DirectoryName)"
        $optionFlags+='/Istartup\combo'
        if ($Beta1) {
            # These objects in the shared library embed the dependency checkout
            # in source_location strings. Recompile the unmodified sources with
            # the same path mapping as the suite, leaving the shared lib intact.
            foreach ($unit in 'REL\IDDB','SKSE\API') {
                $obj = "$base.$([IO.Path]::GetFileName($unit)).obj"
                cl.exe @optionFlags /FISKSE/Impl/PCH.h "/Fo$obj" "$CommonLibRoot\src\$unit.cpp"
                if ($LASTEXITCODE) { throw "CommonLib source mapping failed for $unit" }
                $libs += $obj
            }
        }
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
    if ($EngineTrial -and $TestStartupSuite) { Assert-LocationNodeUnwind "$base.dll" }
    $exports = dumpbin.exe /nologo /exports "$base.dll"
    foreach ($item in 'SKSEPlugin_Load','SKSEPlugin_Query','SKSEPlugin_Version') {
        if (!($exports -match "\b$item\b")) { throw "Missing export $item" }
        if ($ActiveStartupSuite) { Write-Output "PASS export $item" }
    }
    if ($ActiveStartupSuite) {
        $iniSource = if ($PluginMemoryTrial) { '.\startup\suite\RC14.ini' } elseif ($LiveWalkTrial) { '.\startup\suite\Test6.ini' } elseif ($Universal) { '.\startup\suite\Universal.ini' } elseif ($NexusTrial) { '.\startup\suite\NexusTrial.ini' } elseif ($Beta2) { '.\startup\suite\Beta2.ini' } elseif ($Beta1) { '.\startup\suite\Beta1.ini' } else { '.\startup\suite\ActiveStartupSuite.ini' }
        if ($Runtime170104) {
            $ini = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $iniSource).ProviderPath)
            [IO.File]::WriteAllText("$base.ini", $ini.Replace('1.5.97 and 1.6.1170', '1.5.97, 1.6.1170 and 1.7.104'))
        } else {
            Copy-Item -LiteralPath $iniSource -Destination "$base.ini"
        }
        if ($ArchiveTrial -and !$LiveWalkTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[ArchivePrefetch]`r`nEnabled=1" }
        if ($RaceProbeTrial -and !$LiveWalkTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[RaceModelProbe]`r`nEnabled=1`r`nAudit=0" }
        if ($OarTrial -and !$Beta1) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[OarProjects]`r`nEnabled=1`r`nAudit=0" }
        if (!$NexusTrial -and $Phase3) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "DiscoverRoots=1`r`n`r`n[WheelerPixels]`r`nEnabled=1`r`nAudit=0" }
        if ($CastTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[DynamicCastCache]`r`nEnabled=1`r`nAudit=0" }
        if ($SourceTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[SourceLists]`r`nEnabled=1`r`nAudit=0" }
        if ($AttrTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[AttrTrial]`r`nEnabled=0`r`nAudit=0" }
        if ($RootTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[RootTrial]`r`nEnabled=0`r`nAudit=0" }
        if ($OarFclTrial -and !$Beta2) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[FclCompletion]`r`nEnabled=0`r`nAudit=0`r`n`r`n[OarBatch]`r`nEnabled=0`r`nAudit=0" }
        if ($ComboTrial -and !$Beta2) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "VerifyEnd=0" }
        if ($KidTrial -and !$Beta2) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[KidTrial]`r`nEnabled=0`r`nAudit=0" }
        if ($EngineTrial) {
            foreach ($section in 'GlobalLocations','MasterSize') {
                Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[$section]`r`nEnabled=0`r`nAudit=0"
            }
        }
        if ($QueryTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[KidQueries]`r`nEnabled=0`r`nAudit=0" }
        if ($FileTrial) { Add-Content -LiteralPath "$base.ini" -Encoding ascii -Value "`r`n[PluginFiles]`r`nEnabled=1`r`nAudit=0" }
    }
    Get-FileHash -LiteralPath "$base.dll"
} finally {
    Pop-Location
}
