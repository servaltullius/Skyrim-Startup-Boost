"""Replay matched startup comparisons. Does not start the game or change INIs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from early import analyze, expect, get_events, read


def parse(text,pid):
    expect(text.count('INI1\t')==1,'Missing or duplicate capture')
    lines=text.split('INI1\t')[1].splitlines()
    actual,n,scopes=map(int,lines[0].split('\t'))
    expect(actual==pid and 0<n<256 and n==scopes,'Wrong PID or incomplete batches')
    keys='prefix calls yes changed scoped numeric numeric_yes numeric_changes skipped fingerprint us'.split()
    rows=[]
    for line in lines[1:]:
        tag,*fields=line.split('\t')
        if tag=='ENDINI':
            expect(len(rows)==n and sum(r['calls'] for r in rows)==int(fields[0]),'Wrong total')
            break
        expect(tag=='FILE' and len(fields)==len(keys)+1,'Malformed batch')
        row=dict(zip(keys,map(int,fields[1:]),strict=True),name=fields[0])
        expect(min(row[k] for k in keys)>=0 and row['scoped']==row['calls']>0 and
               row['skipped']<=row['numeric']<=row['calls'] and
               row['numeric_changes']<=row['changed']<=row['calls'] and
               row['numeric_yes']<=row['yes']<=row['calls'],'Invalid counters')
        expect(row['prefix']==5 or row['skipped']==0,'Skipped settings outside Data')
        rows.append(row)
    else:
        raise ValueError('Missing end')
    return rows


def fingerprint(rows):
    # Include all files, in original order, even repeats and non-Data files.
    values=[{k:v for k,v in row.items() if k not in ('us','skipped')} for row in rows]
    return sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()


def summary(folder):
    rec=analyze(folder)
    meta=rec['session']
    ev,_=get_events(folder,rec)
    expect(re.search(r'plugin SkyrimLoadTrace\.dll .*loaded correctly',read(folder/'skse64.log')),
           'Missing SKSE client')
    menu=json.loads(read(folder/'menu.json'))
    expect(menu['main'] and 'Main Menu' in menu['menus'] and 'Loading Menu' not in menu['menus']
           and menu['messageBoxOpen'] is False and menu['pid']==meta['game_pid'],'Menu not ready')
    rows=parse(read(folder/'SkyrimLoadTrace.log'),meta['game_pid'])
    data=[r for r in rows if r['prefix']==5]
    expect(data, 'No Data INI batch')
    keys='profile mo2 usvfs_hash modlist plugins plugins_idle kid compass compass_ini crc'.split()
    summary=dict(label=meta['label'],trace=meta['trace'],fingerprint=fingerprint(rows),
                 main_menu=True,save_checked='save' in rec['devbench'],
                 calls=sum(r['calls'] for r in rows),data_passes=len(data),
                 data_calls=sum(r['calls'] for r in data),changed=sum(r['changed'] for r in data),
                 skipped=sum(r['skipped'] for r in rows),data_s=sum(r['us'] for r in data)/1e6,
                 post_to_d3d_s=round((ev['d3d']-ev['postpost']).total_seconds(),6),
                 **{k+'_s':rec['seconds'][k] for k in ['mo_to_game','game_to_input',
                     'input_to_data','data_to_menu','mo_to_menu']})
    return {k:meta[k] for k in keys},summary



def compare(runs):
    expect(len(runs)==4,'Expected a control, two fast runs and another control')
    meta=runs[0][0]
    expect(all(c==meta for c,_ in runs),'Different live profile or runtime files')
    values=[v for _,v in runs]
    expect(len({x['label'] for x in values})==4,'Duplicate trial')
    expect(len({v['fingerprint'] for v in values})==1,'Different INI read results')
    expect([bool(v['skipped']) for v in values]==[False,True,True,False],'Invalid ABBA order')
    expect(values[0]['trace']==values[3]['trace']!=values[1]['trace']==values[2]['trace'],
           'Unexpected DLL change')
    expect(values[1]['skipped']==values[2]['skipped'],'Unstable skip count')
    metrics=['data_s','post_to_d3d_s','mo_to_game_s','game_to_input_s',
             'input_to_data_s','data_to_menu_s','mo_to_menu_s']
    stats={}
    for key in metrics:
        a,b,c,d=[r[key] for r in values]
        before=median([a,d])
        after=median([b,c])
        stats[key]=dict(control=round(before,6),fast=round(after,6),
                        saved=round(before-after,6),pairs_saved=[round(a-b,6),round(d-c,6)])
    return dict(runtime=meta,runs=values,seconds=stats)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folders',type=Path,nargs=4,metavar='RUN')
    cli.add_argument('--output',type=Path)
    args=cli.parse_args()
    result=compare([summary(f) for f in args.folders])
    rendered=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
    if args.output:
        args.output.write_text(rendered,encoding='utf-8')
    else:
        print(rendered)

