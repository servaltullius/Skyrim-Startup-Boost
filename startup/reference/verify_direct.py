"""Current staged startup vs. two stock runs. Separate cache fills and profiler runs."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup')]
from reference.verify import (stock,stats,METRICS,module_check,validate_times,names,kid_summary,
                              disk_report,verify_restore,compare_record,record,delivery,ties,detail)
from combo.compare import load,check
from combo.verify_unified import activity,inspect,CACHE
from walkcache.verify_mapper import audit
from records.verify import store

TAGS=['B'+str(j) for j in range(1,8)]
WARM=['B3','B4','B5']
PROFILED=['B6','B7']
MODS=('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll')


def mesh_reference(branches,pages=False):
    if pages:return ROOT/'.local/formPageTrial/B1'
    # The new VFS is part of the audit, even with identical plugin DLLs.
    return ROOT/'.local/physicalBranchesTrial/B1' if branches else None


def verify_compiled(d,state,branches=False):
    from overlap.verify import other_components
    from combo.compare import read
    state['pool']=other_components(d,installed=True)
    if branches:
        from branches.verify import values
        state['branch']=values(read(d/'usvfs.log'),load(d/'session.json')['game_pid'],2)
    check('TrainingRuntime1' not in read(d/'ActiveStartup.log'),'instrumented build')


def check_diagnostic_fallback(branches,tag):
    check(tag is None or (branches and tag in PROFILED and tag not in WARM),
          'only a separate CPU trace may have a recorded storage failure')
    return [tag] if tag else []


def validate_one(t,tag,*,compiled=False,branches=False,pages=False,storage_fallback=None,
                 audited=None,observe_metadata=False):
    branches=branches or pages
    idle=check_diagnostic_fallback(branches,storage_fallback)
    check(not idle or tag in idle,'wrong diagnostic run')
    compiled=compiled or branches
    d=t/tag
    if pages:
        from formpages.direct import run_state
        run_state(d)
    if tag in ('A1','A2'):
        r=stock(t,tag)
        check(not (d/'SkyrimStartupForms.log').exists(),'test module in original')
        validate_times([r])
        return dict(ready=r['seconds']['mo_to_ready'],mods=r['common']['skse_count'])
    check(tag in TAGS,'trial label')
    mode=audit(t,tag,CACHE)
    state=activity(d,installed=True,local=compiled,audited=audited or mesh_reference(branches,pages),forms_idle=tag in idle,
                   observe_metadata=observe_metadata)
    if compiled:verify_compiled(d,state,branches)
    if tag in idle:return dict(mapping=mode,forms=state['links']['SkyrimStartupForms'],diagnostic_only=True)
    return dict(mapping=mode,metadata='observe' if observe_metadata else state['metadata']['complete'],
                hits=state['storage']['stored'],active=state['unified']['fast'])


def compare(rows):
    expected=['A1',*TAGS,'A2']
    check([r['label'] for r in rows]==expected,'incomplete trial')
    blocks={'stock':['A1','A2'],'first':['B1'],'second':['B2'],'warm':WARM,'diagnostic':PROFILED}
    groups={name:stats([r for r in rows if r['label'] in ids]) for name,ids in blocks.items()}
    reduction={}
    for key in METRICS:
        a=groups['stock'][key]['mean']
        b=groups['warm'][key]['mean']
        reduction[key]=dict(seconds=a-b,percent=100*(a-b)/a if a else None)
    return groups,reduction


def payload(t,base,*,compiled=False,branches=False,pages=False):
    branches=branches or pages
    compiled=compiled or branches
    t=t.resolve()
    from zipfile import ZipFile
    from io import BytesIO
    from startup.walkcache.build_addon import script_settings,package_inputs
    from startup.meta.build_paired import paired_data
    from startup.meta.render import render
    from startup.kit.manage import digest,sha
    folder='physicalBranches' if branches else 'compilerLocal' if compiled else 'unified'
    proof=load(ROOT/'verification'/folder/'package.json')
    archive=ROOT/'dist'/proof['archive']
    check(archive.parent.resolve()==(ROOT/'dist').resolve() and sha(archive)==proof['sha256'],'package')
    all_files={**base['plugins'],**{name:v['sha'] for name,v in base['B'].items()}}
    for name in ('OARStartup.fastAhead','SkyrimStartupBulk.fast','SkyrimStartupPlacement.fast',
                 'ActiveStartup.fast','SkyrimStartupPatterns.fast','SkyrimStartupIni.fast','SkyrimStartupStorage.fast'):
        all_files[name]=sha(t/'held'/('B9-'+name))
    if compiled:all_files['SkyrimStartupReuse.fast']=sha(t/'held/B9-SkyrimStartupReuse.fast')
    if branches:all_files['SkyrimStartupBranches.fast']=sha(t/'held/B9-SkyrimStartupBranches.fast')
    all_files['SkyrimStartupPixels.fast']=sha(t/'held/mode-9-fast')
    if pages:
        from formpages.direct import check_extra
        all_files=check_extra(t,base,all_files)
    with ZipFile(archive) as kit:
        check(kit.testzip() is None and digest(kit.read('manifest.json'))==proof['manifest'],'archive')
        actual={k.removeprefix('payload/'):digest(kit.read(k)) for k in kit.namelist() if k.startswith('payload/')}
        check(actual==all_files and len(actual)==37+int(compiled)+int(branches),'tested components')
        addon=paired_data(package_inputs(t),(ROOT/'.local/Inventory63.exe').read_bytes())
        with ZipFile(BytesIO(kit.read('StartupCatalog.zip'))) as z:
            check(z.testzip() is None and set(z.namelist())==set(addon)|{'README.md'},'add-on')
            for k,data in addon.items():
                if k!='README.md':check(z.read(k)==data,'different file '+k)
    options=script_settings((t/'held/StartupCatalog.py').read_bytes())
    check((t/'held/StartupMetadata.py').read_bytes()==render(Path(options['instance']),t/'metadata',4),
          'metadata script')
    result=dict(files=len(actual),archive=archive.name,sha256=proof['sha256'],addon_verified=True)
    if pages:result['separate_trial_module']={'EngineFixes.dll':base['plugins']['EngineFixes.dll']}
    return result


def restore(t):
    data=verify_restore(t)
    for filename,count in [('initial-count.json',1),('before-final-count.json',len(TAGS)),
                           ('ini-check.json',len(TAGS)+1),('total-count.json',len(TAGS)+2)]:
        stamp=load(t/filename)
        check(stamp['only_counter'] and stamp['delta']==count,'settings '+filename)
    data['total_launches']=len(TAGS)+2
    return data


def verify(t,out,*,compiled=False,branches=False,pages=False,storage_fallback=None,
           joint=None):
    branches=branches or pages
    idle=check_diagnostic_fallback(branches,storage_fallback)
    compiled=compiled or branches
    first,last=[stock(t,tag) for tag in ('A1','A2')]
    check(first['common']==last['common'] and names(t/'A1')==names(t/'A2'),'changed stock load list')
    check(first['copy']==last['copy'],'changed staging')
    base=load(t/'before.json')
    folder='compilerLocal' if compiled else 'unified'
    prior=load(ROOT/'verification'/folder/'comparison.json')
    restored=restore(t)
    if joint:
        check(pages,'joint lookup requires the validated form cache')
        proof=joint.payload(t,base)
    else:
        proof=payload(t,base,compiled=compiled,branches=branches,pages=pages)
    expected=prior['plugins'].copy()
    if compiled:
        from startup.kit.compiled import tested
        from startup.kit.manage import sha
        _,clients=tested()
        plan=load(t/'compiler.json')
        check(plan['mode']=='optimized' and set(plan)=={'mode','clients'} and
              set(clients)==set(plan['clients']),'compiler plan')
        for name,v in plan['clients'].items():
            check(v['baseline']==expected[name] and clients[name]==v['sha256']==sha(Path(v['file'])),
                  'trained image '+name)
        expected.update(clients)
    if branches:
        from startup.kit.branches import tested as previous
        measured=previous()
        check(measured['plugins']==expected,'previous clients')
        check({k for k,h in prior['vfs'].items() if measured['vfs'].get(k)!=h}=={'usvfs_x64.dll'}
              and set(prior['vfs'])==set(measured['vfs']),'unexpected VFS revision')
        prior={**prior,'vfs':measured['vfs']}
    if pages:
        from formpages.direct import run_state, PIN
        first["pages"]=run_state(t/"A1")
        last["pages"]=run_state(t/"A2")
        expected["EngineFixes.dll"]=PIN
    if joint:
        expected,prior=joint.profile(expected,prior)
    check(expected==base['plugins'] and
          prior['vfs']=={k:v['sha'] for k,v in base['B'].items()},'previous binaries')
    meta=load(t/'metadata/meta.json')
    check(meta==load(t/'metadata/meta-after.json') and meta['source']==prior['meta']['source'],'metadata')
    catalog=load(t/'mapper.json')
    for summary,name in [(meta,'StartupMetadata.py'),(catalog,'StartupCatalog.py')]:
        check(summary['script']==hashlib.sha256((t/'held'/name).read_bytes()).hexdigest(),'plugin')
    check(catalog['inventory']==prior['mapper']['inventory'],'inventory tool')
    fast=detail(t,TAGS,MODS,forms_off=idle)
    ref=load(ROOT/'verification/prescan/comparison.json')['runs'][1]
    for tag,r in zip(TAGS,fast,strict=True):
        d=t/tag
        r['records']=record(d)
        compare_record(ref['records'],r['records'])
        r['ties']=ties(d)
        inspect(d,r,installed=True,local=compiled,audited=joint.AUDIT if joint else mesh_reference(branches,pages),
                forms_idle=tag in idle,observe_metadata=getattr(joint,'OBSERVE_METADATA',False))
        if tag in idle:
            check(r['resolver']=={'mode':'off'} and not r['links']['SkyrimStartupForms']['active'],
                  'unconfirmed fallback')
            r['diagnostic_fallback']='SkyrimStartupForms'
        if compiled:verify_compiled(d,r,branches)
        if pages:r["pages"]=run_state(d)
        if joint:r.update(joint.features(d))
        check(r['unified']['fast'] and r['ties']['cumulative']['fast'],'inactive module')
        module_check(d,t/'A1',set(r['order']['added']))
        for k in ('fcl','kid_rows','kid_ini','load_accel_calls'):
            check(first['common'][k]==r['common'][k],'different '+k)
        check(r['metadata']['metadata']==prior['runs'][0]['metadata']['metadata'],'metadata readback')
        a,b=first['copy'],r['copy']
        check(a['bytes']-b['bytes']==restored['screenshot_bytes'] and
              a['staged']-b['staged']==a['screenshots']==a['in_stock_game']==restored['images'],'root staging')
        check((d/'cpu.diagsession').is_file()==(tag in PROFILED),'unexpected trace')
        r['profiled']=tag in PROFILED
    saved=fast[TAGS.index('B5')]
    check(saved['label']=='B5' and saved['navigation']['indices']==[0,1,0] and
          saved['save']['frames']>200,'interaction not checked')
    all_runs=[first,*fast,last]
    validate_times(all_runs)
    original=None
    histories=[]
    for r in all_runs:
        folder=t/r['label']
        _,counts=kid_summary(folder,load(folder/'result.json'))
        if original is None:original=counts
        r['kid']['removed_vs_first']=sorted((original-counts).elements())
        r['kid']['added_vs_first']=sorted((counts-original).elements())
        histories.append(r['kid']['order']['totals'])
    check(all(h.keys()==histories[0].keys() for h in histories),'distribution keys')
    varying={k:[h[k] for h in histories] for k in histories[0] if len({h[k] for h in histories})>1}
    groups,reduction=compare(all_runs)
    disk=disk_report(t)
    check(set(disk)=={r['label'] for r in all_runs},'drive observations')
    out.mkdir(parents=True,exist_ok=True)
    store(out/'drives.json',disk)
    store(out/'dispatch.json',[delivery(t/r['label']) for r in all_runs])
    store(out/'comparison.json',dict(runs=all_runs,groups=groups,reduction=reduction,
          varying_counts=varying,restoration=restored,plugins=base['plugins'],vfs=prior['vfs'],
          mapper=catalog,meta=meta,package=proof,preparation=TAGS[:2],profiled=PROFILED,ordinary=WARM))
    for name,g in groups.items():print(name,g['mo_to_ready'])
    print('change',reduction['mo_to_ready'],list(varying)[:4])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('trial',type=Path)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--run')
    group.add_argument('--out',type=Path)
    parser.add_argument('--compiled',action='store_true')
    parser.add_argument('--branches',action='store_true')
    parser.add_argument('--pages',action='store_true')
    parser.add_argument('--storage-fallback',choices=PROFILED)
    args=parser.parse_args()
    if args.run:print(validate_one(args.trial,args.run,compiled=args.compiled,branches=args.branches,pages=args.pages,storage_fallback=args.storage_fallback))
    else:verify(args.trial,args.out,compiled=args.compiled,branches=args.branches,pages=args.pages,storage_fallback=args.storage_fallback)
