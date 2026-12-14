"""Count each local game launch at most once. Aggregate only order and totals."""
from pathlib import Path
from collections import Counter
import json
root=Path(__file__).resolve().parents[2]

def history():
    pairs=Counter()
    seen={}
    for p in sorted((root/'.local').glob('*Trial/*/result.json')):
        x=json.loads(p.read_text(encoding='utf-8-sig'))
        k=x.get('kid_order',{})
        if not k or not x.get("kid_mode") or 'HighHeel' not in k['ordinal']:
            continue
        start=x['session']['game']
        h=k['ordinal']['HighHeel']
        o=k['ordinal']['OCF_FeetTypeHeels_Boots']
        total=k['totals']['HighHeel']
        key=(x['kid_mode'],h-o,total)
        if start in seen:
            if key!=seen[start]:raise ValueError('duplicate, inconsistent entries')
            continue
        seen[start]=key
        pairs[key]+=1
    return dict(launches=len(seen),counts=[dict(build=k[0],ordinal_difference=k[1],highheel=k[2],n=n)
                                           for k,n in sorted(pairs.items())])

if __name__=='__main__':
    print(history())
