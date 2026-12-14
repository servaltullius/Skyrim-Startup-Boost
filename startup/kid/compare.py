"""Check startup runs before comparing durations. Never include audit timings."""
import json
from pathlib import Path
from statistics import median


def precedence(report):
    """Observe prefilter input order, not a binary's version or its speed."""
    order = report['kid_order']['ordinal']
    return order['HighHeel'] < order['OCF_FeetTypeHeels_Boots']


def compare(runs):
    if not runs:
        raise ValueError('No runs')
    stock = [r for r in runs if r['kid_mode'] == 'stock']
    index = [r for r in runs if r['kid_mode'] == 'index']
    audit = [r for r in runs if r['kid_mode'] == 'audit']
    if not stock or not index or not audit or len(stock+index+audit) != len(runs):
        raise ValueError('Missing stock/index/audit or unknown mode')
    if len({r['session']['game'] for r in runs}) != len(runs):
        raise ValueError('Duplicate process starts')
    for key in ('profile','mo2','usvfs','modlist','plugins_idle'):
        if len({r['session'][key] for r in runs}) != 1:
            raise ValueError(f'Mismatched setup: {key}')
    for key in ('kid_ini', 'kid_rows'):
        if len({r[key] for r in runs}) != 1:
            raise ValueError(f'Mismatched result: {key}')
    # Wildcard matches also see already-distributed keywords. Two different
    # stock dependency orders must not be mistaken for a single golden output.
    # Require an exact match of ALL aggregate rows to the original DLL for
    # every ordering observed on the experimental side. Never drop a row.
    for run in index + audit:
        base = [r for r in stock if precedence(r) == precedence(run)]
        if not base or any(r['kid_totals_sha256'] != run['kid_totals_sha256'] for r in base):
            raise ValueError('No matching original distribution for ' + run['session']['label'])
    for group in (stock, index + audit):
        if len({r['session']['kid'] for r in group}) != 1:
            raise ValueError('Mixed DLLs')
    for r in runs:
        if not r['devbench'].get('menu',{}).get('main'):
            raise ValueError('No main menu confirmation')
        if r['kid_mode'] == 'stock':
            continue
        gs = r['groups']
        if not gs or set(gs) != set(audit[0]['groups']):
            raise ValueError('Missing groups')
        for name, g in gs.items():
            if (g['audit'] != (r['kid_mode']=='audit') or g['mismatches'] or
                not 0 <= g['candidates'] <= g['total'] or
                any(g[k] != audit[0]['groups'][name][k] for k in ('total','records'))):
                raise ValueError(f'Check rule outputs for {name}')
    saves = [r for r in stock + index if r['devbench'].get('save',{}).get('playerLoaded')]
    if len({r['kid_mode'] for r in saves}) < 2 or len({r['devbench']['save']['save'] for r in saves}) != 1:
        raise ValueError('Need a confirmed identical test save on both builds')
    values = {}
    for metric in stock[0]['seconds']:
        def samples(group):
            return [r['seconds'][metric] for r in group if metric in r['seconds']
                    and (metric != 'save_pre_to_post' or r in saves)]
        a,b = samples(stock),samples(index)
        if a and b:
            before,after = median(a),median(b)
            values[metric] = dict(stock=a, index=b, stock_median=round(before,4),
                                  index_median=round(after,4), saved=round(before-after,4))
    return values

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2] / 'verification/startup'
    results = compare([json.loads(f.read_text(encoding='utf-8')) for f in sorted(root.glob('*.json'))
                       if f.stem.startswith(('stock','index','audit'))])
    print(json.dumps(results, indent=2))
