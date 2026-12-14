"""Compare complete file hash evidence with the initial rejected classifiers."""
from pathlib import Path
import sys
import re
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from ties.verify import analyze,ties
from records.verify import fields,compare_record,record,check,read,store,dual,load,verify_restore

def hashes(d,allow_prior=False):
    log=read(d/'OpenAnimationReplacer.log')
    w=fields(log,'OARW1')
    v=fields(log,'OARV1')
    h=fields(log,'OARH1')
    check(w['ready'] and w['count']>=h['hinted'],'digest worker absent')
    check(h['hinted']==h['checked']+h['applied'] and h['queries']==h['native']+h['applied'],'count mismatch')
    check(h['hinted'] and h['checked'] and not h['mismatch'] and not h['changed'],'incorrect checksum')
    check(v['total']==v['fallback']+v['fast']+v['checked'],'missing metadata checks')
    if allow_prior:
        check(v['mismatch'] and not h['fast'] and not v['fast'],'prior mismatch missing')
    else:
        check(v['total']==v['fallback'] and not v['mismatch'],'expected original path')
    return dict(fast=h['fast'],checksums=h,entries=v,worker=w)


def include(d,r):
    r['assets']=hashes(d)


if __name__=='__main__':
    for name,dir in (('assetTrial','assethash'),('hashTrial','hash')):
        t=root/'.local'/name
        d=t/'B1'
        r=dual(t,'B1')
        r['ties']=ties(d)
        r['assets']=hashes(d,True)
        r['records']=record(d)
        if name=='hashTrial':
            r['classification']=fields(read(d/'OpenAnimationReplacer.log'),'OARE1')
        store(root/'verification'/dir/'comparison.json',dict(run=r,restoration=verify_restore(t)))
    t=root/'.local/digestTrial'
    if (t/'verified.json').is_file():
        analyze(t,root/'verification/digest',('B1','B2','B3','B4'),'assets',include)
