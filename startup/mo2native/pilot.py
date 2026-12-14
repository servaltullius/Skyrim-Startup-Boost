"""Check and report the excluded launcher pilot, without counting it as a trial."""
from pathlib import Path
import json,re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.moactivity.verify import (healthy,load,sha,check,read,get,observation_dir)
from startup.earlyviews.verify import time_record


def pilot(t, *, second=False):
    official=load(ROOT/'verification/mo2native'/('folders.json' if second else 'candidate.json'))
    d=t/'B1'
    session=load(d/'session.json')
    state=load(t/'verified.json')
    before=load(t/'before.json')
    healthy(load(t/'health-final.json'),1,state['checked'])
    check(state['control']==before['control'] and state['lease_released'] and
          not state['running'] and state['rootbuilder'],'restoration')
    check(load(t/'metadata/meta-after.json')==load(t/'metadata/meta.json'),'metadata')
    check(load(t/'participant-before.json')==load(t/'participant-after.json'),'participant')
    base=t/'native'
    first=load(base/'initial.json')
    check(first['original']==load(base/'restore-done.json')['done'] and
          first['original']['sha']==official['stock_sha256']==sha(base/'original.exe').upper()
          and first['trial']==official['built_sha256']==sha(base/'candidate.exe').upper(),'launcher')
    info=observation_dir(t,d.name)
    diagnostics = {}
    if second:
        batch=load(info/'launch-native.json')
        dirs=load(info/'folder-native.json')
        check(batch['mo_pid']==dirs['mo_pid']==session['mo_pid'] and
              batch['entries']==dirs['count']==4843 and batch['staged']==batch['compared']==4539 and
              batch['fallback']==304 and batch['failed']==batch['different']==dirs['code']==0,'handoff')
        diagnostics=dict(batch=batch,dirs=dirs)
    else:
        check(not (info/'launch-native.json').exists(),'unexpected trace')
    event=load(info/f"reuse-{session['mo_pid']}.json")
    check(event['mode']=='reference' and not event['used'] and event['code']==(54 if second else 2),'fallback')
    roots=get(d)
    checks=[(e['roots'],e['order']) for e in roots['events']]
    check(len(set(checks))==1 and len(checks)==2,'root order')
    data=time_record(d,launcher=(official['stock_sha256'],official['built_sha256']))
    vfs=read(d/'usvfs.log')
    scan,=re.findall(r'parallel bulk link: (\d+) dirs .*? scan=(\d+) ms, insert=(\d+) ms',vfs)
    check('9c130cb-m1' in read(d/'mo_interface.log'),'release')
    reason=('change notification prevented directory reuse' if second else
            'no startup marker, directory sharing unavailable')
    return dict(excluded=True,reason=reason,**diagnostics,
        timings=data['intervals'], menu={k:data['menu'][k] for k in ('controls','main','message_box')},
        scan=dict(roots=int(scan[0]),scan_ms=int(scan[1]),insert_ms=int(scan[2])),
        inventory=dict(used=False,code=event['code'],seconds=event['seconds']),
        stock_restored=True,participants=2,metadata=load(t/'metadata/meta-after.json')['source']['files'],
        controls=state['controls_verified'], absent=state['test_files_absent'], released=state['lease_released'])


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--handoff',action='store_true')
    second=p.parse_args().handoff
    t=ROOT/'.local'/('nativeFoldersTrial' if second else 'nativeLauncherTrial')
    print(json.dumps(pilot(t,second=second),indent=2))
