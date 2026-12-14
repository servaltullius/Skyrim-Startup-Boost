"""Validate every offline pair. Never convert CPU replay time to launch time."""
from pathlib import Path
from statistics import median
import json,re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.pathcopies.prepare import check,count,TARGET,render,PINS


def fold(text):
    rows={}
    for line in text.splitlines():
        check(re.fullmatch(r"[0-9]+( [0-9]+){4}",line),'invalid row')
        n,i,old,new,signature=map(int,line.split())
        check(n in (78,168,340) and i in range(10) and min(old,new,signature)>0,'invalid values')
        check((n,i) not in rows,'duplicate')
        rows[n,i]=(old,new,signature)
    check(len(rows)==30,'incomplete pairs')
    result={}
    for n in (78,168,340):
        seq=[rows[n,i] for i in range(10)]
        check(len({s for _,_,s in seq})==1,'signature mismatch')
        result[n]={'signature':seq[0][2],'original_us':median(x for x,y,_ in seq),
                   'temporary_us':median(y for x,y,_ in seq),'saved_us':median(x-y for x,y,_ in seq),
                   'raw_us':[[x,y] for x,y,_ in seq]}
    return result


def main():
    check((TARGET/'original.inl').read_text('utf8')==render(),'source')
    out={'source_sha256':PINS,'runs':{}}
    for r in ('B3','B4'):
        stats=count(json.loads((ROOT/f'verification/resolvedCalls/{r}.json').read_text('utf8')))
        cases=fold((TARGET/f'{r}.txt').read_text('utf8'))
        check(stats['calls']=={'B3':39591,'B4':39593}[r] and stats['mapped_calls']==23892,'wrong counts')
        out['runs'][r]={'observed':stats,'synthetic':cases}
        print(r,[(s,x['original_us'],x['temporary_us'],x['saved_us']) for s,x in cases.items()])
    file=ROOT/'verification/pathCopies/timings.json'
    file.write_text(json.dumps(out,indent=1)+'\n','utf8')


if __name__=='__main__':
    main()
