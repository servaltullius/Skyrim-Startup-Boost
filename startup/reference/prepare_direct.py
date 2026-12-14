"""Split the local controller at existing verified idle points to add stock bookends."""
import hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CTRL=ROOT/'.local/control'
SHA='736764E89C3782D20E9D29789978B7DCCDA94669BA1455DB4882518D3B2EB82E'


def split(raw):
    if hashlib.sha256(raw).hexdigest().upper()!=SHA:raise ValueError('controller changed')
    s=raw.decode('utf-8-sig').replace('\r\n','\n')
    def once(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError(old[:60])
        s=s.replace(old,new)
    once("'Check','Stage','Start'","'Check','PrepareStock','Enable','Start'")
    once("'Finish','Restore','Preserve'","'Finish','Disable','VerifyEnd','Preserve'")
    once(" 'Stage'{"," 'PrepareStock'{")
    start=s.index("  $mode='B'\n  & \"$t\\auxiliary.ps1\"")
    end=s.index('  $disk=(Get-Partition',start)
    switch=s[start:end]
    s=s[:start]+r'''  Copy-Item -LiteralPath $config -Destination "$t\stock.ini"
  if((Get-FileDigest "$t\stock.ini") -ne (Get-FileDigest $config)){throw "configuration backup"}
'''+s[end:]
    once('  Write-Output "B prepared. Preserved $($mx.Count) settings"',r'''  Write-Output "A ready. Preserved $($mx.Count) settings"
  return
 }
 'Enable'{
  Assert-Idle;Assert-Control;Assert-Suite A;Test-OriginalRule;Test-ReferenceSet;Check-UserFiles
  if(!(Test-Path -LiteralPath "$t\A1\result.json")){throw "no reference run"}
  Check-IniDelta "$t\stock.ini" "$t\initial-count.json"
'''+switch+'  Write-Output "B ready"')
    once('function Check-IniDelta {',r'''function Check-IniDelta([string]$baseline="$save\ModOrganizer.ini",[string]$output="$t\ini-check.json") {''')
    once(r'ReadAllBytes("$save\ModOrganizer.ini")','ReadAllBytes($baseline)')
    once(r'Set-Content -LiteralPath "$t\ini-check.json"','Set-Content -LiteralPath $output')
    once(" 'Restore'{"," 'Disable'{")
    once(r'  python -B "$t\screens.py" $root "$t\images-after.json"',r'''  Check-IniDelta "$save\ModOrganizer.ini" "$t\before-final-count.json"
  'Restored stock configuration. Holding lease for final reference.'
  return
 }
 'VerifyEnd'{
  Assert-Idle;Assert-Control;Check-UserFiles;Assert-Suite A;Test-ReferenceSet;Test-OriginalRule
  Check-IniDelta "$t\stock.ini" "$t\total-count.json"
  python -B "$t\screens.py" $root "$t\images-after.json"''')
    # Keep the stock control, caller identity and full post-restore checks unmodified.
    if any(s.count(sign)!=1 for sign in ("-Restored|","Test-ReferenceSet;Check-UserFiles",
        "Assert-Idle;Assert-Suite $mode;Assert-Control;Check-UserFiles")):
        raise ValueError("controller invariant")
    return s.encode('utf-8')


if __name__=='__main__':
    output=CTRL/'direct.ps1'
    data=split((CTRL/'bench.ps1').read_bytes())
    if not output.exists():
        with output.open('xb') as f:f.write(data)
    if output.read_bytes()!=data:raise ValueError('local controller differs')
    print(hashlib.sha256(data).hexdigest().upper())
