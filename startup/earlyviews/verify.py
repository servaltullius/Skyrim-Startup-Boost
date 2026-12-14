"""Verify early source-directory reads and compare only complete closed launches."""
from pathlib import Path
import argparse
import sys
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from startup.fileclasses.verify import decode,verify_plugins
from startup.earlyviews.render import script,PIN
from catalog.verify import activity,NAMES,SUMMARY
from resourcework.guarded import load,check,sha,store,healthy
from resourcework.verify import read
from resourcework import direct
from resourcework.verify import parse_log
from combo.compare import measure
from combo.full import delivery
from startup.commonpack.verify import verify_save
from stacks.elapsed import segment,STAGES

PLAN=(1,0,0,2,2,0,0,2)
TAGS=tuple(f'B{i+1}' for i in range(len(PLAN)))
PRIOR=ROOT/'.local/earlyViewsTrial/B1/Modex.log'
COLS=['pid','mode']+NAMES[1:]
END=['pid','mode']+SUMMARY
FLAGS=('SkyrimStartupEarly.audit','SkyrimStartupEarly.fast')


def parse(body,pid,mode):
    check(type(mode)==int and mode in (0,1,2) and pid>0,'invalid identity')
    head=list(decode(body,'STARTUPEARLYEND1',END))
    rows=list(decode(body,'STARTUPEARLY1',COLS))
    check(len(head)==1 and all(x['pid']==pid and x['mode']==mode for x in head+rows),
          'incomplete or wrong launch')
    meta=head[0]
    if not mode:
        check(not rows and not any(meta[n] for n in SUMMARY),'unexpected early directory activity')
        return dict(mode=mode)
    check(meta['done']==1 and meta['failed']==meta['unusable']==meta['error']==0,'incomplete preparation')
    check(meta['records']>=meta['lists']>0 and 0<meta['prepared']<=meta['lists']*2
          and meta['names']>=meta['prepared'] and meta['build_us']>=meta['collect_us']>0,'empty batch')
    check([r['layout'] for r in rows]==list(range(4)),'incomplete layouts')
    for r in rows:
        check(r['requests']>=r['found']>=r['accepted']+r['changed'] and
              r['accepted']==r['checked']+r['used'] and not r['different'],'inconsistent or changed record')
        check(r['entries']>=r['accepted'] and r['entries']>=r['cached']>=r['used'],'record coverage')
        check(r['checked']==(r['accepted'] if mode==1 else (r['accepted']+127)//128),'missing sample')
        if mode==1:check(r['cached']==r['used']==0,'audit served cached data')
        if r['layout']>1:check(r['found']==0,'unsupported layout')
    totals={k:sum(r[k] for r in rows) for k in NAMES[2:]}
    check(totals['checked']>0 and (mode==1 or totals['used']>0),'no measured reuse')
    return dict(mode=mode,meta=meta,rows=rows,totals=totals)


def clients(d):
    t=d.parent
    check(d.name in TAGS and load(t/('resources-'+d.name+'.json'))==
          dict(tag=d.name,mode=2,files=direct.tested(t)),'resource selection')
    return direct.check_clients(d,True)


def time_record(d, *, launcher=None):
    t=d.parent
    base=load(t/'before.json')
    if launcher is not None:
        original,replacement=launcher
        check(original==base['control']['ModOrganizer.exe'] and
              len(replacement)==64 and all(c in '0123456789ABCDEF' for c in replacement),
              'unexpected launcher version')
        base['control']['ModOrganizer.exe']=replacement
    data=measure(t,base,d.name)
    event=delivery(d)
    data['seconds']['dispatch_elapsed']=event['elapsed']
    data['seconds']['dispatch_cpu']=event['cpu_s']
    time=segment(data,event)
    data['intervals']={k:round(time[k],6) for k in (*STAGES,'ready')}
    data.pop('entries')
    return {k:data[k] for k in ('label','seconds','loaded','common','intervals','menu')}


def run(d,*,plan=PLAN,pin=PIN,render=script,reference=PRIOR,prior_age=0,launcher=None,catalog_series=None):
    check(d.name in TAGS[:len(plan)] and len(plan)<=len(TAGS),'tag')
    session=load(d/'session.json')
    pid=session['game_pid']
    i=TAGS.index(d.name)
    check(session['usvfs_hash'].lower()==pin and pid==load(d/'arrival.json')['pid'],'wrong build or process')
    proof=parse(read(d/'usvfs.log'),pid,plan[i])
    status=list(decode(read(d/'usvfs.log'),'STARTUPEARLYCHECK1',
                       ['pid','no_source','parent_changed','parent_invalid','monitor_failed']))
    if plan[i]:
        check(len(status)==1 and status[0]==dict(pid=pid,no_source=0,parent_changed=0,
              parent_invalid=0,monitor_failed=0),'directory monitor invalidation')
        proof['checks']=status[0]
    else:check(not status,'unrequested monitor')
    bulk=activity(d)
    check(bulk['mode']==(1 if not i else 2) and not bulk['totals']['different']
          and not any(bulk['summary'][k] for k in ('failed','error','unusable')) and
          bulk['summary']['done']==1 and bulk['totals']['checked']>0,'invalid regular inventory')
    check(parse_log(read(reference))['age']==prior_age,'prior receipt')
    checks=verify_plugins(d,tags=TAGS,render=render,clients=clients,reference=reference,seeded=True,
                          catalog_series=catalog_series)
    data=time_record(d,launcher=launcher)
    data.update(early=proof,catalog=bulk,checks=checks)
    return data


def effect(runs):
    check([r['label'] for r in runs]==list(TAGS[2:]) and
          [r['early']['mode'] for r in runs]==list(PLAN[2:]),'incomplete crossover')
    def changes(f):
        pairs=[]
        for i in range(0,len(runs),2):
            x,y=sorted(runs[i:i+2],key=lambda r:r['early']['mode'])
            check(x['early']['mode']==0 and y['early']['mode']==2,'wrong pair')
            pairs.append((f(x),f(y)))
        a,b=map(list,zip(*pairs))
        delta=[round(right-left,6) for left,right in pairs]
        return dict(control=a,early=b,paired_delta=delta,control_mean=round(mean(a),6),
                    early_mean=round(mean(b),6),delta=round(mean(delta),6),median_delta=round(median(delta),6))
    result={k:changes(lambda x:x['intervals'][k]) for k in (*STAGES,'ready')}
    for k in ('game_to_skse_fcl','skse_fcl_to_postpost','postpost_to_input','dispatch_cpu'):
        result[k]=changes(lambda x:x['seconds'][k])
    result['game_ready']=changes(lambda x:x['intervals']['ready']-x['intervals']['launcher'])
    return result


def check_counts(rows):
    # The extra traversal includes the SKSE folder. The audit does not enable
    # ActiveStartup.fast. This changes the number of raw candidates by one,
    # never the watched source directory list or prepared file records.
    for r in rows:
        tag=r['label']
        mode=r['early']['mode']
        reference=rows[3] if mode else rows[2]
        counts=[('catalog','summary')]+([('early','meta')] if mode else [])
        for kind,field in counts:
            value=r[kind][field]
            ref=reference[kind][field]
            for k in ('lists','prepared','names','missing','skipped'):
                check(value[k]==ref[k],'inventory coverage changed')
            check(value['records']+int(tag=='B1')==ref['records'],'candidate count changed')


def verify(t,out):
    restored=load(t/'verified.json')
    before=load(t/'before.json')
    healthy(load(t/'health-final.json'),len(TAGS),restored['checked'])
    check(restored['lease_released'] and not restored['running'] and restored['test_files_absent']>0
          and restored['control']==before['control'] and restored['rootbuilder'],'restore incomplete')
    check(load(t/'metadata/meta-after.json')==load(t/'metadata/meta.json'),'metadata drift')
    check(sha(ROOT/'.local/earlyViews128b/lib/usvfs_x64.dll').lower()==PIN==
          before['B']['usvfs_x64.dll']['sha'].lower(),'module changed')
    ref=load(ROOT/'verification/catalogOnly/comparison.json')['package']['files']
    check(all(ref[k]==v for k,v in before['plugins'].items()),'other payload')
    direct.validate_choice(load(t/'resources-exit.json'),'exit',direct.tested(t))
    for name,value in direct.tested(t).items():
        check(sha(t/'held'/('exit-'+name))==value,'resource restore')
    for name in FLAGS:check(load(t/(name+'.absent.json'))['absent'],'marker originally present')
    for i in range(len(PLAN)):
        mode=PLAN[i]
        if mode and (i+1==len(PLAN) or PLAN[i+1]!=mode):
            check(sha(t/'held'/(f'B{i+2}-'+FLAGS[mode-1]))==sha(t/'mode-fast'),'marker backup')
    rows=[run(t/tag) for tag in TAGS]
    for r in rows:
        check(r['common']==rows[0]['common'] and r['loaded']==rows[0]['loaded'],'plugin order or outputs')
        for name in ('parts','files','cells','snapshot'):
            check(r['checks'][name]==rows[0]['checks'][name],'inventory changed')
    check(sha(t/'held/B9-ActiveStartup.fast')==sha(t/'mode-fast') and
          not (t/'held/B2-ActiveStartup.audit').exists(),'unexpected additional marker')
    check_counts(rows)
    interaction=verify_save(t/'B8',load(t/'B8/session.json')['game_pid'])
    interaction['load_seconds']=rows[-1]['seconds']['save_pre_to_post']
    check(interaction['load_seconds']>0,'missing load timing')
    stats=effect(rows[2:])
    store(out/'comparison.json',dict(pin=PIN,runs=rows,effect=stats,interaction=interaction,restored=restored['checked'],
                                     controls=restored['controls_verified'],absent=restored['test_files_absent']))
    print(stats['ready'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:
        data=run(args.path)
        print(data['early'].get('totals',{}))
        print(data['intervals'])
