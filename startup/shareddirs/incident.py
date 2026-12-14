"""Check the failed pilot without producing a launch time or publishing local stacks."""
import re,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import check,load,read
from combo.full import verify_restore
from records.verify import store
from stacks.plugin_symbols import identity,symbols,readable


def wait(r,tid):
    entry=r[str(tid)]
    nodes=entry['nodes']
    check(not entry['cycle'] and [x[:2] for x in nodes]==[[8,3],[6,6],[8,2]],'unexpected wait')
    check(nodes[0][2]==tid and nodes[-1][2]!=tid,'self wait')
    return nodes[-1][2]


def inspect(t,img):
    d=t/'B1'
    later=d/'late'
    launch,c,arrival,end=[load(d/(p+'.json')) for p in ('launch','connected','arrival','aborted')]
    check(end['pid']==c['pid']==arrival['pid'] and end['mo']==launch['mo_pid'] and
          c['started']==end['start'] and not arrival['closed'],'identity')
    check(not any((d/(k+'.json')).exists() for k in ('menu','session','result','save')),'completed')
    reader=arrival['tid']
    observed=[wait(load(later/('wait'+n+'.json')),reader) for n in ('','2','3')]
    check(len(set(observed))==1,'worker changed')
    worker=observed[0]
    plugin=identity(img)
    records=[]
    for n in ('','2','3','4','5'):
        rows={}
        for line in read(later/('diagnose'+n+'.txt')).splitlines():
            if line.isdigit():tid=int(line);rows[tid]=[]
            elif line.startswith(' SexLabUtil +'):rows[tid].append(int(line.split('+')[-1],16))
        records.append((rows[reader],rows[worker]))
    names=symbols(img,{k for row in records for items in row for k in items},formatter=readable)
    check(all(any('Library::Initialize' in names[k][0] for k in r) for r,_ in records),'loader changed')
    matching=sum(any('InitializeSceneSettings' in names[k][0] for k in s) and
                 any('YAML::' in names[k][0] for k in s) for _,s in records)
    check(matching>=3,'inconsistent task')
    game=(d/'SexLabUtil.log').read_bytes()
    check(game==(later/'SexLabUtil-before.log').read_bytes()==(later/'SexLabUtil-close.log').read_bytes(),'progress')
    check('kDataLoaded' in read(d/'FasterCellLookup.log') and 'Loading Menu is Closed' not in read(d/'zzzz_TypeMode.log'),'phase')
    check('Clear complete!' in read(d/'mo_interface.log'),'cleanup')
    reuse=load(t/'state'/('reuse-'+str(launch['mo_pid'])+'.json'))
    check(reuse['error']=='TypeError' and not reuse['used'] and reuse['code'] is None,'attempt')
    start,request,close,stop=map(datetime.fromisoformat,(c['started'],load(d/'exit-request.json')['time'],end['close'],end['time']))
    check(start<request<close<stop and (stop-close).total_seconds()>30,'exit sequence')
    back=verify_restore(t)
    check(back['run_counter_delta']==1 and load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'restoration')
    return dict(status='incomplete',trusted_inventory=False,stage='after_data_dispatch',
                started=c['started'],exit=end['time'],seconds_after_window_close=(stop-close).total_seconds(),
                worker_waits=len(observed),loader_stacks=len(records),yaml_stacks=matching,symbols=plugin,
                slr_lines=len(re.findall(rb'Finished parsing file .+\.slr\r?$',game,re.M)),
                yaml_lines=len(re.findall(rb'InitializeScenes: Finished parsing file .+\.yaml\r?$',game,re.M)),
                logs=len(list(d.glob('*.log'))),controls=back['restored']['controls_verified'],
                absent=back['restored']['test_files_absent'],images=back['images'],released=True)


if __name__=='__main__':
    t,img,out=map(Path,sys.argv[1:])
    doc=inspect(t,img)
    store(out,doc)
    print(doc)
