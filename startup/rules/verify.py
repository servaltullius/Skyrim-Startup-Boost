"""Check native return values, complete paths, and sanitizer output for each rule test."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"startup"))
from ties.verify import analyze
from records.verify import fields
from combo.compare import check,read


def parse_queries(log):
    result={}
    rows=[fields(log,"RQ1 "+key) for key in ("keyword","dependency","regex")]
    fast=rows[0]["fast"]
    check(fast in (0,1),"unknown mode")
    for key,values in zip(("keyword","dependency","regex"),rows):
        check(values["fast"]==fast,"mixed modes")
        n=values["calls"]
        check(n>=0 and values["checked"]+values["used"]==n,"invalid query counts")
        check(values["checked"]==((n+63)//64 if fast else n),"wrong sample coverage")
        check(values["errors"]==0,"different result")
        result[key]=values
    perf=fields(log,"RQ2")
    check(0<=perf['tried']<=perf['capacity'],"keyword totals")
    check(0<=perf['memo']<=perf['visits'],"graph totals")
    return dict(fast=fast,**result,stats=perf)


def queries(path,row):
    data=parse_queries(read(path/"po3_KeywordItemDistributor.log"))
    check(data['keyword']['calls'] and data['dependency']['calls'],"idle queries")
    row['queries']=data


if __name__=='__main__':
    analyze(root/'.local/rulesTrial',root/'verification/rules',('B1','B2','B3','B4'),'queries',queries)
