"""Verify the OAR / spell ABBA series against the installed profile, without editing it."""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from joint.compare import (read, analyze, check_plugins, expect, digest, ini_compare, measured,
                           single, kid_diff, kid_map, seconds, skse_names)
from spell_check import normalize, parse_snapshot, difference, variant_comparison, NO_ABSORB

TRIAL = ROOT/'.local/batchTrial'
OUT = ROOT/'verification/batch'
LABELS = ['base1', 'fast1', 'fast2', 'base2']
PROJECTS = ('DefaultMale','DefaultFemale')


def animation(log, active):
    found = {}
    for row in log.splitlines():
        if 'OARB1 ' not in row:
            continue
        mode, project, *numbers = row.split('OARB1 ',1)[1].split()
        if project not in PROJECTS:
            continue
        expect(project not in found and mode == str(active).lower(), 'Wrong OAR mode or duplicate')
        fields = 'original registered replacements queue submods fingerprint lookups visits batches'.split()
        stats = dict(zip(fields, map(int,numbers),strict=True))
        expect(stats['registered'] >= stats['original'] > 0 and stats['replacements'] > 0 and
               stats['submods'] > 0 and stats['queue'] > 0, 'Incomplete project')
        if active:
            expect(stats['lookups'] > 0 and stats['visits'] > stats['batches'] > 0, 'Index inactive')
        else:
            expect(not any(stats[x] for x in ('visits','batches','lookups')), 'Baseline changed')
        hits = re.findall(r'Filtered out (\d+) duplicate animations in project '+project+r'\b',log)
        expect(len(hits)==1,'Missing duplicate count')
        stats['duplicates'] = int(hits[0])
        found[project] = stats
    expect(set(found)==set(PROJECTS), 'Missing default behavior project')
    return found


def check_projects(runs, audit=None):
    for project in PROJECTS:
        for key in 'original registered replacements queue submods fingerprint duplicates'.split():
            values = [r['animations'][project][key] for r in runs]
            if len(set(values))==1:
                continue
            # Cross-process identity cannot substitute for a same-input comparison.
            # Record rather than discard the differing signatures. Accept them only
            # if independent reference runs differ too and a shadow check passed.
            if key=='fingerprint' and audit is not None and len(values)==4 and values[0]!=values[-1]:
                expect(audit[project]['passed'], 'Unverified OAR output')
                continue
            raise ValueError('Changed '+project+' '+key)


def get_run(d):
    expect(d.name in LABELS+['shadow1'], 'Unexpected session')
    return verify_run(d, d.name.startswith(('fast', 'shadow')))


def verify_run(d, fast):
    """Validate a trial against either original or accelerated batch settings."""
    record = analyze(d)
    meta = record['session']
    expect(d.name==meta['label'], 'Unexpected session')
    check_plugins(meta,d.parent)
    expect(meta['reference'] is (not fast) and record['kid_mode']=='index', 'Mode mismatch')
    skse = read(d/'skse64.log')
    names = skse_names(skse,True)
    for name in ('SkyrimSpellAudit.dll','OpenAnimationReplacer.dll','SkyPatcher.dll'):
        expect(names.count(name)==1, 'Missing plugin '+name)
    def errors(log):
        return sorted(re.findall(r'\[(?:E|C)\] (.+)', read(log/'OpenAnimationReplacer.log')))
    existing_errors = errors(ROOT/'.local/jointTrial/suite2')
    expect(errors(d)==existing_errors,'OAR errors changed from installed 3.0.2')
    anim = animation(read(d/'OpenAnimationReplacer.log'),fast)
    cfg = json.loads(read(OUT.parent/'io/package.json'))
    expect(meta['sar']==cfg['trial_sha256' if fast else 'original_sha256'],'Unexpected spell INI')
    expect(len(re.findall(r'Processing config file .*\\spell\\+SpellAbsorptionRework\\SpellAbsorptionRework\.ini',
                          read(d/'SkyPatcher.log'),re.I))==1, 'Missing spell rules')
    kid = read(d/'po3_KeywordItemDistributor.log')
    spells = normalize(parse_snapshot(read(d/'SkyrimSpellAudit.log')),kid)
    expect(record['groups']['Spell']['records']==len(spells),'Wrong spell count')
    scan = single(d)
    ini = ini_compare.summary(d)[1]
    before = json.loads(read(OUT.parent/'joint/comparison.json'))['runs'][1]
    for key in ('kid','compass','trace','usvfs_hash','modlist','plugins_idle','profile','compass_ini','mo2'):
        expect(meta[key]==before['session'][key], 'Changed suite field '+key)
    expect(ini['fingerprint']==before['ini']['fingerprint'] and ini['skipped']==before['ini']['skipped'],
           'INI results changed')
    expect(scan['mode']==3 and scan['total']['primes']>0,'USVFS extension inactive')
    hud = measured(d)['hud']
    s = record['seconds']
    s['oar_and_spell'] = round(s['oar_reported_sum']+s['sky_spell_in_total'],6)
    return (dict(session=meta, seconds=s, animations=anim, existing_oar_errors=len(existing_errors), skse=digest(json.dumps(names).encode()),
                 spells=len(spells), no_absorb=sum(bool(v[0]&NO_ABSORB) for v in spells.values()),
                 ini_signature=ini['fingerprint'], scanned=scan['total']['directories'],
                 hud=hud, devbench=record['devbench'], cpu=record['system_cpu'],
                 kid_totals=record['kid_totals_sha256'], kid_rows=record['kid_rows']),
            kid_map(kid), spells)


def shadow_counts(log, measured):
    results={}
    for line in log.splitlines():
        if 'OARA1 ' not in line:
            continue
        name,*fields=line.split('OARA1 ',1)[1].split()
        if name not in PROJECTS:
            continue
        expect(name not in results, 'Repeated shadow comparison')
        keys='queries wrong_index lists rows passes wrong_order wrong_flags input_hash'.split()
        row=dict(zip(keys,map(int,fields),strict=True))
        original=measured[name]
        expect(row['queries']==original['lookups']>0 and row['passes']>=row['lists']>0
               and row['rows']>=original['replacements']>0, 'Incomplete comparison')
        expect(not any(row[k] for k in ('wrong_index','wrong_order','wrong_flags')), 'OAR mismatch')
        results[name]=dict(row,passed=True)
    expect(set(results)==set(PROJECTS),'Missing shadow audit')
    return results


def compare(folders):
    runs, maps, spells = zip(*(get_run(d) for d in folders))
    expect([x['session']['label'] for x in runs]==LABELS and
           len({x['session']['game'] for x in runs})==4, 'Expected four distinct ABBA sessions')
    for key in ('oar','oar_ini','audit','sky_dll'):
        expect(len({r['session'][key] for r in runs})==1,'Unexpected change '+key)
    for key in ('skse','scanned','kid_rows','spells','no_absorb'):
        expect(len({r[key] for r in runs})==1, 'Different '+key)
    shadow_dir=folders[0].parent/'shadow1'
    shadow,_,_=get_run(shadow_dir)
    for key in ('reference','sar','sky_dll','oar_ini','audit','trace','usvfs_hash'):
        expect(shadow['session'][key]==runs[1]['session'][key],'Different shadow '+key)
    expect(shadow['session']['oar']!=runs[1]['session']['oar'], 'Missing shadow build')
    checks=shadow_counts(read(shadow_dir/'OpenAnimationReplacer.log'),shadow['animations'])
    for project in PROJECTS:
        for k in ('lookups','visits','batches','queue','registered','original','duplicates','submods','replacements'):
            expect(all(shadow['animations'][project][k]==r['animations'][project][k] for r in runs[1:3]),
                   'Different shadow workload '+project+' '+k)
    check_projects(runs,checks)
    expect(runs[2]['hud']['snapshot']['visible'] and runs[2]['devbench']['save']['playerLoaded'],
           'Missing save HUD evidence')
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
    expect({r['kid_totals'] for r in runs}<={r['kid_totals'] for r in prior['runs']}, 'Unknown totals')
    metrics = ('mo_to_menu','mo_to_game','game_to_input','input_to_data','game_to_data','data_to_menu',
               'game_to_menu','oar_reported_sum','sky_total','sky_spell_in_total','oar_and_spell')
    stats={}
    for k in metrics:
        vals=seconds([x['seconds'][k] for x in runs])
        stats[k] = dict(reference=vals.pop('stock'), fast=vals.pop('suite'), **vals)
    return dict(seconds=stats, kid_diff=changes, runs=list(runs), shadow=checks,
                shadow_dll=shadow['session']['oar'],
                different_reference_signatures=[p for p in PROJECTS if
                    runs[0]['animations'][p]['fingerprint']!=runs[3]['animations'][p]['fingerprint']])


if __name__=='__main__':
    result=compare([TRIAL/n for n in LABELS])
    (OUT/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result['seconds'])
