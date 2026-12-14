"""Collect only validation outcomes for two MO2 failures. Keep native reports local."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, sys
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from combo.compare import check,load,read
from startup.resourcework.direct import clients, features, previous
from records.verify import dual, store

OUT=ROOT/'verification/fullResourceIncident'
TRIAL=ROOT/'.local/fullResourceTrial'
FOLDER=TRIAL/'B5/incident'


def scope(targets):
    ids={}
    for name,report in targets.items():
        issues=report['incidents']
        if name in ('neighborTrial','fullResourceTrial'):
            check(len(issues)==1, 'incident count')
            item=issues[0]
            check(item['app']=='ModOrganizer.exe' and item['event']==1000 and
                  item['module']=='ntdll.dll' and item['code']=='c0000374', 'native fault')
            ids[name]=item
        else:
            check(not issues, 'other observed fault')
    return ids


def forensic(information,run):
    mark=load(run/'launch.json')
    pid=mark['mo_pid']
    check(information['tag']==mark['label']==run.name and pid==information['id'],'identity')
    capture=FOLDER/('offline'+str(pid))
    diag=load(capture/('ModOrganizer.exe.'+str(pid)+'_SkyrimDiagSummary.json'))
    check(diag['pid']==pid and diag['exception']['code']==0xc0000374 and
          diag['analysis']['target_image']=='ModOrganizer.exe' and
          not diag['analysis_inputs']['allow_online_symbols'] and
          not diag['symbolization']['online_symbol_source_used'] and
          diag['exception']['thread_id']==diag['callstack']['thread_id'],'local analysis')
    check(diag['dump_identity']['sha256']==read(capture/'source.sha256').strip().lower(),'dump origin')
    chain=diag['callstack']['frames']
    check(any('RtlFreeHeap' in line for line in chain),'observed deallocation')
    return dict(launch=mark['mo'], elapsed=information['seconds'], target='ModOrganizer.exe',
                version=mark['mo2'], vfs=mark['usvfs_hash'], before_game=not (run/'session.json').exists(),
                exception='0xc0000374', online=False, thread=diag['exception']['thread_id'],
                settings=any('QSettings::contains' in text for text in chain))


def main():
    health=load(OUT/'health.json')
    records=scope(health)
    now=records['fullResourceTrial']
    event=ElementTree.parse(FOLDER/('Event-'+str(now['number'])+'.xml'))
    props={n.attrib['Name']:n.text for n in event.findall('.//{*}Data')}
    check(int(props['ProcessId'],16)==now['id'] and now['code']==props['ExceptionCode']
          and props['AppName']==now['app'],'event origin')
    for name,item in load(FOLDER/'files.json').items():
        file=FOLDER/name
        check(file.parent==FOLDER and file.stat().st_size==item['bytes'] and
              hashlib.sha256(file.read_bytes()).hexdigest().upper()==item['sha'],'capture integrity')
    prior=ROOT/'.local/neighborTrial/B1'
    old=forensic(records['neighborTrial'],prior)
    recent=forensic(now,TRIAL/'B5')
    check(old['vfs']!=recent['vfs'] and not old['before_game'] and recent['before_game'],'separate incidents')
    mo=read(FOLDER/'mo_interface.log')
    check('not saving lists during directory update'in mo and '[RootBuilder]' not in mo and
          not (TRIAL/'B5/connected.json').exists() and not (TRIAL/'B5/result.json').exists(),'unexpected later progress')
    prior_log=read(prior/'mo_interface.log').splitlines()
    last=next(x for x in reversed(prior_log) if 'Clear complete!' in x)
    delta=(datetime.fromisoformat(records['neighborTrial']['time'])-
           datetime.fromisoformat(last[1:24]).replace(tzinfo=timezone.utc)).total_seconds()
    check(delta>0,'previous cleanup did not precede failure')
    old['after_cleanup_s']=round(delta,6)
    phases=[json.loads(l)for l in read(TRIAL/'metadata/state'/('mo-'+str(now['id'])+'.jsonl')).splitlines()]
    check(len(phases)==1 and phases[0]['event']=='init' and phases[0]['active'],'startup metadata log')
    times={}
    for tag in ('A1','B1','B2','B3','B4','A2'):
        d=TRIAL/tag
        if tag.startswith('A'):
            seconds=previous.direct.validate_one(TRIAL,tag,pages=True)['ready']
        else:
            features(d)
            seconds=dual(TRIAL,tag,previous.direct.MODS)['seconds']['mo_to_ready']
        clients(d)
        times[tag]=seconds
    verified=load(TRIAL/'verified.json')
    check(verified['lease_released'] and verified['rootbuilder'] and not verified['running'] and
          verified['control']==load(TRIAL/'before.json')['control'] and
          load(TRIAL/'metadata/meta.json')==load(TRIAL/'metadata/meta-after.json'),'restore')
    count=load(TRIAL/'total-count.json')
    check(count['only_counter'] and count['delta']==health['fullResourceTrial']['sessions'],'automatic count')
    report=dict(eligible=False, completed=times, missing='B5', previous=old, current=recent,
                restoration={k:v for k,v in verified.items() if k!='control'}, counter=count['delta'])
    store(OUT/'incident.json',report)
    print(times,old['settings'],recent['settings'],old['after_cleanup_s'])


if __name__=='__main__':
    main()
