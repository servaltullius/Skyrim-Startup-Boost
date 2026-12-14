"""Focused repeatability study, excluded from the speed comparison."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from startup.resourcework import verify as v
from combo.full import verify_restore

STEPS=(1,2,1,1)
def run(d):
    t=d.parent
    v.check(t.name=='resourceWorkTrial' and d.name in ('B1','B2','B3','B4'),'study run')
    i=int(d.name[1:])-1
    mode=STEPS[i]
    group=v.load(t/('resources-'+d.name+'.json'))
    report=v.load(v.OUT/'build.json')
    expect={k:m['trial']['sha']for k,m in report.items()}
    expect['SkyrimStartupResources.'+('audit'if mode==1 else 'fast')]=v.digest(t/'mode-fast')
    v.check(group==dict(tag=d.name,mode=mode,files=expect),'study selection')
    v.prior.catalog(t,d.name,v.prior.CACHE)
    v.prior.activity(d,full_after_audit=True,local=True)
    v.ordered(d,order=v.STEADY)
    v.receipt(d,v.record(d),i,modes=v.MODES,seeded=False)
    v.check(v.inspect_window(d)['fast']==v.config(t,d)==1,'progress')
    p=v.load(d/'session.json')['game_pid']
    data=v.measure(v.read(d/(v.PH+'.log')),v.read(d/(v.FS+'.log')),mode,p)
    v.check(data['strings']['compared']==int(mode==1),'missing review')
    return data


def verify(t):
    rows=[run(t/('B'+str(i+1))) for i in range(len(STEPS))]
    reviewed=[r for r in rows if r['mode']==1]
    v.check(len({s['strings']['pid']for s in rows})==len(rows),'duplicate PID')
    for name,keys in [('images',['count','bytes','largest']),('strings',['texts','identifiers'])]:
        v.check(len({tuple(row[name][k] for k in keys) for row in rows})==1,'stable totals')
    v.check(v.load(t/'resources-exit.json')==dict(tag='exit',mode=0,files={}) and
            v.load(t/'metadata/meta.json')==v.load(t/'metadata/meta-after.json'),'incomplete restoration')
    signatures=sorted({r['strings']['shape'] for r in reviewed})
    doc=dict(reviewed=signatures,observations=rows,restoration=verify_restore(t),timings_eligible=False)
    v.store(v.OUT/'study.json',doc)
    print('reviewed',signatures,'change',doc['restoration']['run_counter_delta'])

if __name__=='__main__':
    d=Path(sys.argv[1])
    if d.name=='resourceWorkTrial':verify(d)
    else:print(d.name,run(d)['strings'])
