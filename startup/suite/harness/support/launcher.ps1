param($Name,$Action)
. ".local/opt2p1$Name/common.ps1"
$lease=Update-Lease
Assert-Idle
function Add-TestChange($path,$backup,$note){Add-TrialRecord $path $backup $note}
. "./startup/mo2native/Exchange.ps1"
function Get-FileDigest([string]$file){(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash}
function Get-DataStreams([string]$file) {
 $s=[ordered]@{}
 foreach($st in (Get-Item -LiteralPath $file -Stream *)){
 if($st.Stream -ne ':$DATA'){
  $s[$st.Stream]=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($file+':'+$st.Stream)))
 }}
 return ($s|ConvertTo-Json -Compress)
}
function Get-FileState([string]$file) {
 $f=Get-Item -LiteralPath $file
 if($f.LinkType){throw "unexpected link $file"}
 [ordered]@{sha=Get-FileDigest $file;streams=Get-DataStreams $file;length=$f.Length;write=$f.LastWriteTimeUtc.Ticks;created=$f.CreationTimeUtc.Ticks;attributes=$f.Attributes.ToString()}
}
$hashes=Read-Record "$PSScriptRoot/identity.json"
$native="$t/launcher"
$stockHash=$hashes.stock_sha256.ToUpper()
$candidateHash=$hashes.built_sha256.ToUpper()
if($stockHash -ne '442B354A8F34754DA0048654C44D27F51628FEBA54CE46C3187CF58D6C43E622'){throw 'MO2 stock changed'}
if($Action -eq 'install'){
    Initialize-LaunchComparison $env:SPS_HARNESS_LAUNCHER $native $stockHash $candidateHash
    Set-ComparisonLauncher $native $true B1 $stockHash $candidateHash
}else{
    Set-ComparisonLauncher $native $false restore $stockHash $candidateHash
}
