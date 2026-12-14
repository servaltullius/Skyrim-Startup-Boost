# Short-lived launch comparisons only. All callers require an explicit trial lease.
function Assert-LauncherFile([string]$path,[string]$hash){
    $f=Get-Item -LiteralPath $path
    if($f.LinkType -or $f.PSIsContainer -or $f.Attributes.ToString() -ne 'Archive' -or
        (Get-DataStreams $path) -cne '{}' -or (Get-FileDigest $path) -cne $hash){
        throw 'unrecognized launcher input'
    }
}
function Assert-LauncherState($expected,[string]$file) {
    Assert-LauncherFile $file $expected.sha
    $current=Get-FileState $file
    foreach($field in 'sha','streams','length','write','created','attributes'){
        if($expected[$field] -cne $current[$field]){throw "launcher file state $field"}
    }
}
function Initialize-LaunchComparison([string]$source,[string]$native,[string]$stockDigest,[string]$candidateDigest){
    Assert-Idle
    $installed=Join-Path $root 'ModOrganizer.exe'
    if([IO.Path]::GetPathRoot($native) -ine [IO.Path]::GetPathRoot($installed)){throw 'trial volume'}
    if((Test-Path -LiteralPath $native) -or (Get-Item -LiteralPath $root).LinkType){throw 'trial path'}
    Assert-LauncherFile $installed $stockDigest
    Assert-LauncherFile $source $candidateDigest
    $orig=Get-FileState $installed
    New-Item -ItemType Directory -Path $native -ErrorAction Stop|Out-Null
    $original=Join-Path $native 'original.exe'
    [IO.File]::Copy($installed,$original,$false)
    [IO.File]::Copy($source,"$native\candidate.exe",$false)
    Assert-LauncherFile $original $stockDigest
    Assert-LauncherFile "$native\candidate.exe" $candidateDigest
    [ordered]@{original=$orig;trial=$candidateDigest}|ConvertTo-Json -Depth 5|
        Out-File -LiteralPath "$native\initial.json" -Encoding utf8NoBOM -NoClobber
    Add-TestChange $installed $original 'Temporary MO2 2.5.2 local source build. Preserve original and verify before release.'
    Assert-LauncherState $orig $installed
}
function Set-ComparisonLauncher([string]$native,[bool]$enable,[string]$tag,[string]$stock,[string]$build){
    Assert-Idle
    $folder=Get-Item -LiteralPath $native
    if(!$folder.PSIsContainer -or $folder.LinkType -or $tag -notmatch '^(?:B[1-8]|restore)$'){throw 'transition'}
    $state=Get-Content -LiteralPath "$native\initial.json" -Raw|ConvertFrom-Json -AsHashtable
    if($state.original.sha -cne $stock -or $state.trial -cne $build){throw 'release pins'}
    $installed=Join-Path $root 'ModOrganizer.exe'
    $original=Join-Path $native 'original.exe'
    $copy=Join-Path $native 'candidate.exe'
    Assert-LauncherFile $original $stock
    Assert-LauncherFile $copy $build
    $expected=if($enable){$build}else{$stock}
    $before=Get-FileDigest $installed
    if($before -ceq $stock){Assert-LauncherState $state.original $installed}
    elseif($before -ceq $build){Assert-LauncherFile $installed $build}
    else{throw 'unexpected live file, preserve it'}
    $transition=@{tag=$tag;prior=$before;next=$expected}
    $transition|ConvertTo-Json|Out-File -LiteralPath "$native\$tag-request.json" -NoClobber -Encoding utf8NoBOM
    if($before -cne $expected) {
        $inputFile=if($enable){$copy}else{$original}
        $prepared=Join-Path $native "$tag-ready.exe"
        $retained=Join-Path $native "$tag-prior.exe"
        if(Test-Path -LiteralPath $retained){throw 'previous backup present'}
        [IO.File]::Copy($inputFile,$prepared,$false)
        Assert-LauncherFile $prepared $expected
        Assert-Idle
        Assert-LauncherFile $installed $before
        [IO.File]::Replace($prepared,$installed,$retained)
        Assert-LauncherFile $retained $before
        Assert-LauncherFile $installed $expected
        if(!$enable) {
            [IO.File]::SetCreationTimeUtc($installed,[datetime]::new([long]$state.original.created,[DateTimeKind]::Utc))
            [IO.File]::SetLastWriteTimeUtc($installed,[datetime]::new([long]$state.original.write,[DateTimeKind]::Utc))
        }
    }
    Assert-LauncherFile $installed $expected
    if(!$enable){Assert-LauncherState $state.original $installed}
    $transition.done=Get-FileState $installed
    $transition|ConvertTo-Json -Depth 5|Out-File -LiteralPath "$native\$tag-done.json" -NoClobber -Encoding utf8NoBOM
}
