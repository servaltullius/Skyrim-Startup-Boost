"""Offline read-only audit. Only aggregate counts and content digests leave this process."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import argparse

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.inflate.sizes import files,leaf,lines

DEFAULTS={'skyrim.esm','update.esm','dawnguard.esm','hearthfires.esm','dragonborn.esm'}
TOOL=ROOT/'build/recordReview130/bin/Overlap/release/Overlap.exe'


def active(order,plugins,defaults):
    ids=[leaf(x).casefold() for x in order]
    listed={leaf(x.removeprefix('*')).casefold():x.startswith('*') for x in plugins}
    if len(set(ids))!=len(ids) or len(listed)!=len(plugins):raise ValueError('ambiguous list')
    implicit=set(ids)-listed.keys()
    if not implicit<=defaults or not listed.keys()<=set(ids) or any(k in listed and not listed[k] for k in defaults):
        raise ValueError('unexpected plugin selection')
    return [n for n,k in enumerate(ids) if listed.get(k,k in implicit)],len(implicit)


def scan(root,profile,*,tool=TOOL):
    pf=root/'profiles'/leaf(profile)
    def pins():
        return {k:sha256((pf/(k+'.txt')).read_bytes()).hexdigest().upper() for k in ('loadorder','plugins','modlist')}
    version=pins()
    load=lines(pf/'loadorder.txt')
    choices,implicit=active(load,lines(pf/'plugins.txt'),DEFAULTS|
                           {leaf(n).casefold() for n in lines(root/'Stock Game/Skyrim.ccc')})
    resolved=files(root,profile)
    if [p.name.casefold() for p in resolved]!=[x.casefold() for x in load]:raise ValueError('order changed')
    inputs=[resolved[n] for n in choices]
    def identity():
        return [(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns) for s in (p.stat() for p in inputs)]
    before=identity()
    output=subprocess.run([str(tool)],input=json.dumps(list(map(str,inputs))).encode(),stdout=subprocess.PIPE,check=True)
    data=json.loads(output.stdout)
    if version!=pins() or before!=identity() or sum(row[2] for row in before)!=data['bytes']:
        raise ValueError('plugin source changed during read')
    if data['plugins']!=len(inputs):raise ValueError('count changed')
    for tag in ('B6','B7'):
        measured=json.loads((ROOT/'.local/catalogPartsTrial'/tag/'session.json').read_bytes())
        if any(measured[k]!=v for k,v in version.items()):raise ValueError('different launch order')
    return dict(profile_inputs=version,listed=len(load),implicit=implicit,checked=len(inputs)-implicit,inventory=data)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('profile')
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    data=scan(args.root.resolve(),args.profile)
    if args.out:
        with args.out.open('x',encoding='utf8',newline='\n') as f:
            f.write(json.dumps(data,indent=2)+'\n')
    print({k:v for k,v in data['inventory'].items() if k!='byType'})
