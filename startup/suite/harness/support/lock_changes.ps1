# Register several changes with the shared MO2 lock from one PowerShell process. Starting one for each change took 0.6 seconds.
# The changes come from the input as a JSON list of {path, backup}. Stops at the first one that the lock refuses.
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet('add-changes')][string]$Action,
    [Parameter(Mandatory)][string]$Lock,
    [Parameter(Mandatory)][string]$Id,
    [Parameter(Mandatory)][string]$Note
)
$ErrorActionPreference = 'Stop'
$changes = [Console]::In.ReadToEnd() | ConvertFrom-Json
$added = 0
foreach ($change in $changes) {
    $result = & $Lock add-change -Id $Id -Path $change.path -Backup $change.backup -Note $Note | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or -not $result.added) { exit 1 }
    $added++
}
@{ added = $added } | ConvertTo-Json -Compress
exit 0
