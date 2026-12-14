"""Check measured invalidations and the independent order replay."""
from pathlib import Path
import sys,re
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from ties.verify import analyze
from traffic.verify import scoped
from records.verify import fields,store
from order.history import history
from combo.compare import check,read,load

def audit_order(data,order):
    check(data['valid']==1 and data['forms']>0,'unexpected rule groups')
    check(all(data[k]==0 for k in ('prefix','mismatches','duplicates')),'original replay differs')
    prior=order['ordinal']['OCF_FeetTypeHeels_Boots'] < order['ordinal']['HighHeel']
    check(prior==bool(data['prior']), 'log order vs real rule order')
    for name,tag,early in (('HighHeel','Right',not prior),('OCF_FeetTypeHeels_Boots','Left',prior)):
        total,denom=map(int,order['totals'][name].split('/'))
        check(denom==data['forms'] and data[('first' if early else 'second')+tag]==total,'count disagreement')
    return data

def file_stat(text,pid):
    def many(label):
        return [list(map(int,s.split())) for s in re.findall(r'\b'+label+' '+str(pid)+r' ([0-9 ]+)',text)]
    keys='atStart physical routed possible unknownRoot initial latest snapshots disabled usable files dirs missing reparse'.split()
    rows=many('STARTUPSTAT1')
    check(len(rows)==1 and len(rows[0])==len(keys),'missing scope counters')
    row=dict(zip(keys,rows[0]))
    labels='mods overwrite profiles logs documents appdata data stock temp other'.split()
    row['categories']={labels[i]:v for i,v in many('STARTUPLOCATION1')}
    row['volumes']=len(many('STARTUPDRIVE1'))
    check(sum(row['categories'].values())==row['possible']<=row['physical'],'write classes')
    check(row['usable']==row['files']+row['dirs'] and row['disabled']<=row['snapshots'],'bad scan counts')
    return row


def inspect(d,row):
    scoped(d,row)
    pid=load(d/'session.json')['game_pid']
    row['writes']=file_stat(read(d/'usvfs.log'),pid)
    row['order_check']=audit_order(fields(read(d/'po3_KeywordItemDistributor.log'),'KidOrder1'),row['kid']['order'])
    row['mode']=dict(fast=0)
    print(row['writes'],row['order_check'])


if __name__=='__main__':
    t=root/'.local/measureTrial'
    tags=[d.name for d in sorted(t.glob("B?")) if (d/'result.json').exists()]
    analyze(t,root/'verification/stat',tags,'mode',inspect)
    store(root/'verification/order/history.json',history())
