"""Extract the OAR and SKSE subphases, including each distinct default project."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import median

from profile_start import read, event, required, analyze


def stages(trial):
    result = analyze(trial)
    stamps = {key:datetime.fromisoformat(s) for key,s in result['timestamps'].items()}
    def timestamp(line):
        return event(stamps['game'],line)
    fcl = read(trial/'FasterCellLookup.log')
    for field, label in [('post','kPostLoad'), ('postpost','kPostPostLoad')]:
        stamps[field] = timestamp(required(r'^.*Phase: '+label+r'\s+@.*',fcl)[0])
    projects = {}
    before_menu = []
    for line in read(trial/'OpenAnimationReplacer.log').splitlines():
        if not re.search(r'Time spent creating |Filtered out \d+ duplicate animations|'
                         r'(?:Parsing|Updating animations in submods|Total): [0-9]+ms',line):
            continue
        if stamps['data'] <= timestamp(line) <= stamps['menu']:
            before_menu.append(line)
    current = None
    filtered = None
    for line in before_menu:
        match = re.search(r'Filtered out (\d+) duplicate animations in project (\S+)',line)
        if match:
            filtered = (match[2],int(match[1]))
        if 'Time spent creating replacer mods:' in line:
            current = 'mods'
            projects[current] = {}
        elif 'Time spent creating replacement animations for ' in line:
            if not filtered or filtered[0] in projects:
                raise ValueError('Unexpected OAR project sequence')
            current = filtered[0]
            projects[current] = dict(filtered=filtered[1])
            filtered = None
        duration = re.search(r'(Parsing|Updating animations in submods|Total): (\d+)ms',line)
        if duration:
            if not current:
                raise ValueError('Missing OAR header')
            key = {'Parsing':'parse','Updating animations in submods':'update','Total':'total'}[duration[1]]
            projects[current][key] = int(duration[2])/1000
            if key == 'total':
                current = None
    if set(projects) != {'mods','DefaultMale','DefaultFemale'}:
        raise ValueError('Expected two separate project graphs on this profile')
    total = sum(p['total'] for p in projects.values())
    if abs(total-result['seconds']['oar_reported_sum'])>0.0001:
        raise ValueError('Total mismatch')
    def span(a,b):
        seconds = (stamps[b]-stamps[a]).total_seconds()
        if seconds<0:
            raise ValueError('Inconsistent SKSE phases')
        return round(seconds,3)
    phases = {(a+'_to_'+b):span(a,b) for a,b in [
        ('game','skse_fcl'), ('skse_fcl','post'), ('post','postpost'), ('postpost','input'),
        ('input','data'), ('data','kid_begin'), ('kid_begin','kid_end'), ('kid_end','sky_end'),
        ('sky_end','menu')]}
    if abs(sum(phases.values())-result['seconds']['game_to_menu'])>0.006:
        raise ValueError('Missing stage')
    return dict(label=trial.name, mode=result['kid_mode'], phases=phases, oar=projects,
                oar_total=round(total,3), sky_spell=result['seconds']['sky_spell_in_total'])


def describe(trials):
    rows = [stages(trial) for trial in trials]
    rows = [r for r in rows if r['mode']!='audit']
    def dist(values):
        return dict(min=min(values), median=round(median(values),4), max=max(values))
    fields = {k:dist([r['phases'][k] for r in rows]) for k in rows[0]['phases']}
    detail = {k:dist([r[k] for r in rows]) for k in ['oar_total','sky_spell']}
    detail.update({k:dist([r['oar'][k]['total'] for r in rows]) for k in rows[0]['oar']})
    return dict(n=len(rows), phases=fields, detail=detail, runs=rows)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trials',type=Path,nargs='+')
    cli.add_argument('--output',type=Path,required=True)
    args = cli.parse_args()
    report = describe(args.trials)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(report['phases'],report['detail'])
