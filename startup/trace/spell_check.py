"""Compare startup menu spell snapshots and SkyPatcher times in a single profile."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys

from metrics import require
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from profile_start import read, analyze

NO_ABSORB = 1 << 21


def parse_snapshot(text):
    header = text.split('SPELL1\t')
    require(len(header)==2, 'Expected exactly one menu spell capture')
    rows = header[1].splitlines()
    n = int(rows[0])
    require(n>0 and len(rows)>n+1 and rows[n+1]==f'ENDSPELL\t{n}', 'Incomplete snapshot')
    result = {}
    for line in rows[1:n+1]:
        key, flags, keys, effects = line.split('\t')
        key, flags = int(key), int(flags)
        require(0<key<2**32 and key not in result and 0<=flags<2**32,'Invalid spell record')
        require((not keys or keys.endswith(',')) and (not effects or effects.endswith(',')),
                'Incomplete record')
        kw = tuple(int(v) for v in keys.split(',')[:-1])
        fx = tuple(tuple(map(int,v.split('/'))) if v!='null' else ()
                   for v in effects.split(',')[:-1])
        require(all(len(x) in (0,4) for x in fx),'Incomplete effect')
        result[key] = flags,kw,fx
    return result


def difference(base, current):
    require(base.keys()==current.keys(),'Different spell inventory')
    names = ('flags','keywords','effects')
    return {k:sum(base[i][p]!=current[i][p] for i in base) for p,k in enumerate(names)}


def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows.items()),separators=(',',':')).encode()).hexdigest()


def normalize(records, kid_log):
    # Runtime keyword FormIDs are allocated in different orders between starts.
    # Preserve multiplicity, and compare both the raw sequence and the named sets.
    names = {}
    for name, key in re.findall(r'\]\s+([^\r\n]+?) \[0x(FF[0-9A-F]{6})\] added to',kid_log,re.I):
        key = int(key,16)
        require(names.setdefault(key,name.strip())==name.strip(),'Conflicting keyword names')
    dynamic = {k for _,values,_ in records.values() for k in values if k>=0xff000000}
    require(dynamic.issubset(names) and len({names[k] for k in dynamic})==len(dynamic),
            'Unresolved or ambiguous runtime keywords')
    return {k:(flags,tuple(sorted('dynamic:'+names[v] if v in dynamic else f'{v:08X}' for v in kw)),fx)
            for k,(flags,kw,fx) in records.items()}


def variant_comparison(base, current, inventory):
    """Keep the strict diff. Classify each differing slot against a local ID catalog."""
    catalog = inventory['catalog']
    require(inventory['spell_count']==len(base),'Wrong spell inventory')
    specific = {int(x['id'],16) for x in inventory['sar'] if x['type']=='MagicEffect'}
    def group(key):
        name=catalog.get(f'{key:08X}') or ''
        m=re.fullmatch(r'(NSV_.+)_[0-9]+',name)
        return m[1] if m else None
    def relevant(fx):
        return [(p,f) for p,f in enumerate(fx) if f and f[0] in specific]
    def variants(a,b):
        return (a and b and a[1:]==b[1:] and group(a[0]) and group(a[0])==group(b[0]))
    counts = Counter()
    absorbed=0
    other=0
    for key in base:
        a,b=base[key][2],current[key][2]
        absorbed+=int(relevant(a)!=relevant(b))
        if a==b:
            continue
        if len(a)!=len(b) or not all(v==w or variants(v,w) for v,w in zip(a,b)):
            other+=1
            continue
        for f,g in zip(a,b):
            if f!=g:
                counts[group(f[0])]+=1
    return dict(absorption_effect_changes=absorbed, other_changed_spells=other,
                nsv_variant_slots=dict(sorted(counts.items())))


def compare(folders, inventory=None):
    table=[]
    seen=set()
    for d in folders:
        data = analyze(d)
        session = data['session']
        require(session['game'] not in seen and (d/'menu.json').is_file(),'Repeated or unfinished launch')
        seen.add(session['game'])
        config = {k:session[k] for k in ['profile','trace','usvfs_hash','modlist','plugins','kid','crc']}
        raw = parse_snapshot(read(d/'SkyrimLoadTrace.log'))
        records = normalize(raw,read(d/'po3_KeywordItemDistributor.log'))
        require(data['groups']['Spell']['records']==len(records),'KID and spell counts differ')
        if not table:
            base, expected, original = records,config,raw
        require(config==expected,'Different launch settings')
        summary = difference(base, records)
        details = {}
        if inventory is not None:
            details['versus_first'] = variant_comparison(base,records,inventory)
            if table:
                details['versus_previous'] = dict(changed=difference(previous,records),
                    **variant_comparison(previous,records,inventory))
        previous = records
        sky = read(d/'SkyPatcher.log')
        require(len(re.findall(r'Processing config file .*\\spell\\+SpellAbsorptionRework\\SpellAbsorptionRework\.ini',sky,re.I))==1,
                'Missing spell config')
        fx = Counter(f[0] for _,_,effects in records.values() for f in effects if f)
        table.append(dict(label=d.name, **details, count=len(records),no_absorb=sum(bool(r[0]&NO_ABSORB) for r in records.values()),
                          raw_sha256=digest(raw),raw_changed=difference(original,raw),
                          exceptions=sorted(f'{i:08X}' for i,(flags,_,_) in records.items() if not flags&NO_ABSORB),
                          effect_count=sum(fx.values()),sha256=digest(records),changed=summary,
                          spell_s=data['seconds']['sky_spell_in_total'],sky_s=data['seconds']['sky_total'],
                          cpu=data['system_cpu']['data_to_menu'],
                          menu_s=data['seconds']['mo_to_menu'],kid_totals=data['kid_totals_sha256']))
    return dict(config=expected,runs=table)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folders',nargs='+',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--inventory',type=Path,help='Matched houseCARL catalog to classify NPC Spell Variance slots')
    args=cli.parse_args()
    report=compare(args.folders,json.loads(read(args.inventory)) if args.inventory else None)
    text=json.dumps(report,ensure_ascii=False,indent=2)
    print(text)
    if args.out:
        args.out.write_text(text+'\n',encoding='utf-8')
    for row in report['runs']:
        changes=row['changed']
        if (changes['flags'] or changes['keywords'] or
                (changes['effects'] and (not args.inventory or row['versus_first']['other_changed_spells']
                                         or row['versus_first']['absorption_effect_changes']))):
            raise SystemExit('Spell records differ outside classified variants')
    if any(row['changed']['effects'] for row in report['runs']):
        print('Effect differences recorded. All changed slots mapped to numbered NSV variants.')
