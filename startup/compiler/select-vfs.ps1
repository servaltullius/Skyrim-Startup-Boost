# Called from the startup comparison harness after acquiring the shared session.
# A is always the original, B is the existing test DLL and Whole is a separate candidate.
function Get-AlternateState([string]$item, $expected) {
    if ($item -cne 'usvfs_x64.dll') { throw 'wrong selector member' }
    $folder = Join-Path $t 'comparison'
    $stored = Join-Path $folder 'reference.dll'
    $spare = Join-Path $folder 'whole.dll'
    if (!(Test-Path -LiteralPath $folder)) { return $expected }
    if ((Get-Item -LiteralPath $folder).LinkType) { throw 'invalid trial directory' }
    $plan = Get-Content -LiteralPath (Join-Path $folder 'plan.json') -Raw | ConvertFrom-Json -AsHashtable
    if ($plan.reference.sha -cne $expected.sha -or $plan.whole.sha -cne $alternateDigest -or
        $plan.whole.sha -ceq $plan.reference.sha -or $plan.whole.Keys.Count -ne $expected.Keys.Count) {
        throw 'invalid comparison plan'
    }
    $other = 'whole'
    if (Test-Path -LiteralPath $stored) {
        if (Test-Path -LiteralPath $spare) { throw 'both alternatives parked' }
        $disk = Get-FileState $stored
        foreach ($key in $expected.Keys) {
            if ($disk[$key] -cne $expected[$key] -or !$plan.whole.Contains($key)) { throw 'parked reference changed' }
        }
        return $plan.whole
    }
    $disk = Get-FileState $spare
    foreach ($key in $expected.Keys) {
        if ($disk[$key] -cne $plan[$other][$key]) { throw 'parked alternate changed' }
    }
    return $expected
}

function Set-ComparedFile([string]$tag, [ValidateSet('reference','whole')][string]$name) {
    if ($tag -cnotmatch '^B([1-9]|1[01])$') { throw 'invalid comparison tag' }
    Assert-Idle
    Assert-Control
    Assert-Suite B
    $status = Get-GlobalStatus
    $file = 'usvfs_x64.dll'
    $live = Join-Path $root $file
    $copy = Join-Path $save $file
    $held = Join-Path $hold $file
    $before = Get-Content -LiteralPath "$t\before.json" -Raw | ConvertFrom-Json -AsHashtable
    $selection = Join-Path $t ("selected-" + $tag + ".json")
    if ((Test-Path -LiteralPath $selection) -or (Test-Path -LiteralPath "$t\$tag") -or
        (Get-FileDigest $copy) -cne $before.A[$file].sha -or
        (Get-FileDigest $held) -cne $before.A[$file].sha -or
        !($status.lock.changes | Where-Object { $_.path -eq $live -and $_.backup -eq $copy })) {
        throw 'missing original, occupied tag or unregistered file'
    }
    $dir = Join-Path $t 'comparison'
    if ($tag -ceq 'B1') {
        if ((Test-Path -LiteralPath $dir) -or (Get-FileDigest $alternateFile) -cne $alternateDigest) {
            throw 'alternate preflight'
        }
        $null = New-Item -ItemType Directory -Path $dir
        [IO.File]::Copy($alternateFile, "$dir\whole.dll", $false)
        $plan = [ordered]@{reference=$before.B[$file];whole=Get-FileState "$dir\whole.dll"}
        if ($plan.whole.sha -cne $alternateDigest) { throw 'alternate copy mismatch' }
        $plan | ConvertTo-Json -Depth 4 | Out-File -LiteralPath "$dir\plan.json" -Encoding utf8NoBOM -NoClobber
    }
    Assert-Suite B
    $plan = Get-Content -LiteralPath "$dir\plan.json" -Raw | ConvertFrom-Json -AsHashtable
    $current = if (Test-Path -LiteralPath "$dir\reference.dll") { 'whole' } else { 'reference' }
    if ($current -cne $name) {
        $outgoing = Join-Path $dir "$current.dll"
        $incoming = Join-Path $dir "$name.dll"
        if ((Get-FileDigest $incoming) -cne $plan[$name].sha -or
            (Get-FileDigest $live) -cne $plan[$current].sha -or (Test-Path -LiteralPath $outgoing)) {
            throw 'expected selection not found'
        }
        Assert-Idle
        [IO.File]::Move($live, $outgoing)
        try {
            [IO.File]::Move($incoming, $live)
            Assert-Suite B
        } catch {
            if ((Test-Path -LiteralPath $live) -and !(Test-Path -LiteralPath $incoming) -and
                (Get-FileDigest $live) -ceq $plan[$name].sha) { [IO.File]::Move($live, $incoming) }
            if (!(Test-Path -LiteralPath $live)) { [IO.File]::Move($outgoing, $live) }
            throw
        }
    }
    $seen = Get-FileState $live
    if ($seen.sha -cne $plan[$name].sha) { throw 'wrong live file' }
    [ordered]@{label=$tag;type=$name;current=$seen;utc=[DateTime]::UtcNow.ToString('o')} |
        ConvertTo-Json -Depth 4 | Out-File -LiteralPath $selection -Encoding utf8NoBOM -NoClobber
    "verified $tag $name $($seen.sha)"
}
