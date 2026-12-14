[CmdletBinding()]
param([string]$BuildRoot, [switch]$LocalBuild)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. "$PSScriptRoot\..\BuildRoot.ps1"
$dir=Get-SkyrimStartupBuildDirectory -BuildRoot $BuildRoot -Component recordview144 -LocalBuild:$LocalBuild
$proj=Join-Path $PSScriptRoot 'RecordView.csproj'
$local=Join-Path $dir 'offline'
if(!(Test-Path -LiteralPath $local)){New-Item -ItemType Directory -Path $local|Out-Null}
dotnet restore $proj --artifacts-path $dir --source $local -p:NuGetAudit=false -v:q
if($LASTEXITCODE){throw 'Requires the installed local Mutagen 0.54.4 package and dependencies'}
dotnet build $proj --artifacts-path $dir -c Release --no-restore -v:q
if($LASTEXITCODE){throw 'Build failed'}
$exe=Join-Path $dir 'bin\RecordView\release\RecordView.exe'
& $exe --self-test
if($LASTEXITCODE){throw 'Fixture test failed'}
$exe
