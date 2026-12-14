"""Additional checks when a temporary Engine Fixes variant is part of a direct comparison."""
from pathlib import Path
from .verify import ROOT,PIN,proof,components,load,read,check

ORIGINAL={'EngineFixes.dll':'5D1384ACFB523ABD1333F5AF71AF0B7D131B6EBB1A0EE6B3EDFF86FB4C93ADF3',
          'EngineFixes.toml':'232E8713034A2E23E877D1AC030B0A932C3F9B24E2A9078C9E7D4784314AE277',
          'EngineFixes_preload.txt':'E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855'}

def identity(base):
    check(all(base['control'].get(k)==v for k,v in ORIGINAL.items()),'installed component changed')
    check(base['plugins'].get('EngineFixes.dll')==PIN,'different comparison build')

def run_state(folder):
    identity(load(folder.parent/'before.json'))
    if folder.name in ('A1','A2'):
        log=read(folder/'EngineFixes.log')
        check('StartupFormPages' not in log and 'EngineFixes SKSE Load' in log and
              components(log)==components(read(ROOT/'.local/referenceBranchesTrial/A1/EngineFixes.log')),
              'different original Engine Fixes')
        return {'original':True}
    return proof(folder,order=(2,)*7)

def check_extra(t,base,files):
    identity(base)
    previous=load(ROOT/'verification/formPages/comparison.json')
    audit=previous['runs'][0]['pages']
    check(previous['plugins']==base['plugins'] and previous['vfs']=={k:r['sha'] for k,r in base['B'].items()}
          and audit['data']['mode']==audit['save']['mode']==1 and audit['save']['compared']>audit['data']['compared']>0
          and not any(r['different'] for r in (audit['data'],audit['save'])),'no prior audit')
    marker=(t/'held/B9-SkyrimStartupFormPages.fast').read_bytes()
    check(marker==(t/'held/B9-SkyrimStartupBranches.fast').read_bytes() and marker.endswith(b'fast'),'selector')
    check(files.get('EngineFixes.dll')==PIN,'extra module mismatch')
    return {k:v for k,v in files.items() if k!='EngineFixes.dll'}
