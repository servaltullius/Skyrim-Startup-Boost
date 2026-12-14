"""Separate the compile-every-request run from real repeat timings."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from shaders.review import REVIEW,approval
from ties.verify import analyze,ties
from traffic.verify import scoped
from records.verify import record,store,compare_record,dual
from combo.compare import load,check
from combo.full import delivery
from combo.boost import check_runs
from combo.disk_report import report


def verify():
    out=ROOT/'verification/shaderReview'
    proof=approval()
    store(out/'audit.json',proof)
    analyze(REVIEW,out,('B1','B3','B4'),'ties',scoped)
    fill,first,last=load(out/'comparison.json')['runs']
    audit=dual(REVIEW,'B2',audit_shaders=True)
    path=REVIEW/'B2'
    audit['records']=record(path)
    compare_record(first['records'],audit['records'])
    audit['ties']=ties(path)
    scoped(path,audit)
    check(audit['shader_cache']==proof['reviewed']['B2'],'changed shader validation run')
    check_runs([fill,audit,first,last],first)
    for k in ('ties','positions','predicted','fixed','cycles'):
        check(first['ties']['cumulative'][k]==audit['ties']['cumulative'][k],'coverage')
    store(out/'compiler_control.json',dict(run=audit,dispatch=delivery(path)))
    store(out/'drives.json',report(REVIEW))
    print('audit',proof['identical_outputs'],proof['reviewed_all'],proof['shared_keys'])


if __name__=='__main__':
    verify()
