"""Build the local common-only trial from verified kit bytes, without installing it."""
from pathlib import Path
from zipfile import ZipFile
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import digest,sha,require,json_load,VFS,write_once
from startup.kit.joint_tables import members

SOURCE=ROOT/'verification/completeProgress'
DIST=ROOT/'dist'
BASE={'AsyncShaderStartup.dll','AsyncShaderStartup.ini','FasterSaveAndStartupLoading.dll',
      'FasterSaveAndStartupLoading.ini','SkyrimChildWalk.dll','SkyrimChildWalk.fast',
      'SkyrimLoadTrace.dll','SkyrimStartupBulk.dll','SkyrimStartupBulk.fast',
      'SkyrimStartupBranches.fast','SkyrimStartupStorage.fast'}
MORE={'ActiveStartup.dll','ActiveStartup.fast','SkyrimStartupPlacement.dll','SkyrimStartupPlacement.fast',
      'SkyrimStartupSharedStrings.fast','SkyrimStartupIni.fast','SkyrimStartupWait.dll','SkyrimStartupWait.fast'}
STEPS=(False,False,True,True,False,False,True)


def choose(data):
    base={k for k,v in data.items() if v['layer']=='core'}
    vfs={k for k,v in data.items() if v['layer']=='vfs'}
    require(base==BASE and set(VFS)==vfs and MORE<=data.keys() and
            not (MORE & (base|vfs)),'unverified layers')
    require(all(data[k]['layer']==('wait' if k.startswith('SkyrimStartupWait.') else 'tested')
                for k in MORE),'incorrect additional group')
    def select(names):return {k:data[k]['sha'] for k in sorted(names)}
    return dict(core=select(base),vfs=select(vfs),extra=select(MORE),extended=list(STEPS))


def reference():
    record=json_load(SOURCE/'package.json')
    summary=json_load(SOURCE/'comparison.json')
    path=DIST/record['archive']
    require(path.parent==DIST and path.is_file() and sha(path)==record['sha256'],'reference kit')
    with ZipFile(path)as f:files=members(f)
    require(digest(files['manifest.json'])==record['manifest'],'manifest')
    payload=json.loads(files['manifest.json'])['payload']
    require({k:v['sha']for k,v in payload.items()}==summary['package']['files']==
            {k[8:]:digest(v)for k,v in files.items()if k.startswith('payload/')},'reference files')
    return choose(payload),files


def replace(s,a,b):
    require(s.count(a)==1,'unexpected template '+a[:74])
    return s.replace(a,b)


def restore_controller(p, *, clients=False):
    """The common client set never creates the optional shader cache."""
    s=p.read_text(encoding='utf-8-sig')
    before='  $k=Get-FileDigest $cacheFile\n  $k|Set-Content "$t\\cache.sha"'
    after=r"""  if($Name -cne 'commonLayerTrial' -or (Test-Path -LiteralPath $cacheFile) -or (Test-Path -LiteralPath "$t\cache.sha")){throw 'unexpected cache'}
  $proof=Get-Content "$t\ShaderCache.absent.json" -Raw|ConvertFrom-Json
  if($proof.absent -ne $true -or $proof.path -ine $cacheFile -or (Test-Path -LiteralPath "$dest\SkyrimStartupShaders.dll")){throw 'shader module or prior cache'}
  Assert-Suite B
  Confirm-SharedLayer $false"""
    require(s.count(before)==1,'unexpected cache handling')
    if clients:
        after=after.replace('commonLayerTrial','portableClientsTrial')
    new=p.with_name('direct-clients145.ps1' if clients else 'direct-common122.ps1')
    raw=s.replace(before,after).encode('utf8')
    if not new.exists():write_once(new,raw)
    require(raw==new.read_bytes(),'unexpected restoration script')


def prepare(t, *, clients=False):
    t=t.resolve(strict=True)
    expected='portableClientsTrial' if clients else 'commonLayerTrial'
    require(t.parent==(ROOT/'.local').resolve() and t.name==expected
            and not (t/'before.json').exists() and not (t/'layers').exists(),'new workspace only')
    if clients:
        from startup.commonpack.clients import selection
        config,files=selection()
    else:
        config,files=reference()
    restore_controller(ROOT/'.local/control/direct.ps1',clients=clients)
    target=t/'layers'
    target.mkdir()
    for key in config['core'].keys()|config['extra'].keys():
        write_once(target/key,files['payload/'+key])
    raw=json.dumps(config,sort_keys=True,indent=2).encode()
    write_once(t/'layers.json',raw)
    common=t/'common.ps1'
    s=common.read_text('utf8')
    # The generating template still checks the unmodified providers and reference builds.
    s+=r'''
if((Get-FileDigest "$t\layers.json") -cne 'REPLACE_ME'){throw 'layer file changed'}
$selection=Get-Content "$t\layers.json" -Raw|ConvertFrom-Json -AsHashtable
$extras=[ordered]@{}
foreach($k in $selection.core.Keys){$extras[$k]=Join-Path $dest $k}
$extraLog=@('SkyrimLoadTrace.log','SkyrimChildWalk.log','SkyrimStartupBulk.log','SexLabUtil.log',
 'ActiveStartup.log','SkyrimStartupPlacement.log','SkyrimStartupWait.log')
function Confirm-SharedLayer([bool]$added){
 foreach($k in $selection.extra.Keys){
   $p=Join-Path $dest $k
   if($added){
     if(((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (Get-FileDigest $p) -cne $selection.extra[$k]){throw "engine option drift $k"}
   }elseif(Test-Path -LiteralPath $p){throw "unplanned option $k"}
 }
 foreach($k in $origins.Keys){
   if(!$extras.Contains($k) -and !$selection.extra.Contains($k) -and (Test-Path -LiteralPath (Join-Path $dest $k))){throw "unexpected test client $k"}
 }
 if((Test-Path "$root\plugins\StartupCatalog.py") -or (Test-Path "$root\plugins\StartupMetadata.py") -or
    (Test-Path "$dest\FasterCellLookup.ini") -or (Test-Path "$dest\SkyrimStartupPixels.fast")){throw 'unexpected add-on'}
}
'''.replace('REPLACE_ME',digest(raw))
    if clients:
        s+="$extraLog+='SkyrimStartupForms.log'\n"
    common.write_text(s,encoding='utf8')
    path=t/'prepare.ps1'
    s=path.read_text(encoding='utf8')
    a,b=s.index('$pgoFile='),s.index('$record.plugins=')
    require(a<b,'stage boundary')
    s=s[:a]+r'''
Confirm-SharedLayer $false
$pgoOrigins=[ordered]@{}
foreach($k in $selection.vfs.Keys){
 if($record.B[$k].sha -cne $selection.vfs[$k]){throw "unexpected VFS $k"}
}
foreach($kind in 'core','extra'){
 foreach($k in $selection[$kind].Keys){
   if((Get-FileDigest "$t\layers\$k") -cne $selection[$kind][$k] -or
      (Test-Path -LiteralPath "$dest\$k") -or (Test-Path -LiteralPath "$root\Stock Game\Data\SKSE\Plugins\$k")){
      throw "invalid candidate or target $k"
   }
   if($kind -eq 'core'){$pgoOrigins[$k]="$t\layers\$k"}
 }
}
'''+s[b:]
    path.write_text(s,encoding='utf8')
    path=t/'auxiliary.ps1'
    s=path.read_text('utf8')
    for a in ('Set-Exclusion $oldline $newline','Set-Exclusion $newline $oldline'):
        s=replace(s,' '+a+'\n'," if((Get-Exclusion $config) -cne $oldline){throw 'root configuration drift'}\n")
    s=replace(s,"'Only extend RootBuilder exclusions for numbered screenshot PNGs during the test; restore that key exactly'",
              "'Observe the normal MO2 counter while keeping Root Builder settings unchanged'")
    s=replace(s,r""" foreach ($k in 'fast','audit'){New-TrialAbsent "$dest\SkyrimStartupPixels.$k" "SkyrimStartupPixels.$k"}""",
              r""" Confirm-SharedLayer $false
 foreach($k in $selection.extra.Keys){New-TrialAbsent (Join-Path $dest $k) $k}""")
    path.write_text(s,encoding='utf8')
    # This trial explicitly leaves the SVG, photo and per-plugin modes disabled.
    (t/'mode.ps1').write_text(r'''param($prev,$next,$index)
Assert-Idle
Assert-Control
Confirm-SharedLayer $false
if("$prev-$next-$index" -notin 'off-fast-1','fast-off-9'){throw 'unknown transition'}
if((Get-ExclusionSafe $config) -cne (Get-ExclusionSafe "$t\stock.ini")){throw 'photos filtering changed'}
'No client mode or photograph filtering enabled'
'''.replace('Assert-Idle',r'''function Get-ExclusionSafe($p) {
 $line=@(Get-Content -LiteralPath $p|Where-Object{ $_.StartsWith('RootBuilder\exclusions=')})
 if($line.Count -ne 1){throw 'Root Builder configuration missing'}
 $line[0]
}
Assert-Idle'''),encoding='utf8')
    print('validated selections',len(config['core'])+len(VFS),
          len(config['core'])+len(VFS)+len(config['extra']),digest(raw))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('local',type=Path)
    prepare(cli.parse_args().local)
