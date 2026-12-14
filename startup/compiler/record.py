"""Bind each local MSVC code profile to one confirmed game and one build."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
if __package__:
    from .target import PRIVATE,need,fingerprint,regular,check
else:
    from target import PRIVATE,need,fingerprint,regular,check


def load(path):
    return json.loads(regular(path).read_text('utf-8-sig'))


def store(path,meta):
    with path.open('x',encoding='utf8') as f:json.dump(meta,f,indent=1)


def gather(folder,trial,run):
    need(folder.parent==PRIVATE and trial.parent==PRIVATE and re.fullmatch('B[1-9]',run),'trial')
    info=check(folder)
    counter=regular(Path(info['output']),True)
    capture=trial/run
    a=load(capture/'arrival.json')
    session=load(capture/'session.json')
    times=load(capture/'result.json')['timestamps']
    pid=session['game_pid']
    need(pid==a['pid']>0 and session['mo_pid']>0,'trial identity')
    early=regular(capture/'ActiveStartup.log').read_text('utf-8-sig')
    need(re.findall(r'TrainingRuntime1 pid=(\d+) active=(\d+)',early)==[(str(pid),'1')],'runtime not registered')
    manifest=load(trial/'compiler.json')
    started=datetime.fromisoformat(times['game']).timestamp()
    ended=datetime.fromisoformat(times['menu']).timestamp()
    manual=manifest['mode']=='sample'
    need(started<ended and (manual or manifest['mode']=='train'),'training only')
    if manual:
        n=len(manifest['clients'])
        need(re.findall(r'TrainingMenu1 pid=(\d+) calls=(\d+) files=(\d+) err=(\d+)',early)
             ==[(str(pid),str(n),str(n),'0')],'incomplete menu capture')
    stage=load(trial/'before.json')['plugins']
    samples={}
    dest=counter/(trial.name+'-'+run)
    need(not dest.exists(),'existing evidence')
    selection=[]
    for name,ref in manifest['clients'].items():
        need(ref['sha256']==stage[name] and ref['sha256']==fingerprint(Path(ref['file'])),'different build')
        stem=Path(name).stem
        files=[p for p in counter.iterdir() if re.fullmatch(re.escape(stem)+r'(?:-Startup)?!\d+\.pgc',p.name,re.I)]
        need(files,'no counters '+name)
        for f in files:
            regular(f)
            meta=f.stat()
            need(meta.st_size>128 and meta.st_mtime>=started,'wrong profile lifetime')
        # A named capture at menu is authoritative, even if the runtime also
        # writes a second, unrelated file on normal shutdown.
        exact=[p for p in files if p.name==stem+'!900.pgc']
        if manual:
            exact=[p for p in files if p.name.startswith(stem+'-Startup!')]
        need(len(exact)==1 or (not manual and len(files)==1),'ambiguous capture '+name)
        f=(exact or files)[0]
        if manual:
            need(ended-6<=f.stat().st_mtime<=ended+6,'not captured at menu')
        samples[name]=dict(sample=f.name,sha256=fingerprint(f),instrumented=ref['sha256'],size=f.stat().st_size)
        selection+=files
    candidates=[p for p in counter.iterdir() if p.is_file()]
    need(len(candidates)==len(selection)==len(set(selection)) and set(candidates)==set(selection),
         'unknown training files in output')
    dest.mkdir()
    for f in selection:
        need(f.resolve().parent==counter and f.is_file(),'profile location')
        f.rename(dest/f.name)
    need(all(fingerprint(regular(dest/n['sample']))==n['sha256'] for n in samples.values()),'counter drift')
    store(dest/'samples.json',dict(pid=pid,run=run,samples=samples))
    print(run,pid,[(k,n['size']) for k,n in samples.items()])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('trial',type=Path)
    parser.add_argument('run')
    args=parser.parse_args()
    gather(args.folder.absolute(),args.trial.absolute(),args.run)
