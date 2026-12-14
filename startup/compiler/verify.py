"""Paired closed-process launches of original and optimized client builds."""
import argparse
import hashlib
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from combo import verify_unified as prior
from ties.verify import analyze
from records.verify import store
from overlap.verify import other_components
from startup.walkcache.build_addon import script_settings,script

ORDER=(1,1,0,1,1,0,0,1,0)


def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest().upper()


def selection(t,index):
    tag='B'+str(index)
    path=t/('compiler-'+tag)
    plan=t/'compiler.json'
    row=load(path/'selection.json')
    base=load(t/'before.json')['plugins']
    v=load(plan)
    check(v['mode']=='optimized' and v['clients'] and set(v)=={'mode','clients'},'trial condition')
    check(row['plan']==digest(plan) and row['tag']==tag,'wrong plan')
    sel='optimized' if ORDER[index-1] else 'baseline'
    prev='optimized' if index>1 and ORDER[index-2] else 'baseline'
    check(row['selection']==sel and row['previous']==prev,'switch order')
    check(set(row['modules'])==set(v['clients']),'partial selection')
    for name,c in v['clients'].items():
        check(base[name]==c['baseline'] and c['baseline']!=c['sha256'],'wrong reference')
        check(digest(Path(c['file']))==c['sha256'],'image drift')
        check(row['modules'][name]==(c['sha256'] if sel=='optimized' else c['baseline']),'image not selected')
        if prev!=sel:
            check(digest(path/name)==(c['sha256'] if prev=='optimized' else c['baseline']),'wrong prior copy')
        else:check(not (path/name).exists(),'unplanned switch')
    return dict(fast=ORDER[index-1],**row)


def run_proof(d):
    row=selection(d.parent,int(d.name[1:]))
    time=load(d/'result.json')['timestamps']
    check(datetime.fromisoformat(row['confirmed'])<datetime.fromisoformat(time['mo']),'selected late')
    raw=read(d/'skse64.log')
    check('TrainingRuntime1' not in read(d/'ActiveStartup.log'),'training active')
    for name in row['modules']:
        found=re.findall(r'(?m)^plugin '+re.escape(name)+r' .*loaded correctly \(handle \d+\)',raw)
        check(len(found)==1,'plugin load '+name)
    return row


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r['compiler']=run_proof(d)


def diff(a,b):
    check(len(a)==len(b)>0,'incomplete comparison')
    return dict(baseline=a,optimized=b,pairs=[round(y-x,6) for x,y in zip(a,b)],
        baseline_mean=round(mean(a),6),optimized_mean=round(mean(b),6),
        baseline_median=median(a),optimized_median=median(b),mean_change=round(mean(b)-mean(a),6))


def stats(rows):
    check([x['compiler']['fast'] for x in rows]==list(ORDER[2:8]),'pairs')
    def group(f):
        return diff(*([round(f(r),6) for r in rows if r['compiler']['fast']==v] for v in (0,1)))
    results={k:group(lambda r:r['seconds'][k]) for k in
        ('mo_to_game','game_to_input','input_to_data','data_to_menu','mo_to_ready','dispatch_elapsed','dispatch_cpu')}
    mods=list(rows[0]['compiler']['modules'])
    for m in mods:
        if all(m in r['listeners_ms'] for r in rows):
            results[m]=group(lambda r:r['listeners_ms'][m]/1000)
    results['pg_data']=group(lambda r:r['pool']['data']['us']/1e6)
    results['pg_face']=group(lambda r:r['pool']['face']['us']/1e6)
    return results


def compatibility(t,runs):
    """Require the same load order and only KID results also seen unmodified."""
    def values(d):
        lines=read(d/'po3_KeywordItemDistributor.log').splitlines()
        # Dynamic ids are assigned at run time, so compare names and counts.
        return Counter(re.sub(r'\[0xFF[0-9a-fA-F]{6}\]','[dynamic]',s.split(']',1)[-1].strip())
                       for s in lines if re.search(r' added to \d+/\d+',s))
    def names(d):
        return re.findall(r'(?m)^plugin (.+?) \(.+?\) loaded correctly',read(d/'skse64.log'))
    ref=ROOT/'.local/referenceLatestTrial'
    base=[values(ref/i) for i in ('A1','A2')]
    check(all(row and row.total()==base[0].total() for row in base),'stock keyword counts')
    roster=names(ROOT/'.local/diskCatalogTrial/B3')
    check(roster and len(roster)==len(set(roster)),'previous roster')
    audits=[]
    for r in runs:
        d=t/r['label']
        x=values(d)
        check(x in base,'new KID count or identity '+r['label'])
        check(names(d)==roster,'SKSE order '+r['label'])
        audits.append(dict(label=r['label'],loaded=len(roster),
            records=x.total(),matches=[j for j,k in zip(('A1','A2'),base) if x==k]))
    return audits


def verify(t,out):
    tags=['B'+str(i+1) for i in range(8)]
    out.mkdir(exist_ok=True,parents=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'compiler',inspect,modules,expected_modes=ORDER[:8])
    obj=load(out/'comparison.json')
    runs=obj['runs']
    obj.pop('warm')
    obj['preparation']=tags[:2]
    obj['reset']=selection(t,9)
    check(not (t/'compiler-mode.txt').exists(),'compiler not reset')
    for name,filename,folder in (('mapper','StartupCatalog.py',t),('meta','StartupMetadata.py',t/'metadata')):
        record=load(folder/(name+'.json'))
        raw=(t/'held'/filename).read_bytes()
        check(record['script']==hashlib.sha256(raw).hexdigest(),'retired script')
        if name=='mapper':check(script(script_settings(raw))==raw,'mapper reproducibility')
        obj[name]=record
    check(obj['meta']==load(t/'metadata/meta-after.json'),'meta files')
    before=load(ROOT/'verification/reuseLocal/comparison.json')
    check(obj['plugins']==before['plugins'] and obj['vfs']==before['vfs'],'base plugin or vfs changed')
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'input')
    for r in runs[1:]:
        check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'mod metadata')
    obj['compatibility']=compatibility(t,runs)
    s=stats(runs[2:])
    store(out/'comparison.json',obj)
    store(out/'drives.json',report(t))
    store(out/'effect.json',s)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:
        d=args.path
        prior.catalog(d.parent,d.name,prior.CACHE)
        print(prior.activity(d,full_after_audit=True,local=True)['links'])
        print(run_proof(d)['selection'],'data us',other_components(d)['data']['us'])
