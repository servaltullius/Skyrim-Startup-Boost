"""Check USVFS source-identical A/B runs. Reject any alternate outside the predefined sequence."""
from pathlib import Path
from datetime import datetime
import argparse
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'startup'), str(ROOT/'startup/trace'), str(ROOT)]
from branches.verify import load, check, read, prior, other_components, values, diff
from branches.verify import analyze, same_errors, store, report, compatibility
from compiler.whole import verify as binary_check

ORDER = ('whole','whole','reference','reference','reference','whole','whole','reference','reference','whole')
CACHE = ['CACHE'] * 4 + ['LOAD'] * 6
PIN = {'reference':'D05F3310A4D25332B00F45106C4AC6E82EE161970E4FBF3590E88A56980C016B',
       'whole':'D2891A91E557FC58CEF6AF636A81806630F437B968C9AA0AC81972C15AF32644'}
NAME = 'usvfs_x64.dll'


def selection(t, tag):
    j = int(tag[1:])-1
    check(0 <= j < len(ORDER) and tag == 'B'+str(j+1), 'invalid tag')
    plan = load(t/'comparison/plan.json')
    choice = load(t/f'selected-{tag}.json')
    check(choice['label'] == tag and choice['type'] == ORDER[j], 'wrong build order')
    for kind, sha in PIN.items():
        check(plan[kind]['sha'] == sha, 'wrong build in plan')
    check(plan['reference'] == load(t/'before.json')['B'][NAME], 'reference changed')
    check(choice['current'] == plan[ORDER[j]], 'selected file changed')
    session = load(t/tag/'session.json')
    check(session['usvfs_hash'] == PIN[ORDER[j]], 'wrong game assembly')
    check(datetime.fromisoformat(choice['utc']) < datetime.fromisoformat(session['mo']), 'late selection')
    text = read(t/tag/'usvfs.log')
    branch = values(text, session['game_pid'], 2 if j else 1)
    return dict(fast=int(ORDER[j] == 'whole'), kind=ORDER[j], sha256=PIN[ORDER[j]], branch=branch)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True,cache_order=CACHE,catalog_series=ORDER)
    r['pool'] = other_components(d)
    r['whole'] = selection(d.parent,d.name)


def stats(rows):
    check([r['whole']['kind'] for r in rows]==list(ORDER[4:]), 'wrong comparison')
    def compare(f):
        return diff(*[[round(f(r),6) for r in rows if r['whole']['kind']==v] for v in ('reference','whole')])
    out = {k:compare(lambda r:r['seconds'][k]) for k in
           ('mo_to_game','game_to_input','input_to_data','data_to_menu','mo_to_ready','dispatch_elapsed','dispatch_cpu','mapping')}
    out['game_to_ready'] = compare(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input'] = compare(lambda r:r['seconds']['data_to_menu']+r['seconds']['input_to_data'])
    return out


def verify(t,out):
    binary_check()
    tags = ['B'+str(x+1) for x in range(len(ORDER))]
    modules = ['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(parents=True,exist_ok=True)
    picks = {tag:selection(t,tag)['sha256'] for tag in tags}
    analyze(t,out,tags,'whole',inspect,modules,expected_modes=[int(k=='whole') for k in ORDER],vfs_by_tag=picks)
    doc = load(out/'comparison.json')
    old = load(ROOT/'verification/physicalBranches/comparison.json')
    check(old['plugins']==doc['plugins'] and old['vfs']==doc['vfs'], 'baseline drift')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'), 'metadata')
    check(load(t/'selected-B11.json')['current']==load(t/'before.json')['B'][NAME], 'not restored to reference')
    rows = doc['runs']
    check([r['mapper']['mode'] for r in rows]==CACHE, 'catalog states')
    doc['compatibility'] = compatibility(t,rows)
    doc['pg_errors'] = same_errors(t,tags)
    doc['preparation'] = tags[:4]
    doc['comparison'] = tags[4:]
    doc['vfs_by_tag'] = picks
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0], 'interaction')
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'], 'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'], 'metadata changed')
    s = stats(rows[4:])
    store(out/'effect.json',s)
    for k,v in s.items(): print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.out:
        verify(a.folder,a.out)
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,CACHE,catalog_series=ORDER)
        prior.activity(d,full_after_audit=True,local=True)
        other_components(d)
        print(selection(d.parent,d.name))
