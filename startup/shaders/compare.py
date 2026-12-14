"""Compare the cached shader outputs against a recompilation and real launches."""
from pathlib import Path
from statistics import mean, median
import json
import re
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from batch.report import (LABELS, PROJECTS, verify_run, read, digest, expect, kid_diff,
                          difference, variant_comparison, skse_names)
from perf.compare import discovery
from early import analyze, get_events, stamp

TRIAL=ROOT/'.local/shaderTrial'
OUT=ROOT/'verification/shaders'
DLL='SkyrimStartupShaders.dll'
CS='DD62E5F6E18E1749B684D1D6BABF79B047E5616E80B7E70470E57AC47FCF24C2'


def client(text,pid,mode):
    start=re.findall(r'CSSTART1 (\d+) (true|false) (\d+)',text)
    end=re.findall(r'CSEND1 (.+)',text)
    expect(len(start)==len(end)==1 and int(start[0][0])==pid,'Different process or missing shader metrics')
    fields=end[0].split()
    saved,output=fields[-2:]
    keys='calls bypass hits compiled added failed compared different deps_changed total_us compile_us'.split()
    s=dict(zip(keys,map(int,fields[:-2]),strict=True))
    expect(all(v>=0 for v in s.values()) and s['calls']>0 and
           s['compiled']+s['hits']==s['calls'] and not any(s[k] for k in
           ('bypass','failed','different','deps_changed')) and s['compile_us']<=s['total_us'] and
           re.fullmatch('[0-9A-F]{64}',output),'Incomplete or differing shader result')
    n=int(start[0][2])
    expect(mode in ('fill','check','fast') and (start[0][1]=='true')==(mode=='check') and
           saved==('true' if mode=='fill' else 'false'),'Unexpected mode or write')
    if mode=='check':
        expect(n>0 and s['compared']==s['compiled']==s['calls'] and not s['added'],'Audit not exhaustive')
    elif mode=='fill':
        expect(n==0 and s['added']==s['compiled']>0 and not s['compared'],'Missing first-build entries')
    else:
        expect(n>0 and s['hits']==s['calls'] and not s['compiled'] and not s['added'] and
               not s['compared'],'Uncached request on repeat')
    return dict(s,entries=n,signature=output)


def run(d,expected_dll):
    row,mapping,spells=verify_run(d,True)
    mode=d.name.rstrip('0123456789')
    m=row['session']
    active=mode!='base'
    expect(m['cs']==CS and m['prof']=='absent' and m['shaders']==(expected_dll if active else 'absent')
           and m['shader_audit']==(mode=='check'),'Unexpected startup mode')
    names=skse_names(read(d/'skse64.log'),True)
    expect(names.count(DLL)==int(active) and names.count('CommunityShaders.dll')==1,'Wrong shader DLLs')
    row['other_skse']=digest(json.dumps([n for n in names if n!=DLL]).encode())
    row['discovery']=discovery(read(d/'OpenAnimationReplacer.log'))
    events,_=get_events(d,analyze(d))
    end=stamp(read(d/'CommunityShaders.log'),'Calling original Init3D',events['game'])
    expect(events['pbr']<=end<=events['input'],'Inconsistent graphics markers')
    row['seconds']['cs_init']=round((end-events['pbr']).total_seconds(),6)
    row['seconds']['d3d_to_input']=round((events['input']-events['d3d']).total_seconds(),6)
    row['seconds']['pre_d3d']=round((events['d3d']-events['game']).total_seconds(),6)
    path=d/'SkyrimStartupShaders.log'
    if active:
        row['shaders']=client(read(path),m['game_pid'],mode)
    else:
        expect(not path.exists(),'Unexpected cache client')
    return row,mapping,spells


ORDER=(*LABELS,'base3','fast3')
PAIRS=((0,1),(3,2),(4,5))


def summarize(values):
    expect(len(values)==len(ORDER),'Incomplete trials')
    a,b=zip(*[(values[i],values[j]) for i,j in PAIRS])
    return dict(discovery=round(mean(a),6),shaders=round(mean(b),6),
                saved=round(mean(a)-mean(b),6),
                median_discovery=median(a),median_shaders=median(b),
                pairs=[round(x-y,6) for x,y in zip(a,b)])


def compare():
    build=digest((TRIAL/'testedshaders.dll').read_bytes())
    expect(build==digest((TRIAL/'seedshaders.dll').read_bytes()),'Rebuilt shader client')
    first=run(TRIAL/'fill2',build)[0]
    check=run(TRIAL/'check1',build)[0]
    suite=json.loads(read(OUT.parent/'perf/package.json'))['suite']
    cache=digest((TRIAL/'first.bin').read_bytes())
    expect(cache==digest((TRIAL/'returned.bin').read_bytes()),'Cache changed during comparison')
    runs,maps,spells=zip(*(run(TRIAL/n,build) for n in ORDER))
    dates=[r['session']['game'] for r in (first,check,*runs)]
    expect(len(set(dates))==len(ORDER)+2 and sorted(dates)==dates,'Trial order or duplication')
    for r in (first,check,*runs):
        m=r['session']
        expect(all(m[k]==v for k,v in suite.items()),'Different Discovery suite')
        for k in ('oar_ini','audit','sky_dll','modlist','plugins_idle','profile','mo2','compass_ini','cs','loadaccel_ini'):
            expect(m[k]==runs[0]['session'][k],'Changed '+k)
        for k in ('other_skse','scanned','kid_rows','spells','no_absorb','ini_signature','existing_oar_errors'):
            expect(r[k]==runs[0][k],'Different '+k)
        if 'shaders' in r:
            cs=r['shaders']
            expect(cs['signature']==first['shaders']['signature'] and cs['calls']==first['shaders']['calls'],
                   'Shader key or output sequence difference')
            if r is not first:
                expect(cs['entries']==first['shaders']['added'],'Cache size mismatch')
        for k in ('directories','files','roots','fingerprint'):
            expect(r['discovery'][k]==first['discovery'][k],'Different animation paths')
        for project in PROJECTS:
            for k,v in r['animations'][project].items():
                if k!='fingerprint':
                    expect(v==runs[0]['animations'][project][k],'Project change '+project+' '+k)
    expect(runs[2]['hud']['snapshot']['visible'] and runs[2]['devbench']['save']['playerLoaded'],
           'Missing save validation')
    inv=json.loads(read(OUT.parent/'io/spell_inventory.json'))
    for r,table in zip(runs,spells):
        changes=difference(spells[0],table)
        impact=variant_comparison(spells[0],table,inv)
        expect(not any((changes['flags'],changes['keywords'],impact['absorption_effect_changes'],
                        impact['other_changed_spells'])),'Effects changed outside known variants')
        r.update(changed=changes,impact=impact)
    diffs=kid_diff(maps)
    expect(all((x['group'],x['keyword'])==('Armor','HighHeel') for x in diffs),'Unexpected KID changes')
    prior=json.loads(read(OUT.parent/'joint/comparison.json'))
    expect({r['kid_totals'] for r in runs}<={r['kid_totals'] for r in prior['runs']},'Unknown KID totals')
    stats={}
    for k in runs[0]['seconds']:
        stats[k]=summarize([x['seconds'][k] for x in runs])
    # Retain all runs. Report load imbalance for each adjacent pair without
    # discarding an observation or treating a threshold as a correction.
    for i,j in PAIRS:
        runs[j]['cpu_delta_pp']={k:round(runs[j]['cpu'][k]['mean_busy']-runs[i]['cpu'][k]['mean_busy'],2)
                                 for k in ('pre_launch','mo_to_game','game_to_data','data_to_menu')}
    return dict(seconds=stats, kid_diff=diffs, runs=list(runs), fill=first, check=check,
                private_cache_digest=cache)


if __name__=='__main__':
    data=compare()
    (OUT/'comparison.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for k in ('mo_to_menu','game_to_data','d3d_to_input','cs_init'):
        print(k,data['seconds'][k])
