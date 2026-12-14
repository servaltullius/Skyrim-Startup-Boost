"""Check the same immutable inputs used in the full launch experiment.

No writes to the modpack. The standalone executable keeps the trial arrays
in memory and returns counts, timing and a digest only.
"""
from pathlib import Path
from statistics import median,mean
import argparse,json,math
from startup.overlapcheck.audit import scan
from startup.kit.manage import access,settings

ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/'verification/recordview/samples'
BASE=ROOT/'verification/overlapcheck/records.json'


def validate(data,base):
    r=base['inventory']
    ref=r['byType']['REFR']
    if not (data['source_sha256']==r['digest'] and data['plugins']==r['plugins'] and
            data['samples']==ref['Records'] and
            data['samples']-data['distinct']==ref['Superseded']==data['chainMembers']-data['repeatedKeys'] and
            0<=data['repeatedKeys']<=data['chainMembers']//2 and
            data['samples']==data['eligible']+data['fallback'] and
            0<data['eligible']==data['verified']<=min(data['zeroFlags'],data['plainLayout']) and
            0<=data['scaled']<=data['eligible']<=data['samples']-data['chainMembers'] and
            data['scaled']<=data['plainScaled']<=data['plainLayout']<=data['samples'] and
            data['bytes']==data['eligible']*48):
        raise ValueError('invalid coverage')
    if len(data['timing'])!=10 or any(not math.isfinite(t[k]) or t[k]<=0
          for t in data['timing'] for k in ('parseMs','flatMs','shaMs')):
        raise ValueError('invalid benchmark')


def analyze(runs,base):
    if len(runs)!=3:
        raise ValueError('need three independent executions')
    def stable(data):
        return {k:v for k,v in data.items() if k not in {'compileMs','timing','wall_s'}}
    for data in runs:
        validate(data,base)
        if stable(data)!=stable(runs[0]):raise ValueError('inconsistent projection')
    rows=[s for r in runs for s in r['timing']]
    def stats(fn):
        values=[fn(s) for s in rows]
        return {k:round(fn(values),5) for k,fn in [('mean',mean),('median',median),('min',min),('max',max)]}
    return dict(**stable(runs[0]),processes=len(runs),pairs=len(rows),
                wall_seconds=[r['wall_s'] for r in runs],
                compile_ms=[r['compileMs'] for r in runs],
                parse_ms=stats(lambda t:t['parseMs']),flat_ms=stats(lambda t:t['flatMs']),
                sha_ms=stats(lambda t:t['shaMs']),
                diff_ms=stats(lambda t:t['parseMs']-t['flatMs']),
                with_sha_ms=stats(lambda t:t['parseMs']-t['flatMs']-t['shaMs']))


def collect(root,profile,tool,base):
    if settings(root)[0]!=profile:raise ValueError('wrong active profile')
    with access(root,False,profile):
        report=scan(root,profile,tool=tool.resolve(strict=True))
    raw=report['inventory']
    if any(report[k]!=base[k] for k in ('profile_inputs','listed','implicit','checked')) or any(
            k!='seconds' and v!=raw[k] for k,v in base['inventory'].items()):
        raise ValueError('different source data')
    p=raw['projection']
    # Keep input and projected-data digests separate.
    result=dict(p,source_sha256=raw['digest'],plugins=raw['plugins'],wall_s=raw['seconds'])
    validate(result,base)
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root',type=Path)
    cli.add_argument('--profile')
    cli.add_argument('--tool',type=Path)
    cli.add_argument('--folder',type=Path,default=REPORT)
    args=cli.parse_args()
    base=json.loads(BASE.read_bytes())
    paths=[args.folder/f'pass{i:02d}.json' for i in range(1,4)]
    if args.tool:
        if not args.root or not args.profile:cli.error('need root and profile')
        args.folder.mkdir(parents=True,exist_ok=True)
        if any(p.exists() for p in paths):raise FileExistsError('use a separate results directory')
        for path in paths:
            data=collect(args.root,args.profile,args.tool,base)
            with path.open('x',encoding='utf8') as handle:handle.write(json.dumps(data,indent=2)+'\n')
    print(json.dumps(analyze([json.loads(p.read_bytes()) for p in paths],base),indent=2))
