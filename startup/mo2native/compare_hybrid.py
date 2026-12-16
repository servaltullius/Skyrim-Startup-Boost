"""Private performance replay. Keep personal builds separate from release gates."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from startup.mo2native.compare_refresh import RESULTS, counters
from startup.mo2native.hybrid_inputs import VFS, inputs, digest
from startup.usvfsOptional2p.audit import audit
from startup.usvfsOptional2p.compare import (
    FCL, FIELDS, FSSAL, KID, LOGS, OAR, archive, delivery_bounds, distribution,
    features, graphics_metrics, groups, kid_input_order, kid_precedence, lifecycle, load, log,
    observe_run, outcome, require, verify_kid)
from startup.earlyviews.verify import parse as early
from startup.ahead.verify import classify
from startup.receipt.verify import parse_log, fields
from startup.recycle.verify import parse as pool
from startup.patterns.verify import output, validate
from startup.ordered.verify import P, row

BULK = 'SkyrimStartupBulk'
TARGETS = ('PGLite', OAR, 'Modex', KID, 'wheeler', 'skee64', 'SkyPatcher')


def proof(text, pid, prior):
    scan = fields(text, 'CellScan1')
    proof = fields(text, 'CellProof1')
    cert = parse_log(text)
    warm = int(prior is not None)
    age = prior['age']+1 if warm else 0
    require(proof['pid']==pid and proof['mode']==2 and proof['published']==1 and
            proof['full']==1-warm and proof['matching']==scan['fast']==warm and
            proof['age']==cert['age']==age and proof['reuse']==proof['extra']==warm and
            not (proof['changed'] or proof['mismatch'] or scan['errors']), 'Modex mode')
    require(scan['sequence']==cert['sequence'] and scan['map']==cert['map'] and
            proof['entries']==scan['opened']==scan['used']+scan['checked']==4262 and
            scan['checked']==(67 if warm else 4262) and scan['matches']==scan['compared']>0
            and scan['records']==195011 and (warm or scan['records']==scan['compared']),
            'Modex coverage')
    if warm:
        require(cert==dict(prior,age=age), 'Modex receipt chain')
    return dict(checked=scan['checked'], used=scan['used'], compared=scan['compared'],
                reused=proof['reuse'], age=cert['age'], sequence=cert['sequence'], map=cert['map'])


def pglite(p, pid, *, original_path=None, thread=None):
    import win32crypt
    raw = win32crypt.CryptUnprotectData((p/'logs/PGLite.log.dpapi').read_bytes(),
                                       None,None,None,0)[1]
    meta = load(p/'logs.json')['PGLite.log']
    require(meta['current'] and digest(raw)==meta['sha256'], 'PGLite log')
    text = raw.decode('utf8').replace('\r\n','\n')
    original = (original_path or p.parent/'backup/PGLite.log').read_bytes()
    baseline = load(p.parent.parent/'opt2p1C11/B1/logs.json')['PGLite.log']
    require(digest(original)==baseline['sha256'] and output(text)==output(original.decode('utf8')),
            'PGLite output or errors changed')
    tid = thread if thread is not None else load(p/'arrival.json')['tid']
    order = row(text,'OrderP2',P)
    require(order['pid']==pid and order['ordered']==order['prepared']==order['fast']==1
            and not (order['different'] or order['audit']) and order['count']==93865
            and order['claimed']==order['skipped'], 'Mesh ordering')
    batch = validate(fields(text,'PatternBatch1'),2,order['count'],pid,tid)
    for label in ('pgData','pgFace'):
        pool(text,pid,tid if label=='pgData' else None,2,label)
    return dict(items=batch['items'], reused=batch['reused'], checked=batch['checked'],
                mismatch=batch['mismatch'], signature=batch['signature'], errors=text.count('[error]'))


def animations(text, baseline):
    observed, ref = groups(text), groups(baseline)
    # ahead/oar.py suppresses variant warnings while reading speculatively.
    missing = ref['warnings']-observed['warnings']
    require(observed==dict(ref,warnings=ref['warnings']-missing) and
            all(s.startswith('skipping ') and s.endswith('because a variants directory exists for this animation')
                for s in missing), 'OAR output changed')
    roots, = re.findall(r'\] OARD1 (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',text)
    dirs, files, count, scan, wait, order = map(int,roots)
    require('OARDfallback' not in text and (dirs, files, count, order)==
            (8012,105883,26,10184749577879901993), 'OAR traversal')
    ahead = classify(text,2)
    traces = [fields(s,'OART1') for s in text.splitlines() if '] OART1 ' in s]
    require(len(traces)>=2 and all(t['fast']==1 and not t['mismatches'] and
            not t['fallback'] and t['audited']>0 for t in traces) and
            sorted(re.findall(r'OARB1 true (\w+)',text))==['DefaultFemale','DefaultMale'],
            'OAR sort or batch')
    return dict(scan_ms=scan, wait_ms=wait, dirs=dirs, files=files, used=ahead['used'], checked=ahead['checks'], different=ahead['different'],
                failed=ahead['failed'], suppressed=missing.total(), projects=observed['projects'].total())


def personal(folder, tag, files, ref):
    p = folder/'B1'
    payload = {k:v for k,v in files.items() if k not in VFS}
    deploy = load(p/'deployment.json')
    require(deploy['payload']==payload and deploy['stock_rootbuilder'] and not deploy['stock_usvfs']
            and all(digest((folder/'staging'/k).read_bytes())==v for k,v in payload.items())
            and {k:v['sha256'] for k,v in load(folder/'install.json').items()}==
            {k:files[k] for k in VFS}, 'Hybrid deployment')
    run = lifecycle(folder,tag,payload)
    session = load(p/'session.json')
    pid = session['game_pid']
    vfs = (p/'usvfs.log').read_text('utf8',errors='replace')
    for process in (pid,session['mo_pid']):
        require(f'usvfs dll 0.5.7.2 initialized in process {process}\n' in vfs,'VFS identity')
    require(f'inithooks in process {pid} successful' in vfs and
            all('SkyrimDiag_write_probe_' in s and s.endswith('0xc000000f')
                for s in vfs.splitlines() if 'failed' in s.lower()), 'VFS error')
    names = (FSSAL,'AsyncShaderStartup','SkyrimStartupPixels',BULK)
    _, hashes = archive(p,datetime.fromisoformat(session['game']).timestamp(),LOGS+(FCL,)+names)
    require(hashes==load(p/'hashes.json'), 'Log archive')
    for key in ('optional',*names[1:],'Modex',OAR,'PGLite'):
        require(load(folder/(key+'-before.json'))==load(folder/(key+'-after.json')), 'Log restore '+key)
    graphics_metrics(log(p,names[1]),log(p,names[2]),pid)
    suite = log(p,'ActiveStartupSuite')
    require(f'SUITE_INIT1 disabled=0 pid={pid} modules=14 ini_audit=0 extended=1' in suite
            and 'OAR_PROJECTS' not in suite and 'OAR_BATCH_START' not in suite
            and 'callback_failed' not in suite and 'QUERY_RESULT audit=false failed=false' in suite
            and 'FCL_DONE skipped=1 polls=1 joined=1 disable=0' in suite, 'Suite overlap or failure')
    require(outcome(log(p,FCL))['coverage']==outcome(log(ref,FCL))['coverage'] and
            f'BulkEnd1 pid={pid} mode=2 ok=1' in log(p,BULK), 'FCL or bulk')
    fs = log(p,FSSAL)
    info = features(fs)
    require('IAT slot restored to VCRUNTIME140!__RTDynamicCast' in fs and '[warn]' not in fs
            and re.search(r'SharedString1\] at kDataLoaded pid='+str(pid)+
                          r' mode=2 stopped=0 .*?verified=[1-9]\d* different=0 ',fs), 'FSSAL')
    mx = log(p,'Modex')
    require('Cached 9809 cells from 1926 mods. Raw records 134529' in mx, 'Modex output')
    prior = None if tag=='C12' else parse_log(log(folder.parent/'opt2p1C12/B1','Modex'))
    return run, dict(early=early(vfs,pid,2)['totals'],mapped=info['mapped'],
                     oar=animations(log(p,OAR),log(ref,OAR)), modex=proof(mx,pid,prior),
                     pglite=pglite(p,pid))

def compare(root, tags):
    ref = root/'opt2p1C11/B1'
    files = {k:digest(v) for k,v in inputs(ref.parent/'staging').items()}
    ids = load(RESULTS/'refresh-marker.json')
    base = observe_run(ref.parent,'C11',factorial=True,graphics=True)
    listeners = list(delivery_bounds(ref))
    runs = {}
    for tag in tags:
        folder = root/('opt2p1'+tag)
        p = folder/'B1'
        hybrid = tag in ('C12','C13','C14')
        if hybrid:
            run, extra = personal(folder,tag,files,ref)
        else:
            run = observe_run(folder,tag,factorial=True,graphics=True)
            extra = {}
        require(run['world']==base['world'] and load(p/'bgload-launch.json')['within_two_cores'],
                'World or CPU drift')
        trial = folder/'launcher'
        initial = load(trial/'initial.json')
        installed = load(trial/'B1-done.json')
        restored = load(trial/'restore-done.json')
        require(initial['original']==restored['done'] and
                initial['original']['sha']==ids['stock_sha256']==installed['prior'] and
                initial['trial']==installed['done']['sha']==restored['prior']==ids['built_sha256'],
                'Launcher identity or restoration mismatch')
        raw = (folder/'held'/hashlib.sha256(b'logs/mo_interface.log').hexdigest()).read_text('utf8')
        counts = distribution(log(p,KID))
        require(counts.total()==5786 and kid_input_order(log(p,KID))==kid_input_order(log(ref,KID)),
                'KID input or population changed')
        matches = [i for i in (1,2) if counts==distribution(log(root/f'suiteQueryRef{i}/B1',KID))]
        index = fields(log(p,'ActiveStartupSuite'),'KID_DONE')
        require(matches and not any(index[k] for k in ('missed','fallback','disable')),
                'KID distribution or fallback')
        high, = [n for key,n,total in counts if key.startswith('HighHeel [') and total==24607]
        try:
            verify_kid(dict(index=index,kid_matches=matches),counts)
            gate = 'pass'
        except ValueError as error:
            if str(error)!='Unknown KID distribution or index':
                raise
            gate = 'FAIL: '+str(error)
        suite = log(p,'ActiveStartupSuite')
        placement = fields(suite,'Placement1')
        marks = []
        for marker in ('SUITE_INIT1','FONTSTART1','Schedule0'):
            stamp, = re.findall(r'^\[([\d:.]+)\].*\] '+marker+r' ',suite,re.M)
            marks.append(datetime.strptime(stamp,'%H:%M:%S.%f'))
        startup = [round((b-a).total_seconds()%86400,3) for a,b in zip(marks,marks[1:])]
        require(sum(startup)<run['game_to_input'], 'Early marker order')
        require(placement['pid']==load(p/'session.json')['game_pid'] and
                placement['tid']==load(p/'arrival.json')['tid'] and
                placement['fast']==1 and placement['before']==placement['restored'] and
                not (placement['err'] or placement['workererr']), 'Data loader placement')
        bounds = delivery_bounds(p)
        require([k for k in bounds if k!=BULK+'.dll']==listeners and
                (BULK+'.dll' in bounds)==hybrid, 'Listener drift')
        runs[tag] = dict(**{k:run[k] for k in FIELDS}, **extra,
                         background_cores=run['background_cores'], high_heel=high, kid_index=index, kid_gate=gate,
                         precedence=kid_precedence(log(p,KID),high),
                         init_to_font=startup[0], font_to_schedule=startup[1],
                         loader_cpu=placement['loadercpu'], placement_us=placement['us'],
                         remaining=audit(folder)['remaining'], refresh=counters(raw,True),
                         dispatch_ms={n:bounds[n+'.dll'] for n in TARGETS})
    signatures = {r['pglite']['signature'] for r in runs.values() if 'pglite' in r}
    require(len(signatures)<=1, 'PGLite decision drift')
    return dict(files=files,runs=runs)


if __name__ == '__main__':
    print(json.dumps(compare(Path('.local'),('C11','C12','C13','C14','C15')),indent=2))
