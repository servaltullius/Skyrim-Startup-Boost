"""Offline verification for matched main-thread directory listings."""
from pathlib import Path
import argparse
import json
import re
import sys
from statistics import median

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from early import analyze, get_events, expect, read

GROUPS=('meshes','textures','sound','interface','music','other')
COLUMNS=('directories dots wildcard initialSingle entries singles sources sourceReads '
         'sourceOpens queries returns overflows failures buildNs snapshotNs regularOpenNs '
         'gatherNs regularNs virtualNs sourceOpenNs sourceReadNs queryNs primes primedFiles '
         'namesHash metadataHash').split()


def parse(text,pid,tid,*,modes=(0,1,2,3)):
    expect(text.count('DIR1\t')==1,'Missing or duplicate scan')
    rows=text.split('DIR1\t')[1].splitlines()
    game,thread,mode=map(int,rows[0].split('\t'))
    expect((game,thread)==(pid,tid) and mode in modes,'Wrong process, thread or mode')
    expect(len(rows)>=8 and rows[7]=='ENDDIR','Incomplete data')
    result={}
    for key,row in zip(GROUPS,rows[1:7],strict=True):
        tag,*fields=row.split('\t')
        expect(tag=='SCAN' and len(fields)==len(COLUMNS),'Wrong schema')
        g=dict(zip(COLUMNS,map(int,fields)))
        expect(min(g.values())>=0 and max(g['dots'],g['initialSingle'],g['wildcard'])<=g['directories']
               and g['primes']<=g['sources'] and g['primedFiles']<=g['entries'],'Inconsistent counters')
        expect(mode or not g['primes'],'Baseline was modified')
        result[key]=g
    return mode,result


def totals(groups):
    # Top-level resource trees only. Other includes shaders and overlays.
    return {k:sum(groups[g][k] for g in GROUPS[:-1]) for k in COLUMNS[:-2]}


def timings(a):
    return {k[:-2]+'_ms':round(v/1e6,4) for k,v in
            dict(a,listingNs=a['buildNs']+a['queryNs']).items() if k.endswith('Ns')}


def single(path):
    rec=analyze(path)
    meta=rec['session']
    timeline,threads=get_events(path,rec)
    menu=json.loads(read(path/'menu.json'))
    expect(menu['main'] and 'Main Menu' in menu['menus'] and menu['messageBoxOpen'] is False and
           'Loading Menu' not in menu['menus'] and menu['pid']==meta['game_pid'],'Menu not ready')
    expect(re.search(r'plugin SkyrimLoadTrace\.dll .*loaded correctly',read(path/'skse64.log')),
           'Missing scan plugin')
    mode,groups=parse(read(path/'SkyrimLoadTrace.log'),meta['game_pid'],int(threads['main']))
    a=totals(groups)
    expect(groups['meshes']['directories'] and a['returns'] and not a['failures']
           and not a['overflows'],'Missing listings, truncation or scan error')
    expect(meta['usvfs'].endswith('-scan'+str(mode)),'Unexpected build')
    vfs=read(path/'usvfs.log')
    for process in ('mo_pid','game_pid'):
        expect(f"usvfs dll {meta['usvfs']} initialized in process {meta[process]}" in vfs,
               'USVFS version not verified for '+process)
    if 'save' in rec['devbench']:
        hud=json.loads(read(path/'hud.json'))
        values=hud['values']
        expect(hud['pid']==meta['game_pid'] and values['ok'] and
               all(x['ok'] and not x['truncated'] for x in values['results']) and
               [x['value'] for x in values['results'][:3]]==['Compass','QuestItemList',True],
               'HUD verification failed')
    heel=re.findall(r'\bHighHeel .*?added to (\d+/\d+)',read(path/'po3_KeywordItemDistributor.log'))
    keys='profile mo2 modlist plugins plugins_idle kid compass compass_ini crc trace'.split()
    return dict(config={k:meta[k] for k in keys},label=meta['label'],mode=mode,
                usvfs_hash=meta['usvfs_hash'],groups=groups,total=a,ms=timings(a),
                kid_highheel=heel,game_to_data_mean_cpu=rec['system_cpu']['game_to_data']['mean_busy'],
                pre_d3d=round((timeline['d3d']-timeline['postpost']).total_seconds(),6),
                mo_to_menu=rec['seconds']['mo_to_menu'],save='save' in rec['devbench'])



def compare(records):
    expect(len(records)>=2 and records[0]['mode']==0,'Baseline required')
    expect(len({r['label'] for r in records})==len(records),'Duplicate trial')
    checks=('directories','dots','wildcard','initialSingle','entries','sources','queries',
            'returns','overflows','failures','namesHash','metadataHash')
    baseline=records[0]
    builds={}
    for x in records:
        expect(x['config']==baseline['config'],'Different active profile or runtime')
        expect(builds.setdefault(x['mode'],x['usvfs_hash'])==x['usvfs_hash'],'Changed build')
        for g in GROUPS[:-1]:
            for k in checks:
                expect(x['groups'][g][k]==baseline['groups'][g][k],
                       f"{x['label']} changed {g} {k}")
        expect(x['total']['sourceOpens']+x['total']['primes']==baseline['total']['sourceOpens'],
               'Skipped source count mismatch')
    expect(len(builds)==len(set(builds.values()))>1,'Missing variant')
    means={}
    for k in builds:
        runs=[r for r in records if r['mode']==k]
        means[k]={key:round(median(r['ms'][key] for r in runs),4)
                  for key in baseline['ms']}
        for key in ('pre_d3d','mo_to_menu'):
            means[k][key]=round(median(r[key] for r in runs),5)
        means[k]['n']=len(runs)
    return {'runs':records,'medians':means,'compared':checks,'trees':GROUPS[:-1]}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dirs',nargs='+',type=Path)
    cli.add_argument('--output',type=Path)
    args=cli.parse_args()
    reports=[single(d) for d in args.dirs]
    data=reports[0] if len(reports)==1 else compare(reports)
    text=json.dumps(data,indent=2,ensure_ascii=False)+'\n'
    if args.output:
        args.output.write_text(text,encoding='utf-8')
    else:
        print(text)

