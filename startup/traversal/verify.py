"""Compare switched startup scans in one binary, including returned item digests."""
from pathlib import Path
import re
import sys
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.traversal.compare import (check,read,load,check_one,save_json,extract,
                                       brief,check_runs,verify_restore,diff)
from combo.full import delivery
from combo.disk_report import report as disk_report
from scan.summary import GROUPS

TRIAL=ROOT/'.local/reviewScanTrial'
OUT=ROOT/'verification/scanplus'


def watcher(log,pid,tid,enabled):
    matches=re.findall(r'\bSTARTUPWATCH1 ([^\r\n]+)',log)
    check(len(matches)==1,'missing or duplicate watcher')
    process,thread,attempts,hits,signals,uncertain=map(int,matches[0].split())
    check((process,thread)==(pid,tid),'watch PID/TID mismatch')
    check(0<=hits<=attempts and signals in (0,1) and uncertain in (0,1),'invalid watch aggregate')
    if not enabled:
        check(not any((attempts,hits,signals,uncertain)),'unexpected activation')
    return dict(attempts=attempts,hits=hits,signals=signals,uncertain=uncertain)


def validated(d,enabled):
    b=extract(d,19 if enabled else 17)
    meta=load(d/'arrival.json')
    tid=int(re.search(r'\bDIR1\t\d+\t(\d+)',read(d/'SkyrimLoadTrace.log'))[1])
    b['watch']=watcher(read(d/'usvfs.log'),meta['pid'],tid,enabled)
    check(enabled or not b['assets']['primes'],'baseline priming')
    ref=load(ROOT/'verification/traversal/counter.json')['runs'][0]['observations']
    delta=diff(ref['folders'],b['folders'])
    if d.name in ('B5','B6'):
        # A test save between B4 and B5 closes SimpleImeMenu. Corroborate the
        # single metadata change with the separate, post-restoration probe.
        proof=load(ROOT/'verification/metadata/counter.json')
        prev=ref['folders']['interface']['metadataHash']
        current=proof['measurement']['measurements']['folders']['interface']['metadataHash']
        check(delta['interface']=={'metadataHash':[prev,current]},'additional interface differences')
        for signature,session in [(prev,'pixelsTrial/B4'),(current,'reviewScanTrial/B4')]:
            evidence=proof['digests'][str(signature)]['evidence']
            check(len(evidence)==1 and evidence[0]['event']==session and abs(evidence[0]['offset_ms'])<1,
                  'wrong metadata event')
        check(not any(delta[k] for k in GROUPS[:-1] if k!='interface'),'changed post-save assets')
        b['interface_change']=delta['interface']
    else:
        check(not any(delta[k] for k in GROUPS[:-1]),'changed asset order or metadata '+str(delta))
    b['other_changes']=delta['other']
    row=check_one(d.parent,d.name,'fast')
    row['timing']=b
    row['seconds']['listing']=b['timings']['listing_ms']/1000
    return row


def pair_summary(rows):
    check(len(rows)==4,'requires ABBA measurements')
    r={}
    for k in ('mo_to_game','game_to_input','postpost_to_d3d','listing',
              'input_to_data','data_to_menu','mo_to_menu','mo_to_ready'):
        off_a,on_a,on_b,off_b=(row['seconds'][k] for row in rows)
        r[k]=dict(before=mean((off_a,off_b)),after=mean((on_a,on_b)),
                  pairs=[off_a-on_a,off_b-on_b],saved=mean((off_a-on_a,off_b-on_b)))
    return r


def report(t):
    files=load(t/'before.json')
    rows=[]
    for tag,on in zip(('B1','B2','B3','B4','B5','B6'),(True,False,True,True,False,True),strict=True):
        d=t/tag
        row=validated(d,on)
        check(load(d/'launch.json')['usvfs_hash']==files['B']['usvfs_x64.dll']['sha'],'binary drift')
        b=row['timing']
        if on:
            check(b['watch']['hits']>0 and b['assets']['primes']>0,'no optimization exercised')
        rows.append(row)
    check_runs(rows,load(ROOT/'verification/pixels/comparison.json')['runs'][3])
    check('navigation' in rows[3] and 'save' in rows[3],'missing live check')
    return dict(runs=rows,comparison=pair_summary(rows[1:5]),
                matched=pair_summary([rows[1],rows[2],rows[5],rows[4]]),
                matched_pair_labels=[['B2','B3'],['B5','B6']],restoration=verify_restore(t),
                plugins=files['plugins'],vfs={k:v['sha'] for k,v in files['B'].items()})


if __name__=='__main__':
    if len(sys.argv)>1:
        for tag in sys.argv[1:]:
            r=validated(TRIAL/tag,tag not in ('B2','B5'))
            b=r['timing']
            print(tag,b['watch'],{k:b['assets'][k] for k in ('sourceOpens','primes','primedFiles')},
                  *(round(r['seconds'][k],5) for k in ('listing','postpost_to_d3d','mo_to_ready')))
    else:
        r=report(TRIAL)
        save_json(OUT/'comparison.json',r)
        save_json(OUT/'dispatch.json',dict(runs=[delivery(TRIAL/row['label']) for row in r['runs']]))
        save_json(OUT/'drives.json',disk_report(TRIAL))
        print(r['comparison'])
