"""Replay a stock MO2 baseline and trials from the exact locally tested ZIP."""
from datetime import datetime
from pathlib import Path
import hashlib
import json
import re
import sys

from startup.mo2native.compare_refresh import counters, RESULTS
from startup.suite import package_suite as pkg
from startup.suite.compare_phase3 import discovery, pixels
from startup.suite.package_nexus import BUILDS, PIPELINE, ORDERED
from startup.usvfsOptional2p.audit import audit
from startup.usvfsOptional2p.compare import (
    BASE, FIELDS, KID, OAR, LOGS, launcher_times, FCL, archive, delivery_bounds, distribution, features, groups,
    kid_input_order, kid_precedence, lifecycle, load, log, observe_run, outcome, require,
    verify_kid, vfs_log, validate_install, EVIDENCE, VERSION as OPT_VERSION)


def verify_ordered_index(index,high):
    # Only accept counters demonstrated by the full native audit for this DLL.
    # Distribution rows, precedence, input order and payload are checked separately.
    reference = {499:(28405192,853169),503:(28405196,853173)}
    require(high in reference, 'Unknown KID distribution or index')
    candidates,accepted = reference[high]
    require(index==dict(items=91436,candidates=candidates,total=271716103,accepted=accepted,
                        missed=0,fallback=0,disable=0), 'Unknown KID distribution or index')


def trial(root, tag, expected, reference):
    folder = root/('opt2p1'+tag)
    p = folder/'B1'
    ref = root/'opt2p1A3/B1'
    session = load(p/'session.json')
    pid = session['game_pid']
    deploy = load(p/'deployment.json')
    option = tag.startswith('B')
    refresh = tag in ('B10','B11','B13','B14','B16','B17','B18','B19','B20','B21')
    if option:
        validate_install(folder,EVIDENCE/'revision1')
    require(deploy['stock_usvfs'] is (not option) and deploy['stock_rootbuilder'] and deploy['payload']==expected
            and (folder/'install.json').exists()==option and (folder/'launcher').exists()==refresh
            and deploy['providers']==load(ref/'deployment.json')['providers'], 'Deployment drift')
    require(all(pkg.digest((folder/'staging'/n).read_bytes())==h for n,h in expected.items()),
            'Staging mismatch')
    row = lifecycle(folder,tag,expected)
    require(row['restoration']==reference['restoration'] and row['world']==reference['world'],
            'Stock snapshot or Save120 drift')
    if refresh:
        ids = load(RESULTS/('refresh-marker.json' if tag=='B10' else 'refresh-always.json'))
        launcher_folder = folder/'launcher'
        initial = load(launcher_folder/'initial.json')
        installed = load(launcher_folder/'B1-done.json')
        restored = load(launcher_folder/'restore-done.json')
        require(initial['original']==restored['done'] and
                initial['original']['sha']==ids['stock_sha256']==installed['prior'] and
                initial['trial']==installed['done']['sha']==restored['prior']==ids['built_sha256'],
                'Launcher identity or restoration mismatch')
        raw = (folder/'held'/hashlib.sha256(b'logs/mo_interface.log').hexdigest()).read_text('utf8')
        row['refresh'] = counters(raw,True)
    vfs_log((p/'usvfs.log').read_bytes(),session['mo_pid'],pid,option,OPT_VERSION)
    names = LOGS+(FCL,'ActiveStartupSuite.Loader')
    _, hashes = archive(p,datetime.fromisoformat(session['game']).timestamp(),names)
    require(hashes==load(p/'hashes.json') and
            load(folder/'optional-before.json')==load(folder/'optional-after.json'), 'Archive drift')
    text = log(p,'ActiveStartupSuite')
    require(f'SUITE_INIT1 disabled=0 pid={pid} modules=19 ini_audit=0 extended=1' in text
            and 'callback_failed' not in text and 'QUERY_RESULT audit=false failed=false' in text
            and 'FCL_DONE skipped=1 polls=1 joined=1 disable=0' in text
            and 'OAR_SCAN audit=false restored=true failed=false' in text
            and 'OAR_DONE disable=0' in text and not re.search(r'different=[1-9]',text),
            'Suite lifecycle or mismatch')
    # Reopening a save increments OAR project counts. Match the stock two-load run.
    oar_ref = root/'opt2p1A7/B1' if tag=='B19' else ref
    require(groups(log(p,OAR))==groups(log(oar_ref,OAR)) and
            outcome(log(p,FCL))['coverage']==outcome(log(ref,FCL))['coverage'] and
            'Cached 9809 cells from 1926 mods. Raw records 134529' in log(p,'Modex'),
            'OAR, FCL or Modex output changed')
    projects = r'OAR_RESULT names=(\d+) lists=(\d+) rows=(\d+)'
    require(sorted(re.findall(projects,text))==sorted(re.findall(projects,log(ref,'ActiveStartupSuite')))
            and text.count('OAR_RESULT ')==2 and 'QUERY_END disable=0' in text
            and text.count('OAR_ORDER ')==2 and 'OAR_BATCH projects=2 ' in text
            and not re.search('OAR_ORDER .*fallback=true', text), 'OAR assembly or KID teardown')
    loader = log(p,'ActiveStartupSuite.Loader')
    f = features(loader)
    require('IAT slot restored to VCRUNTIME140!__RTDynamicCast' in loader and
            '[warn]' not in loader, 'Loader cleanup or warning')
    line, = re.findall(r'GRAPHICS_END (.*)',text)
    stats = {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
    require(stats['queued']==stats['compiled']>0 and not any(stats[k] for k in
            ('failed','fallback','mutations')) and stats['loads']>stats['hits']>0, 'Graphics probe')
    row.update(graphics=stats, pixels=pixels(text,'fast'),
               discovery=discovery([s.split('] ')[-1] for s in text.splitlines()],'fast'),
               loader={k:v for k,v in f.items() if k!='summaries'})
    return row


def compare(path, tags, root=Path('.local')):
    body = path.read_bytes()
    version, = [v for v in BUILDS if path.name==pkg.archive_name(body,v)]
    files = pkg.read_archive(body)
    pkg.check_manifest(files,version)
    require(pkg.digest(files[pkg.DLL_ENTRY])==BUILDS[version] and
            files[pkg.INI_ENTRY]==(pkg.SUITE/'NexusTrial.ini').read_bytes(), 'Wrong build')
    expected = {Path(k).name:pkg.digest(files[k]) for k in (pkg.DLL_ENTRY,pkg.INI_ENTRY)}
    ref = root/'opt2p1A3'
    base = observe_run(ref,'A3',factorial=True)
    listeners = list(delivery_bounds(ref/'B1'))
    runs = {}
    for tag in ('A3',*tags):
        folder = root/('opt2p1'+tag)
        p = folder/'B1'
        if tag=='A3':
            row = base
        elif tag=='A6':
            row = observe_run(folder,tag,factorial=True)
            require(row['world']==base['world'] and row['restoration']==base['restoration'],
                    'Control drift')
        else:
            row = trial(root,tag,expected,base)
            if version==PIPELINE:
                data = log(p,'ActiveStartupSuite.Loader')
                events = re.findall(r'Pipeline1 (prefetch=postpost|input|complete files=\d+)',data)
                require(events.count('prefetch=postpost')==events.count('input')==1
                        and len(events)==3 and events[0]=='prefetch=postpost'
                        and any(re.fullmatch('complete files=[1-9][0-9]*',e) for e in events),
                        'Prefetch event drift')
                row['loader']['pipeline'] = events
        launcher = launcher_times(folder,dict(row,vfs={'version':OPT_VERSION if tag.startswith('B') else BASE}))
        require(load(p/'bgload-launch.json')['within_two_cores'], 'CPU gate')
        bounds = delivery_bounds(p)
        require(list(bounds)==listeners, 'Dispatch sequence changed')
        text = log(p,KID)
        counts = distribution(text)
        require(kid_input_order(text)==kid_input_order(log(ref/'B1',KID)) and
                counts.total()==5786,'KID input or distribution')
        matches = [i for i in (1,2) if counts==distribution(log(root/f'suiteQueryRef{i}/B1',KID))]
        line, = re.findall(r'KID_DONE (.*)',log(p,'ActiveStartupSuite'))
        index = {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
        require(matches and not any(index[k] for k in ('missed','fallback','disable')), 'KID output drift')
        high, = [n for key,n,total in counts if key.startswith('HighHeel [') and total==24607]
        gate = 'pass'
        try:
            if version==ORDERED and tag not in ('A3','A6'):
                verify_ordered_index(index,high)
            else:
                verify_kid(dict(index=index,kid_matches=matches),counts)
        except ValueError as error:
            if str(error)!='Unknown KID distribution or index':
                raise
            gate = 'FAIL: '+str(error)
        suite = log(p,'ActiveStartupSuite')
        def values(key):
            line, = re.findall(r'\] '+key+' (.*)',suite)
            return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
        wait = values('InitWait1')
        schedule = values('Schedule1')
        require(wait['errors']==schedule['error']==0 and schedule['done']==1 and
                wait['calls']==wait['timeout']+wait['input'], 'Wait or worker drift')
        keep = FIELDS+('refresh','background_cores','commit_gib','graphics','loader','pixels','discovery')
        targets = ('PGLite',OAR,'Modex',KID,'wheeler','SkyPatcher','skee64','ActiveStartupSuite')
        runs[tag] = dict(**{k:row[k] for k in keep if k in row},
                         launcher=launcher, wait=wait, schedule=schedule, dispatch_ms={k:bounds[k+'.dll'] for k in targets},
                         kid_index=index, high_heel=high, kid_gate=gate,
                         precedence=kid_precedence(text,high),remaining=audit(folder)['remaining'])
    return dict(archive=path.name,sha256=pkg.digest(body),payload=expected,runs=runs)


if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1]),sys.argv[2:]),indent=2))
