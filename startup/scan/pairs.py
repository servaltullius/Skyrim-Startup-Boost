"""Strict comparisons either side of the save load. Preserve between-set differences."""
from pathlib import Path
from statistics import mean
import json
import argparse
from summary import single,compare,expect,GROUPS,read


def matched(trial):
    paths=['base1','reuse1','mapped1','stable1','base2','stable2']
    runs=[single(trial/n) for n in paths]
    a,probe,first,b,c,d=runs
    expect([x['mode'] for x in runs]==[0,1,2,3,0,3], 'Wrong run sequence')
    before,after=compare(runs[:4]),compare(runs[4:])
    expect(a['config']==c['config'] and a['usvfs_hash']==c['usvfs_hash'] and
           b['usvfs_hash']==d['usvfs_hash'],'Changed runtime versions')
    differences=[]
    for g in GROUPS[:-1]:
        for k in before['compared']:
            if a['groups'][g][k]!=c['groups'][g][k]:
                differences.append(dict(tree=g,field=k,first=a['groups'][g][k],second=c['groups'][g][k]))
    expect(all(x['field']=='metadataHash' and x['tree']=='interface' for x in differences),
           'Unexpected listing changes between sets')
    saved=[json.loads(read(trial/('ime-'+key+'.json'))) for key in ('base2','stable2')]
    expect({k:v for k,v in saved[0].items() if k!='label'}==
           {k:v for k,v in saved[1].items() if k!='label'},'SimpleIME changed again')
    expect(b['save'] and not any(x['save'] for x in (a,probe,first,c,d)),'Wrong save boundary')
    measures={}
    for key in ('listing_ms','sourceOpen_ms','sourceRead_ms','pre_d3d','mo_to_menu'):
        values=[x['ms'][key]/1000 if key.endswith('_ms') else x[key] for x in (a,b,c,d)]
        control=mean(values[::2])
        fast=mean(values[1::2])
        measures[key.removesuffix('_ms')]=dict(control=round(control,7),fast=round(fast,7),
               saved=round(control-fast,7),percent=round(100*(control-fast)/control,3),
               pair_savings=[round(values[i]-values[i+1],7) for i in (0,2)])
    return dict(runs=runs,strict_pairs=[[a['label'],b['label']],[c['label'],d['label']]],
                checked=before['compared'],trees=after['trees'],changes_between_sets=differences,
                observed_after_save=saved,seconds=measures)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trial',type=Path)
    cli.add_argument('--output',type=Path)
    args=cli.parse_args()
    report=matched(args.trial)
    if args.output:
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(report['seconds'])

