# Read-only check for native crash events, including faults after Root Builder cleanup.
param([Parameter(Mandatory)][string]$Trial, [string]$Tag)
$ErrorActionPreference='Stop'
$dir=Get-Item -LiteralPath $Trial
if(!$dir.PSIsContainer -or $dir.LinkType -or ($Tag -and $Tag -notmatch '^[AB]\d+$')){throw 'trial input'}
$folders=@(Get-ChildItem -LiteralPath $dir.FullName -Directory|Where-Object {
    $_.Name -match '^[AB]\d+$' -and (!$Tag -or $_.Name -ceq $Tag)
})
$sessions=@(foreach($d in $folders){
    $file=Join-Path $d.FullName 'launch.json'
    if(!(Test-Path -LiteralPath $file)){throw "missing launch $($d.Name)"}
    $rec=Get-Content -LiteralPath $file -Raw|ConvertFrom-Json -DateKind String
    if($rec.label -cne $d.Name -or !$rec.mo_pid -or !$rec.mo){throw 'invalid launch record'}
    [pscustomobject]@{label=$d.Name;app='ModOrganizer.exe';id=[int]$rec.mo_pid;start=[DateTimeOffset]::Parse($rec.mo)}
    $finish=Join-Path $d.FullName 'session.json'
    if(Test-Path -LiteralPath $finish){
        $s=Get-Content -LiteralPath $finish -Raw|ConvertFrom-Json -DateKind String
        if($s.mo_pid -ne $rec.mo_pid -or $s.mo -ne $rec.mo -or $s.label -cne $rec.label -or !$s.game_pid){throw 'session linkage'}
        [pscustomobject]@{label=$d.Name;app='SkyrimSE.exe';id=[int]$s.game_pid;start=[DateTimeOffset]::Parse($s.game)}
    }
})
if(!$sessions.Count){throw 'nothing to check'}
$since=($sessions|Sort-Object start|Select-Object -First 1).start.LocalDateTime.AddSeconds(-1)
$now=Get-Date
$earliest=(Get-WinEvent -LogName Application -Oldest -MaxEvents 1).TimeCreated
if($earliest -gt $since -or $since -ge $now){throw 'event coverage'}
try{
    $entries=@(Get-WinEvent -FilterHashtable @{LogName='Application';StartTime=$since;EndTime=$now;Id=1000,1002})
}catch{
    if($_.FullyQualifiedErrorId -notmatch '^NoMatchingEventsFound,'){throw}
    $entries=@()
}
$matched=@(foreach($e in $entries){
    if($e.ProviderName -notin 'Application Error','Application Hang'){continue}
    $fields=@{}
    $xml=[xml]$e.ToXml()
    foreach($item in $xml.Event.EventData.Data){
        if($item.Name){$fields[$item.Name]=$item.InnerText}
    }
    if($fields.AppName -notin 'ModOrganizer.exe','SkyrimSE.exe'){continue}
    if(!$fields.ProcessId){throw 'incomplete application crash event'}
    foreach($s in $sessions){
        if($s.id -ne [uint32]$fields.ProcessId -or $s.app -ine $fields.AppName){continue}
        if($e.TimeCreated -lt $s.start.LocalDateTime.AddMilliseconds(-10)){continue}
        if($fields.ProcessCreationTime){
            $ticks=[long]$fields.ProcessCreationTime
            if([math]::Abs($ticks-$s.start.ToFileTime()) -gt 100000){continue}
        }
        [ordered]@{tag=$s.label;app=$s.app;id=$s.id;event=$e.Id;number=$e.RecordId;time=$e.TimeCreated.ToString('o')
                   seconds=[math]::Round(($e.TimeCreated-$s.start.LocalDateTime).TotalSeconds,6)
                   module=$fields.ModuleName;code=$fields.ExceptionCode}
    }
})
[ordered]@{sessions=$folders.Count;processes=$sessions.Count;checked=$now.ToString('o');incidents=$matched}|ConvertTo-Json -Depth 5 -Compress
