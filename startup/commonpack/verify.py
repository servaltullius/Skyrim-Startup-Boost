"""Verify launches with unchanged MO2 photo rules and explicitly declared optional clients."""
from pathlib import Path
from statistics import mean,median
from datetime import datetime
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from startup.commonpack.prepare import BASE,MORE,STEPS,reference,sha
from reference.verify_direct import stock,delivery,stats,validate_times,restore,module_check
from combo.compare import measure,read,check,load
from records.verify import store,fields
from stacks.elapsed import segment
from schedule.verify_placement import activity as placement
from schedule.verify_early import activity as early
from sharedstrings.verify import measure as strings
from wait.verify import validate as wait
from progress.verify import inspect_window
from shareddirs.verify import scene_files
from jointtables.verify import same_errors
from branches.verify import values as branches
from scratchio.verify import activity as storage
from verify_ini import activity as ini
from children.compare import parse as child

TAGS=['A1',*[f'B{i}'for i in range(1,8)],'A2']
CORE=['B2','B5','B6']
EXT=['B3','B4','B7']


def selected(plan,tag,proof):
    check(tag in TAGS[1:-1] and proof['label']==tag,'missing label')
    extended=STEPS[int(tag[1:])-1]
    files={**plan['vfs'],**plan['core']}
    if extended:files.update(plan['extra'])
    check(proof['extended'] is extended and proof['originalExclusions'] is True
          and files==proof['files'],'enabled set changed')
    return extended


def verify_save(d,pid):
    move=load(d/'movement.json')
    save=load(d/'save.json')
    check(move==dict(pid=pid,indices=[0,1,0],held=[]),'menu movement')
    check(save['checked'] and save['pid']==pid and not save['main'] and save['playerLoaded'] and
          'HUD Menu' in save['menus'] and 'Loading Menu' not in save['menus'] and not save['messageBoxOpen']
          and save['inputReady'] and save['controlsReady'] and save['frame']-save['earlierFrame']>200,'save control')
    return dict(indices=move['indices'],frames=save['frame']-save['earlierFrame'],keyboard=save['keyboardReady'])


def settings_for_trial(clients):
    if clients:
        from startup.commonpack.clients import selection
        return selection()[0]
    return reference()[0]


def consumer_activity(p,pid,active,*,save=False):
    from ahead.verify import classify
    from ties.verify import ties
    from ordered.verify import K,row as count
    from combo.verify_unified import verify_client,forms
    import re
    source=read(p/'po3_KeywordItemDistributor.log')
    animations=read(p/'OpenAnimationReplacer.log')
    root=p/'SkyrimStartupForms.log'
    if not active:
        check('] OrderK1 ' not in source and '] OART1 ' not in animations and not root.exists(),
              'unexpected client trace')
        classify(animations,0)
        return None
    arrival=load(p/'arrival.json')
    check(arrival['pid']==pid,'arrival identity')
    report=read(root)
    links=verify_client(report,'SkyrimStartupForms',pid,True)
    resolver=forms(report,pid,arrival['tid'],'fast',save)
    k=count(source,'OrderK1',K)
    check((k['pid'],k['fast'],k['audit'],k['different'])==(pid,1,0,0) and
          k['eligible']==k['indexed']>0 and k['grams']>0 and k['total']>0 and
          k['searched']==k['used']>0 and k['checked']==(k['searched']+63)//64,'keyword reuse')
    lines=[s for s in source.splitlines() if '] Startup ' in s and ' records=' in s]
    check(lines and all(re.search(r' audit=false mismatches=0\s*$',s) for s in lines),'keyword results')
    ahead=classify(animations,2)
    ordering=ties(p)
    check(ordering['cumulative']['fast']==1,'wrong ordering')
    return dict(forms=resolver,links=links,keywords=k,batches=len(lines),ahead=ahead,ordering=ordering)


def read_run(t,tag,plan,*,clients=False):
    paths=load(t/'before.json')
    check(plan['core']==paths['plugins'] and plan['vfs']=={k:v['sha']for k,v in paths['B'].items()},'candidate')
    p=t/tag
    s=load(p/'session.json')
    pid=s['game_pid']
    base=t/'A1'
    if tag.startswith('A'):
        row=stock(t,tag)
        row['kind']='stock'
    else:
        opt=selected(plan,tag,load(t/('layer-'+tag+'.json')))
        row=measure(t,paths,tag)
        row.pop('entries')
        row['kind']='extended' if opt else 'core'
        row['copy']=load(p/'copy-proof.json')
        extras={k for k in (BASE|MORE if opt or clients else BASE) if k.endswith('.dll')}
        if clients and opt:extras.add('SkyrimStartupForms.dll')
        order=module_check(p,base,extras)
        check(not order['changed_version_labels'] and row['loaded']==len(extras)+order['existing'],'existing clients changed')
        row['order']=order
        log=read(p/'FasterSaveAndStartupLoading.log')
        row['strings']=strings(log,pid,2 if opt or clients else 0)
        bulk=fields(read(p/'SkyrimStartupBulk.log'),'BulkEnd1')
        check(bulk['pid']==pid and bulk['mode']==2 and bulk['ok']==1,'bulk mode')
        row['bulk']=bulk
        row['children']=child(read(p/'SkyrimChildWalk.log'),pid,'fast',save=(tag=='B7'))
        row['storage']=storage(p,2)
        row['branches']=branches(read(p/'usvfs.log'),pid,2)
        row['ini']=ini(p,2 if opt or clients else 0)
        if opt or clients:
            row['placement']=placement(p)
            row['early']=early(p)
            row['wait']=wait(read(p/'SkyrimStartupWait.log'),row['placement']['main']['main'],pid)
            check(row['wait']['fast']==row['early']['fast']==1,'placement')
        else:
            check(all(not(p/(name+'.log')).exists() for name in ('SkyrimStartupPlacement','ActiveStartup','SkyrimStartupWait')),
                  'extended logs in core')
        if tag=='B7':
            row['save']=verify_save(p,pid)
            row['strings_save']=strings(log,pid,2,'kPreLoadGame')
            check(row['seconds']['save_pre_to_post']>0,'save timing')
    if clients:row['consumers']=consumer_activity(p,pid,row['kind']=='extended',save=(tag=='B7'))
    check(row['copy']==load(base/'copy-proof.json') and
          row['copy']['screenshots']==row['copy']['in_stock_game']==load(t/'images-before.json')['files'],'root contents')
    row['window']=inspect_window(p)
    check(not row['window']['fast'] and row['window']['coverage']==inspect_window(base)['coverage'],'FCL changed')
    check(scene_files(p)==scene_files(base),'inconsistent scenes')
    event=delivery(p)
    row['seconds']['dispatch_elapsed']=event['elapsed']
    row['timeline']=segment(row,event)
    validate_times([row])
    return row,event


def show(t,tag,*,clients=False):
    plan=settings_for_trial(clients)
    row,event=read_run(t,tag,plan,clients=clients)
    print(tag,row['kind'],row['seconds']['mo_to_ready'],row['loaded'],event['count'])


def deltas(rows):
    by={r['label']:r for r in rows}
    check(list(by)==TAGS and len(rows)==len(by),'incomplete comparison')
    check(all(by[k]['kind']==v for v,labels in [('core',CORE),('extended',EXT),('stock',['A1','A2'])]
              for k in labels) and by['B1']['kind']=='core','counterbalancing')
    diff={}
    for key in ('launcher','game_input','before_listeners','listeners','remaining','ready'):
        sample=lambda runs:[by[k]['timeline'][key] for k in runs]
        first,second=sample(CORE),sample(EXT)
        a,b=sample(['A1','A2'])
        pairs=[x-y for x,y in zip(first,second,strict=True)]
        diff[key]=dict(stock=mean((a,b)),core=mean(first),extended=mean(second),
                       core_median=median(first),extended_median=median(second),
                       core_minus_extended=pairs,average=mean(pairs),
                       stock_minus_core=mean((a,b))-mean(first),stock_minus_extended=mean((a,b))-mean(second))
    return diff


def comparison(t,*,clients=False):
    from collections import Counter
    import re
    def count(p):
        lines=read(t/p/'po3_KeywordItemDistributor.log').splitlines()
        return Counter(re.sub(r'\[0xFF[0-9a-fA-F]{6}\]','[dynamic]',s.split(']',1)[-1].strip())
                       for s in lines if re.search(r' added to \d+/\d+',s))
    plan=settings_for_trial(clients)
    check(plan==load(t/'layers.json'),'manifest changed')
    rows,events=map(list,zip(*(read_run(t,k,plan,clients=clients) for k in TAGS)))
    validate_times(rows)
    ref={key:count(key) for key in ('A1','A2')}
    backup=ROOT/'.local/fullProgressTrial'
    check(all(c.total()>0 for c in ref.values()),'empty keywords')
    for k in ('A1','A2'):
        lines=read(backup/k/'po3_KeywordItemDistributor.log').splitlines()
        ref['121-'+k]=Counter(re.sub(r'\[0xFF[0-9a-fA-F]{6}\]','[dynamic]',s.split(']',1)[-1].strip())
                             for s in lines if re.search(r' added to \d+/\d+',s))
    for row in rows:
        raw=count(row['label'])
        row['matches']=[label for label,control in ref.items() if control==raw]
        check(row['matches'] and raw.total()==row['common']['kid_rows'],'different keyword output')
    for name in ('B5','exit'):
        for k,h in plan['extra'].items():
            check(sha(t/'held'/(name+'-'+k))==h,'removed file drift')
    last=load(t/'layer-exit.json')
    check(last['files']=={**plan['vfs'],**plan['core']} and not last['extended'] and last['originalExclusions'],'final state')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata changed')
    restored=restore(t)
    for key in ('mo_pid','game_pid'):
        check(len({(load(t/r['label']/'session.json')[key],r['timestamps']['mo'])for r in rows})==len(rows),'duplicate launch')
    doc=dict(runs=rows,initial='B1',core=CORE,extended=EXT,stock=['A1','A2'],effects=deltas(rows),
             pg_errors=same_errors(t,TAGS),plan=plan,restoration=restored)
    if clients:
        doc['configuration']=dict(core='common-122-extended',extended='common-122-extended plus KID, OAR and SkyPatcher resolver')
        status=load(t/'health-final.json')
        check(status['sessions']==len(TAGS) and status['processes']==2*len(TAGS) and not status['incidents'],'native errors')
        doc['health']=status
    return doc,events


def verify(t,out,*,clients=False):
    doc,events=comparison(t,clients=clients)
    out.mkdir(parents=True,exist_ok=True)
    store(out/'comparison.json',doc)
    store(out/'dispatch.json',events)
    print(doc['effects']['ready'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    g=cli.add_mutually_exclusive_group(required=True)
    g.add_argument('--run',choices=TAGS)
    g.add_argument('--out',type=Path)
    cli.add_argument('--clients',action='store_true')
    args=cli.parse_args()
    if args.run:show(args.trial,args.run,clients=args.clients)
    else:verify(args.trial,args.out,clients=args.clients)
