"""Reconstruct the original-vs-index runs from the private session folders."""
from pathlib import Path
import re,sys,json
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from combo.boost import combined_run,check_runs
from combo.compare import read,load
from pixels.verify import inspect
from resolve.verify import counters
def dual(t,tag,diagnostics=(),*,audit_shaders=False,forms_mode="fast",expected_vfs=None):
 d=t/tag
 m=load(d/'arrival.json')
 r=combined_run(t,tag,filling=tag=='B1',audit_shaders=audit_shaders,modules=('SkyrimStartupForms.dll','SkyrimStartupPixels.dll',*diagnostics),
                expected_vfs=expected_vfs)
 r['resolver']=counters(read(d/'SkyrimStartupForms.log'),m['pid'],m['tid'],forms_mode,'save' in r)
 r['pixels']=inspect(read(d/'SkyrimStartupPixels.log'),m['pid'],m['tid'],'fast','save' in r)
 return r
def detail(t,tags,diagnostics=(),*,forms_off=(),vfs_by_tag=None):
 if vfs_by_tag is not None and (set(vfs_by_tag)!=set(tags) or not all(vfs_by_tag.values())):
  raise ValueError('incomplete VFS selections')
 runs=[dual(t,tag,diagnostics,forms_mode='off' if tag in forms_off else 'fast',
            expected_vfs=vfs_by_tag[tag] if vfs_by_tag is not None else None) for tag in tags]
 from shaders.review import reference_for
 ref=load(root/'verification/pixels/comparison.json')['runs'][3]
 check_runs(runs,reference_for(t,runs,ref))
 for tag,r in zip(tags,runs):
  print(tag,r['seconds']['mo_to_menu'],r['seconds']['mo_to_ready'],r['kid']['order']['totals']['HighHeel'])
 return runs

def fields(text,label,required=True):
    matches=re.findall(r"(?m)^.*\] "+re.escape(label)+r" ([^\r\n]+)$",text)
    if not matches and not required:
        return None
    if len(matches)!=1:
        raise ValueError((label,len(matches)))
    result={}
    for field in matches[0].split():
        k,v=field.split("=",1)
        if k in result:
            raise ValueError(field)
        result[k]=v if k in ('map','sequence') else int(v)
    return result


def record(d, require_exact=True):
    log=read(d/'Modex.log')
    values=fields(log,'CellScan1')
    stat=fields(log,'CellStats1')
    worker=fields(log,'CellWorker1',False)
    detail=fields(log,'CellDetail1',False)
    check(values['opened']==sum(stat[k] for k in ('ok','absent','stream','size','changed','mapping','parse','layout')), 'unaccounted file')
    check(stat['ok']==values['used']+values['errors']+values['checked'],'invalid outcome')
    check(values['compared']<=values['records'],'invalid total')
    check(values['matches']<=values['compared'],'invalid count')
    if require_exact:
        check(not values['errors'] and values['compared']==values['matches'],'record mismatch')
        check(worker and worker['indexed']>=stat['ok'] and worker['observed']==worker['indexed']+worker['skipped'],'invalid background scan')
        check(values['used']>0 if values['fast'] else values['used']==0,'wrong mode')
        check(stat['ok']==values['opened'],'fallback file')
        if not values['fast']:
            check(values['compared']==values['records'],'incomplete audit')
    summary=re.search(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)',log)
    registered=re.search(r'Successfully registered data from (\d+) mods.',log)
    native=re.search(r'Registered (\d+) Papyrus native functions',log)
    check(summary and registered and native and 'No errors or warnings detected.' in log and 'Modex API Ready.' in log, 'Modex incomplete')
    return dict(scan=values,stats=stat,background=worker,detail=detail,results=[*map(int,summary.groups()),int(registered[1]),int(native[1])])

from statistics import mean
from combo.compare import check
from combo.full import verify_restore,delivery


def compare_record(a,b):
    check(a['results']==b['results'],'summary mismatch')
    for k in ('opened','records','named','sequence','map'):
        check(a['scan'][k]==b['scan'][k],f'cell digest mismatch {k}')


def store(p, data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n',encoding='utf8',newline='\n')


def report():
    t=root/'.local/prefetchTrial'
    out=root/'verification/prescan'
    earlier={}
    for name,where in (('recordsTrial','records'),('sequenceTrial','sequence')):
        folder=root/'.local'/name
        row=dual(folder,'B1')
        data=record(folder/'B1',False)
        check(not data['scan']['used'] and data['scan']['errors'] and not data['scan']['fast'],'mismatch not retained')
        earlier[name]=data
        store(root/'verification'/where/'comparison.json',dict(run=row,record=data,restoration=verify_restore(folder)))
    tags=('B1','B2','B3','B4')
    runs=detail(t,tags)
    trace=[]
    base=earlier['recordsTrial']
    compare_record(base,earlier['sequenceTrial'])
    for tag,run in zip(tags,runs):
        info=record(t/tag)
        compare_record(base,info)
        check(info['scan']['fast']==int(tag in ('B2','B4')),'trial order')
        stats=delivery(t/tag)
        listener=next(x for x in stats['rows'] if x['plugin']=='Modex.dll')
        run['records']=info
        run['modex_ms']=listener['observed_ms']
        trace.append(stats)
    check('navigation' in runs[-1],'missing input')
    before=load(t/'before.json')
    pairs={k:dict(audit=runs[2][k], fast_mean=mean(runs[i][k] for i in (1,3))) for k in ['modex_ms']}
    for k in ('mo_to_menu','mo_to_ready','data_to_menu','input_to_data'):
        pairs[k]=dict(audit=runs[2]['seconds'][k],fast_mean=mean(runs[i]['seconds'][k] for i in (1,3)))
    print(pairs)
    store(out/'comparison.json',dict(runs=runs,summary=pairs,restoration=verify_restore(t),
          plugins=before['plugins'],vfs={k:v['sha'] for k,v in before['B'].items()}))
    store(out/'dispatch.json',trace)


if __name__=='__main__':
    report()
