param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$BaselineCache,
    [string]$VisualStudio="C:\Program Files\Microsoft Visual Studio\2022\Community",
    [int]$Jobs=10,
    [switch]$Always,
    [switch]$Lock
)
$ErrorActionPreference='Stop'
if(Test-Path -LiteralPath $Root){throw 'Expected a new private build directory'}
$inputs=@{}
foreach($line in Get-Content -LiteralPath $BaselineCache){
    if($line -match '^(SUPER|DEPS|IMPORTS|USVFS|DDS_ROOT|ZROOT|CMAKE_PREFIX_PATH):PATH=(.*)$'){
        $inputs[$Matches[1]]=$Matches[2]
    }
}
if($inputs.Count -ne 7){throw 'Expected a configured 2.5.2 mo2native build cache'}
$w=(New-Item -ItemType Directory -Path $Root).FullName
$opts=foreach($key in $inputs.Keys){"-D${key}:PATH=$($inputs[$key])"}
if($Lock){
    # The released build: completion refresh in --always mode plus the lock of the settings.
    python -B -m startup.mo2native.settings_lock "$($inputs.SUPER)/modorganizer/src" "$w/src"
}else{
    $mode=if($Always){'--always'}else{"$w/event.flag"}
    python -B -m startup.mo2native.refresh "$($inputs.SUPER)/modorganizer/src" "$w/src" $mode
}
if($LASTEXITCODE){throw 'Source generation failed'}
Import-Module "$VisualStudio\Common7\Tools\Microsoft.VisualStudio.DevShell.dll"
Enter-VsDevShell -VsInstallPath $VisualStudio -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64 -vcvars_ver=14.44' | Out-Null
cmake -S $PSScriptRoot -B "$w/build" -G Ninja @opts "-DORGANIZER_SOURCE:PATH=$w/src" "-DBUILD_LABEL=$(if($Lock){'9c130cb-refresh-lock'}else{'9c130cb-refresh'})" -DCMAKE_BUILD_TYPE=RelWithDebInfo
if($LASTEXITCODE){throw 'Configure failed'}
cmake --build "$w/build" --target organizer -j $Jobs
if($LASTEXITCODE){throw 'Build failed'}
