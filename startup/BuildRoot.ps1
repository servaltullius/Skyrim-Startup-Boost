# Keep unrelated project trees untouched. A root is the parent of SkyrimStartup.
function Get-SkyrimStartupBuildDirectory {
    [CmdletBinding()]
    param(
        [string]$BuildRoot,
        [Parameter(Mandatory)][ValidateSet('native','recordview144')][string]$Component,
        [switch]$LocalBuild
    )
    if ($LocalBuild -and $BuildRoot) { throw 'Select -BuildRoot or -LocalBuild.' }
    $project = Split-Path -Parent $PSScriptRoot
    if (!$LocalBuild) {
        if (!$BuildRoot) { $BuildRoot = $env:SKYRIM_BUILD_ROOT }
        if (!$BuildRoot -and (Test-Path -LiteralPath 'G:\skyrim-build' -PathType Container)) {
            $BuildRoot = 'G:\skyrim-build'
        }
    }
    if ($BuildRoot) {
        $item = Get-Item -LiteralPath $BuildRoot -Force -ErrorAction Stop
        if ($item -isnot [IO.DirectoryInfo]) { throw 'The build root must be an existing directory.' }
        $parts = @('SkyrimStartup', $Component)
    } else {
        $item = Get-Item -LiteralPath $project -Force -ErrorAction Stop
        $parts = if ($Component -eq 'native') { @('build') } else { @('build','SkyrimStartup',$Component) }
    }
    for ($parent=$item; $null -ne $parent; $parent=$parent.Parent) {
        if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked build parent $($parent.FullName)" }
    }
    foreach ($part in $parts) {
        $path = Join-Path $item.FullName $part
        if (!(Test-Path -LiteralPath $path)) { [void][IO.Directory]::CreateDirectory($path) }
        $item = Get-Item -LiteralPath $path -Force -ErrorAction Stop
        if ($item -isnot [IO.DirectoryInfo] -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unexpected build component $path"
        }
    }
    $item.FullName
}

# A direct cl.exe build needs the same headers and import libraries as xmake.
# Use the established developer shell when complete. Otherwise read only the
# two SDK values recorded for this build, without sourcing the Lua cache.
function Get-SkyrimStartupSdkFlags {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$BuildDirectory)
    $flags = @{Include=@(); Library=@()}
    $includes = @($env:INCLUDE -split ';' | Where-Object { $_ })
    $libs = @($env:LIB -split ';' | Where-Object { $_ })
    $missingHeaders = @('crtdbg.h','Windows.h','winapifamily.h' | Where-Object {
        $header = $_
        !($includes | Where-Object { Test-Path -LiteralPath (Join-Path $_ $header) -PathType Leaf })
    })
    $missingLibs = @('ucrt.lib','kernel32.lib' | Where-Object {
        $leaf = $_
        !($libs | Where-Object { Test-Path -LiteralPath (Join-Path $_ $leaf) -PathType Leaf })
    })
    if (!$missingHeaders.Count -and !$missingLibs.Count) { return $flags }
    $project = Split-Path -Parent $PSScriptRoot
    $cfg = if ($BuildDirectory -eq (Join-Path $project 'build')) { $project } else { $BuildDirectory }
    $cache = Join-Path $cfg '.xmake\windows\x64\cache\toolchain'
    $fail = 'Incomplete Windows SDK. Run the native build first or use a configured x64 developer shell.'
    if (!(Test-Path -LiteralPath $cache -PathType Leaf)) { throw $fail }
    $data = Get-Content -LiteralPath $cache -Raw
    $dirs = @([regex]::Matches($data,'(?im)^\s*WindowsSdkDir\s*=\s*\[\[([a-z]:\\[^\]\r\n]+)\]\]') |
        ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
    $versions = @([regex]::Matches($data,'(?im)^\s*WindowsSDKVersion\s*=\s*"([0-9]+(?:\.[0-9]+){3})\\*"') |
        ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
    if ($dirs.Count -ne 1 -or $versions.Count -ne 1) { throw $fail }
    $root = $dirs[0]
    $version = $versions[0]
    foreach ($type in 'ucrt','shared','um','winrt','cppwinrt') {
        $p = Join-Path $root "Include\$version\$type"
        if (Test-Path -LiteralPath $p -PathType Container) { $flags.Include += "/external:I$p" }
    }
    foreach ($type in 'ucrt','um') {
        $p = Join-Path $root "Lib\$version\$type\x64"
        if (!(Test-Path -LiteralPath $p -PathType Container)) { throw $fail }
        $flags.Library += "/libpath:$p"
    }
    if ($flags.Include.Count -lt 3) { throw $fail }
    Write-Verbose "Using xmake Windows SDK $version"
    return $flags
}
