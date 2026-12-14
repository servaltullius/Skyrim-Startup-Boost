"""Validate live Root decisions against stock and complete launch traces."""
import argparse
from pathlib import Path
import json,re,math,sys
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.earlyviews.verify import (run as launch, PIN, TAGS, FLAGS, healthy, load, read, check,
                                       store, sha, verify_save, STAGES, direct)
from startup.moactivity.render import INPUT, RBF, builder, script
from walkcache.verify_mapper import observation_dir
from walkcache.build_addon import script_settings

EARLY=(1,2,2,2,2,2,2,2)
MODES=('check','check','direct','try','try','direct','direct','try')
PRIOR=ROOT/'.local/rootPresenceTrial/B6/Modex.log'


def observations(events,mode,pid):
    check(events and mode in MODES and pid>0,'missing Root calls')
    for item in events:
        check(item['pid']==pid and item['mode']==mode and 'error' not in item,'wrong Root capture')
        check(type(item['roots'])==int and item['roots']>=0 and re.fullmatch('[a-f0-9]{64}',item['order']),
              'invalid result')
        for key,want in [('fast_s',mode!='direct'),('original_s',mode!='try')]:
            check((key in item)==want and (not want or (math.isfinite(item[key]) and 0<item[key]<60)),
                  'missing or incorrect mode')
        if mode!='direct':
            check(item['fallback'] is False and item['names']>=item['queried']>=item['roots'] and
                  item['names']>0,'fallback or invalid query counts')
        if mode=='check':check(item['match'] is True,'live Root disagreement')
    return dict(method=mode,calls=len(events),events=events,
                first=events[0]['fast_s' if mode=='try' else 'original_s'])


def signature(info):
    return [(e['roots'],e['order']) for e in info['events']]


def get(d, modes=MODES):
    pid=load(d/'session.json')['mo_pid']
    path=observation_dir(d.parent,d.name)/f'roots-{pid}.jsonl'
    return observations([json.loads(line) for line in path.read_text('ascii').splitlines()],
                        modes[TAGS.index(d.name)],pid)


def run(d, *, modes=MODES, reference=PRIOR, age=5, launcher=None, pin=PIN, render=script, catalog_series=None):
    check(observation_dir(d.parent,d.name).name==d.name,'requires launch isolation')
    row=launch(d,plan=EARLY,reference=reference,prior_age=age,render=render,
               launcher=launcher,pin=pin,catalog_series=catalog_series)
    row['roots']=get(d,modes)
    baseline=get(d.parent/'B1',modes)
    check(signature(row['roots'])==signature(baseline),'Root paths changed')
    if row['roots']['method']!='direct':
        check([(x['names'],x['queried']) for x in row['roots']['events']]==
              [(x['names'],x['queried']) for x in baseline['events']],'Root coverage changed')
    return row


def effect(rows):
    check([r['label'] for r in rows]==list(TAGS[2:]) and
          [r['roots']['method'] for r in rows]==list(MODES[2:]),'incomplete crossover')
    def pair(fn):
        control=[]; fast=[]
        for i in range(0,len(rows),2):
            a,b=sorted(rows[i:i+2],key=lambda r:r['roots']['method'])
            check(a['roots']['method']=='direct' and b['roots']['method']=='try','pair')
            control.append(fn(a))
            fast.append(fn(b))
        diff=[round(y-x,6) for x,y in zip(control,fast)]
        return dict(control=control,fast=fast,paired_delta=diff,control_mean=round(mean(control),6),
             fast_mean=round(mean(fast),6),delta=round(mean(diff),6),median_delta=round(median(diff),6))
    out={key:pair(lambda r:r[g][key]) for g,keys in [
        ('intervals',(*STAGES,'ready')),('seconds',('mo_before_root','root_build','mappings_to_game')),
        ('roots',('first',))] for key in keys}
    out['game_ready']=pair(lambda r:round(r['intervals']['ready']-r['intervals']['launcher'],6))
    return out


def verify(t,out, *, reader=run, compare=effect, pin=PIN, vfs='earlyViews128b', compare_inputs=None):
    state=load(t/'verified.json')
    before=load(t/'before.json')
    healthy(load(t/'health-final.json'),len(TAGS),state['checked'])
    check(state['lease_released'] and not state['running'] and state['test_files_absent']>0 and
          state['control']==before['control'] and state['rootbuilder'],'restore incomplete')
    check(load(t/'metadata/meta-after.json')==load(t/'metadata/meta.json'),'metadata drift')
    check(sha(ROOT/'.local'/vfs/'lib/usvfs_x64.dll').lower()==pin==
          before['B']['usvfs_x64.dll']['sha'].lower(),'module changed')
    rb=load(t/'participant-before.json')
    check(len(rb)==2 and rb==load(t/'participant-after.json'),'participant restore')
    cfg=load(t/'mapper.json')
    check(rb[0]['name']==RBF.name and rb[0]['sha256'].lower()==INPUT==cfg['original'],'unknown Root source')
    for f in rb:check(sha(t/'participant'/f['name'])==f['sha256'],'participant backup')
    opts=script_settings((t/'held/StartupCatalog.py').read_bytes())
    check(Path(opts['storage'])==t.resolve()/'state' and sha(t/'participant.py').lower()==cfg['participant']
          and builder((t/'participant'/RBF.name).read_bytes(),Path(opts['storage']),Path(opts['profile']))==
              (t/'participant.py').read_bytes(),'participant mismatch')
    ref=load(ROOT/'verification/earlyViews/comparison.json')['runs'][3]
    files=load(ROOT/'verification/catalogOnly/comparison.json')['package']['files']
    check(all(files[k]==v for k,v in before['plugins'].items()),'unrelated payload')
    direct.validate_choice(load(t/'resources-exit.json'),'exit',direct.tested(t))
    for name,value in direct.tested(t).items():
        check(sha(t/'held'/('exit-'+name))==value,'resource restore')
    for name in FLAGS:check(load(t/(name+'.absent.json'))['absent'],'original marker')
    for tag,name in [('B2',FLAGS[0]),('B9',FLAGS[1]),('B9','ActiveStartup.fast'),
                     ('B3','SkyrimStartupGroups.audit'),('B3','SkyrimStartupOrdered.audit')]:
        check(sha(t/'held'/(tag+'-'+name))==sha(t/'mode-fast'),'unverified marker')
    rows=[reader(t/tag) for tag in TAGS]
    for r in rows:
        check(r['common']==rows[0]['common'] and r['loaded']==rows[0]['loaded'],'order or outputs')
        if compare_inputs is not None:compare_inputs(r,rows)
        for name in (('parts',) if compare_inputs is None else ())+('files','cells','snapshot'):
            check(r['checks'][name]==rows[0]['checks'][name],'inventory changed')
        for part,key in [('catalog','summary'),('early','meta')]:
            totals,expected=r[part][key],ref[part][key]
            for k in ('lists','prepared','names','missing','skipped'):
                check(totals[k]==expected[k],'directory coverage')
            delta={'B1':-1,'B2':2}.get(r['label'],0)
            check(totals['records']==expected['records']+delta,'marker count')
    interaction=verify_save(t/'B8',load(t/'B8/session.json')['game_pid'])
    interaction['load_seconds']=rows[-1]['seconds']['save_pre_to_post']
    check(interaction['load_seconds']>0,'save load')
    stats=compare(rows[2:])
    store(out/'comparison.json',dict(pin=pin,runs=rows,effect=stats,interaction=interaction,
          restored=state['checked'],controls=state['controls_verified'],absent=state['test_files_absent'],
          root_files_preserved=len(rb)))
    print(stats['ready'],stats['first'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('path',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.out:verify(args.path,args.out)
    else:
        data=run(args.path)
        print(data['roots'])
        print(data['intervals'])
