"""Reject read errors, unverified inputs or incomplete file-type fallback."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stream import verify_indexed as index
from records.verify import fields,store
from combo.compare import load,read,check
previous=index.activity


def activity(path):
    r=previous(path)
    log=read(path/'OpenAnimationReplacer.log')
    status=fields(log,'OARS5',r['early']!=0)
    if r['early']:
        a=fields(log,'OARA1')
        check(status['pid']==r['index']['pid'] and status['inspected']>0,'unchecked batch')
        check(status['missing']+status['reparse']+status['changed']<=a['failed'],'missing fallback')
        check(a['different']==0 and a['first']==a['second']==a['flags']==0,'unsafe result')
        r['status']=status
    else:
        check(status is None,'unexpected check')
    return r


def verify(path,out):
    index.activity=activity
    try:
        index.verify(path,out)
    finally:
        index.activity=previous
    # "entries" counts attempted items. The guard checks a complete directory
    # before parsing the first file, unlike the unbatched guard which increments
    # this counter before each validity check. Compare accepted input instead.
    comparable=('total','failed','hashes','bytes','queries','hits','records')
    rows=load(out/'comparison.json')['runs']
    check(len({tuple(r['ahead'][k] for k in comparable) for r in rows})==1,'input counts changed')


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    elif len(sys.argv)==3:verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/checkedTrial',ROOT/'verification/checked')
