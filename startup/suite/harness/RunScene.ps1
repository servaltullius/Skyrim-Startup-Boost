# Run from the project root. Only the controlled DevBench profile is supported.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Trial,
    [Parameter(Mandatory)][string]$Suite,
    [Parameter(Mandatory)][string]$DllSha,
    [Parameter(Mandatory)][string]$BuildRoot,
    [switch]$Stability,[string]$PublicMode,[string]$SourceTrial,[switch]$Stock, [switch]$Enabled, [switch]$Resave, [switch]$Personal, [string]$Prior, [string]$Reload
)
$ErrorActionPreference='Stop'
$dev="$HOME/.agents/skills/skyrim-devbench/scripts/session.ps1"
$paths=powershell.exe -NoProfile -File $dev Paths | ConvertFrom-Json
if ($LASTEXITCODE -or !$paths.mo2_root -or !$paths.test_profile) {throw 'Unknown instance'}
$env:SPS_HARNESS_MO2=$paths.mo2_root
$env:SPS_HARNESS_PROFILE=$paths.test_profile
$env:SPS_HARNESS_BACKUP=Join-Path $BuildRoot 'gate2-recovery/saves'
$env:SPS_HARNESS_SUITE=(Resolve-Path -LiteralPath $Suite).Path
$env:SPS_HARNESS_LAUNCHER=(Resolve-Path "$BuildRoot/moAlways/build/modorganizer/ModOrganizer.exe").Path
$env:SPS_HARNESS_USVFS=(Resolve-Path "$BuildRoot/usvfsOptional2p1/candidate").Path
$env:SPS_HARNESS_FCL=(Resolve-Path '.local/suiteBeta2B1').Path
$env:SPS_HARNESS_REFERENCE_WORLD=(Resolve-Path '.local/suiteQueryRef1/B1/world_before_save.json').Path
$env:SPS_HARNESS_AUDIT=(Resolve-Path "$BuildRoot/beta2/audit.json").Path
$env:SPS_HARNESS_SAVE=python -B -c 'from startup.engine.combat import INDOOR;print(INDOOR)'
if ($LASTEXITCODE -or !$env:SPS_HARNESS_SAVE -or $env:PYTHONOPTIMIZE) {throw 'Invalid probe environment'}
if ((Get-FileHash $env:SPS_HARNESS_REFERENCE_WORLD).Hash -ne '930A3B8871ADFB31544428D7BE615A42C4A96C56E067F57A111E8A33AE58EC3B' -or
    (Get-FileHash $env:SPS_HARNESS_AUDIT).Hash -ne 'be77bd5be35930abcf2027df86311e8d9f0ec35ce251b3879fb974a190311060') {throw 'Reference drift'}
$profileDir=Join-Path "$env:SPS_HARNESS_MO2/profiles" $env:SPS_HARNESS_PROFILE
if (!(Select-String -LiteralPath "$env:SPS_HARNESS_MO2/ModOrganizer.ini" -SimpleMatch "selected_profile=@ByteArray($env:SPS_HARNESS_PROFILE)" -Quiet)) {throw 'Selected profile drift'}
foreach ($ext in 'ess','skse') {
    if (!(Test-Path -LiteralPath "$profileDir/saves/$env:SPS_HARNESS_SAVE.$ext") -or
        (Test-Path -LiteralPath "$profileDir/saves/SPS_Settings_$Trial.$ext")) {throw 'Save input or output conflict'}
}
$options=@()
if ($Stability) { $options+='--stability' }
if ($PublicMode) { $options+=@('--public',$PublicMode) }
if ($SourceTrial) { $options+=@('--source',$SourceTrial) }
if ($Stock) { $options+='--stock' }
if ($Personal) { $options+='--personal' }
if ($Prior) { $options+=@('--prior',$Prior) }
if ($Reload) { $options+=@('--reload',$Reload) }
if ($Enabled) { $options+='--enabled' }
if ($Resave) { $options+='--resave' }
python -B -m startup.suite.harness.scene $Trial $env:SPS_HARNESS_SUITE $DllSha @options
if ($LASTEXITCODE) {throw 'Trial preparation failed'}
& ".local/opt2p1$Trial/run.ps1" -Names $Trial
