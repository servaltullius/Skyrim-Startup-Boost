param([Parameter(Mandatory)][string]$OutPath,[double]$Seconds=3)
$ErrorActionPreference='Stop'
$skip='SkyrimSE','ModOrganizer','skse64_loader','usvfs_proxy_x64','usvfs_proxy_x86','SSEEdit','SSEEdit64','BodySlide x64','Pandora Behaviour Engine+','Nemesis Unlimited Behavior Engine','Idle','System'
$a=@{}; foreach($p in Get-Process){try{$a[$p.Id]=$p.TotalProcessorTime.TotalSeconds}catch{}}
$t0=Get-Date
Start-Sleep -Milliseconds ([int]($Seconds*1000))
$el=((Get-Date)-$t0).TotalSeconds
$rows=foreach($p in Get-Process){
    if($p.Name -in $skip -or !$a.ContainsKey($p.Id)){continue}
    try{$d=$p.TotalProcessorTime.TotalSeconds-$a[$p.Id]}catch{continue}
    if($d -gt 0){[ordered]@{name=$p.Name;id=$p.Id;cores=[Math]::Round($d/$el,5)}}
}
$rows=@($rows | Sort-Object {$_.cores} -Descending)
$sum=[Math]::Round((($rows | ForEach-Object {$_.cores}) | Measure-Object -Sum).Sum,2)
$busyPy=@($rows | Where-Object {$_.name -eq 'python' -and $_.cores -ge 0.5}).Count
$rec=[ordered]@{time=(Get-Date -Format o);seconds=[Math]::Round($el,2);logical_cores=[Environment]::ProcessorCount;
    background_cores=$sum;busy_python_workers=$busyPy;}
$rec | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $OutPath -Encoding utf8NoBOM
Write-Output "BGLOAD cores=$sum busy_python=$busyPy"
