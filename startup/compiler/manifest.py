"""Create a private validation manifest. This module does not install any files."""
import argparse
import json
from pathlib import Path
from rebuild import get_graph, verify_binary, PROJECTS
from target import ROOT, PRIVATE, check, fingerprint, need, regular


def load(path):
    return json.loads(regular(path).read_text('utf-8-sig'))


def main(base,trial,keys,mode,helper):
    need(base.parent==trial.parent==PRIVATE and trial.name.endswith('Trial'),'study')
    regular(trial,True)
    regular(base,True)
    refs=load(ROOT/'verification/reuseLocal/comparison.json')['plugins']
    manifest=dict(mode=mode,clients={})
    for k in keys:
        folder=base/k/mode
        proof=load(folder/'image.json')
        root,ref,module,*_=get_graph(k)
        need(module not in manifest['clients'],'duplicate')
        path=regular(folder/module)
        result=verify_binary(ref,path,mode in ('train','sample'),mode=='sample')
        if mode=='sample':
            need(proof['callback']==fingerprint(ROOT/'startup/compiler/Capture.cpp'),'changed collector')
        need(all(proof[f]==v for f,v in result.items()),'different image')
        need(result['reference']==refs[module],'wrong starting module')
        if mode=='optimized':
            bank='profile-sample' if (folder.parent/'sample/image.json').is_file() else 'profile'
            need(min(proof['functions'])>0 and (folder.parent/bank/'merged.json').is_file(),'no feedback')
        manifest['clients'][module]=dict(file=str(path),sha256=result['sha256'],baseline=refs[module])
    if mode in ('sample','train'):
        env=check(base)
        need(not any(p.is_file() for p in Path(env['output']).iterdir()),'unclaimed PGO data')
        active=regular(ROOT/'build/windows/x64/releasedbg/ActiveStartupTraining.dll')
        need(helper and fingerprint(active)==helper,'training helper')
        manifest['helper']=dict(file=str(active),sha256=helper,baseline=refs['ActiveStartup.dll'])
        manifest['runtime']=env
    with (trial/'compiler.json').open('x',encoding='utf8') as f:json.dump(manifest,f,indent=2)
    print(fingerprint(trial/'compiler.json'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('trial',type=Path)
    parser.add_argument('keys',nargs='+',choices=list(PROJECTS))
    parser.add_argument('--mode',choices=('train','sample','optimized','ltcg'),required=True)
    parser.add_argument('--helper')
    a=parser.parse_args()
    main(a.base.absolute(),a.trial.absolute(),a.keys,a.mode,a.helper)
