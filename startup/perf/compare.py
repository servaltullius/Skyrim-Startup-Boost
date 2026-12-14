"""Validate full-suite runs, ordered discovery roots, and end-to-end startup."""
import json
import re
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from batch.report import (LABELS, PROJECTS, verify_run, read, digest, expect, kid_diff, seconds,
                          difference, variant_comparison)
from perf.analyze import TRIAL, OUT


def discovery(log, audit=False):
    expect('OARDfallback' not in log,'Fallback occurred')
    rows = re.findall(r'OARD1 (.+)',log)
    expect(len(rows)==1, 'Missing or repeated discovery')
    parsed = dict(zip(('directories','files','roots','elapsed_ms','wait_ms','fingerprint'),
                      map(int,rows[0].split()),strict=True))
    expect(min(parsed.values())>=0 and parsed['directories']>=parsed['roots']>0,
           'Invalid discovery')
    check = re.findall(r'OARDcheck (.+)', log)
    expect(len(check)==int(audit), 'Audit mode mismatch')
    if audit:
        roots,errors,duration=map(int,check[0].split())
        expect(roots==parsed['roots'] and not errors,'Incorrect discovery sequence')
        parsed.update(original_ms=duration, mismatches=errors)
    return parsed


def verify(d, expected):
    row, keywords, spells = verify_run(d,True)
    meta = row['session']
    expect(meta['prof']=='absent' and meta['oar']==expected,'Different trial build')
    log=read(d/'OpenAnimationReplacer.log')
    if d.name.startswith('base'):
        expect('OARD1 ' not in log and 'OARDcheck ' not in log,'Unexpected discovery in control')
    else:
        row['discovery']=discovery(log,d.name=='check1')
    row['seconds']['oar_parse']=int(re.findall(r'\bParsing: (\d+)ms',log)[0])/1000
    row['seconds']['oar_initial']=int(re.findall(r'\bTotal: (\d+)ms',log)[0])/1000
    return row,keywords,spells


def compare():
    suite=json.loads(read(OUT.parent/'batch/package.json'))['suite']
    old=suite['oar']
    check=digest((TRIAL/'finishedDiscoveryCheck.dll').read_bytes())
    new=digest((TRIAL/'finishedDiscovery.dll').read_bytes())
    expect(len({old,check,new})==3, 'Non-distinct builds')
    shadow,_,_=verify(TRIAL/'check1',check)
    runs, maps, spells = zip(*(verify(TRIAL/n, new if n.startswith('fast') else old) for n in LABELS))
    expect(len({r['session']['game'] for r in runs})==4,'Repeated session')
    expect([r['session']['game'] for r in runs]==sorted(r['session']['game'] for r in runs),
           'Wrong trial order')
    for r in (*runs,shadow):
        for k,v in suite.items():
            if k!='oar':
                expect(r['session'][k]==v,'Changed batch component '+k)
        for k in ('oar_ini','audit','sky_dll','modlist','plugins_idle','profile','mo2','compass_ini'):
            expect(r['session'][k]==runs[0]['session'][k],'Different runtime '+k)
        for k in ('skse','scanned','kid_rows','spells','no_absorb','ini_signature','existing_oar_errors'):
            expect(r[k]==runs[0][k], 'Workload changed '+k)
        for project in PROJECTS:
            for k,v in r['animations'][project].items():
                # Submod pointer order and the derived project signature vary across processes.
                if k!='fingerprint':
                    expect(v==runs[0]['animations'][project][k], 'Project change '+project+' '+k)
        if 'discovery' in r:
            for k in ('directories','files','roots','fingerprint'):
                expect(r['discovery'][k]==shadow['discovery'][k],'Different tree '+k)
    expect(runs[2]['hud']['snapshot']['visible'] and runs[2]['devbench']['save']['playerLoaded'],
           'Missing save validation')
    inventory=json.loads(read(OUT.parent/'io/spell_inventory.json'))
    for rec, current in zip(runs, spells):
        delta = difference(spells[0],current)
        detail = variant_comparison(spells[0],current,inventory)
        expect(not any((delta['flags'],delta['keywords'],detail['absorption_effect_changes'],
                        detail['other_changed_spells'])),'Spell mismatch outside known variants')
        rec.update(changed=delta, impact=detail)
    changes=kid_diff(maps)
    expect(all((x['group'],x['keyword'])==('Armor','HighHeel') for x in changes),'KID changes')
    prior=json.loads(read(OUT.parent/'joint/comparison.json'))
    expect({r['kid_totals'] for r in runs}<={r['kid_totals'] for r in prior['runs']}, 'Unexpected KID totals')
    stats={}
    for k in runs[0]['seconds']:
        values=seconds([x['seconds'][k] for x in runs])
        stats[k]=dict(batch=values.pop('stock'), discovery=values.pop('suite'), **values)
    return dict(seconds=stats, kid_diff=changes, runs=list(runs), shadow=shadow['discovery'],
                shadow_dll=check, project_fingerprints={p:[r['animations'][p]['fingerprint'] for r in runs]
                                                        for p in PROJECTS})


if __name__=='__main__':
    result=compare()
    (OUT/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result['seconds']['mo_to_menu'])
    print(result['seconds']['oar_parse'])

