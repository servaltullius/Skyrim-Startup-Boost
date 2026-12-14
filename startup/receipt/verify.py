"""Verify the source, full audit and rotation on subsequent fresh launches."""
from pathlib import Path
import sys,argparse,hashlib,re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from ordered.verify import (collect as ordered,check,analyze,prior,load,read,store,report,
    same_errors,segment,STAGES,diff,compatibility,digest,ORDER)
from records.verify import fields,record,compare_record

IMAGE='773841B1A9E9923739250E03D35A738F4E5F41F01D9B59615B2C19CC68E8F927'
MOD='Modex.dll'
REFERENCE=ROOT/'verification/ordered/comparison.json'
STEADY=(0,1,1,1,1,1,1,1)
MODE=(1,2,0,2,2,0,0,2)


def identities(doc):
    ref=load(REFERENCE)
    image=ROOT/'.local/mxBook117b/optimized'/MOD
    check(digest(image)==load(image.with_name('image.json'))['sha256']==IMAGE,'trial build')
    check(doc['plugins']==dict(ref['plugins'],**{MOD:IMAGE}) and
          IMAGE!=ref['plugins'][MOD] and doc['vfs']==ref['vfs'],'other module changed')


def parse_log(raw):
    records=re.findall(r'(?m)\] CellReceipt1 ([a-f0-9 ]+)\r?$',raw)
    check(len(records)==1 and raw.count('] CellReceipt1 ')==1,'comparison record missing')
    row=records[0]
    body,seal=row.rsplit(' ',1)
    check(hashlib.sha256(body.encode('ascii')).hexdigest()==seal,'comparison integrity')
    scope,age,seq,result,*data=body.split(' ')
    check(len(scope)==64 and int(scope,16)!=0 and len(data)%2==0 and len(data)<=256,'scope')
    slots={}
    for n,key in zip(data[::2],data[1::2]):
        check((int(n)>max(slots,default=0))and int(n)<=128 and len(key)==64 and int(key,16)!=0,'slot')
        slots[int(n)]=key
    check(int(age)<=16 and all(0<=int(x)<2**64 for x in (seq,result)),'receipt range')
    return dict(scope=scope,age=int(age),sequence=f'{int(seq):016x}',map=f'{int(result):016x}',
                samples=hashlib.sha256((' '.join(data)).encode('ascii')).hexdigest(),large=len(slots))


def receipt(path,r,i,*,modes=MODE,seeded=False):
    raw=read(path/'Modex.log')
    values=fields(raw,'CellProof1')
    cert=parse_log(raw)
    n=r['scan']
    pid=load(path/'session.json')['game_pid']
    check(0<=i<len(modes) and (values['mode'],values['pid'])==(modes[i],pid),'mode or process')
    check((values['matching'],values['full'],values['published'],values['age'],cert['age'])==
          (int(i>0 or seeded),int(i==0),1,i,i),'reuse scope')
    check(n['sequence']==cert['sequence'] and n['map']==cert['map'] and not n['errors'] and
          not values['changed'] and not values['mismatch'],'output digest')
    check(values['entries']==n['opened']==r['stats']['ok'] and
          0<values['bound_bytes']<=r['background']['bytes'] and values['read_us']>0,'input coverage')
    check(n['fast']==int(i>0) and n['checked']==(n['opened'] if i==0 else (n['opened']+63)//64)
          and n['checked']+n['used']==n['opened'],'file coverage')
    check(n['compared']==n['matches']>0 and (i or n['records']==n['compared']),'full verification')
    check(values['inspected_us']==r['stats']['vanilla_us'] and
          0<=values['heavy_us']<=values['inspected_us'],'elapsed crosscheck')
    check(values['large']==cert['large']>0 and values['reuse']==values['extra']<=values['large']
          and (values['reuse']>0)==(modes[i]==2 and not values['full']),'missing or duplicate substitution')
    ref=load(REFERENCE)['runs'][0]['records']
    compare_record(ref,r)
    if i>0:
        check(n['compared']+values['saved_cells']==ref['scan']['compared']+values['fresh_cells'],'coverage delta')
        check(all((v>0)==(modes[i]==2)for v in (values['saved_cells'],values['fresh_cells'])),'rotation')
    if i:
        last=parse_log(read(path.parent/('B'+str(i))/'Modex.log'))
        check(last['age']+1==cert['age'] and all(last[k]==cert[k]for k in ('scope','samples','sequence','map')),
              'session chain')
    return dict(**values,certificate=cert,fast=int(values['mode']==2))


def single(d,rec=None):
    j=int(d.name[1:])-1
    x=ordered(d,order=STEADY)
    return dict(**x,proof=receipt(d,rec or record(d),j))


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(single(d,r['records']))


def effect(rows):
    check([r['proof']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['proof']['fast']==m]for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k])for k in ('mo_to_ready','dispatch_elapsed','dispatch_cpu','mapping')}
    for phase in STAGES:
        out['time_'+phase]=group(lambda r:r['timeline'][phase])
    for k in ('inspected_us','heavy_us','candidate_us','read_us','prepare_us'):
        out[k[:-3]]=group(lambda r:r['proof'][k]/1e6)
    out['file_scan']=group(lambda r:r['records']['stats']['elapsed_us']/1e6)
    out['modex']=group(lambda r:r['listeners_ms'][MOD]/1000)
    out['others']=group(lambda r:r['timeline']['listeners']-r['listeners_ms'][MOD]/1000)
    return out


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=['B'+str(i+1)for i in range(8)]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'proof',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    identities(doc)
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode']for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache')
    check(len({r['shared']['stamp']for r in rows})==len({r['proof']['bound_bytes']for r in rows})==1,'corpus')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          all('save' in rows[-1][k]for k in ('pages','strings')),'save')
    for r,e in zip(rows,load(out/'dispatch.json'),strict=True):r['timeline']=segment(r,e)
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'metadata readback')
    delta=effect(rows[2:])
    store(out/'effect.json',delta)
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    for k,v in delta.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.out:verify(args.trial,args.out)
    else:
        d=args.trial
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        print(single(d)['proof'])
