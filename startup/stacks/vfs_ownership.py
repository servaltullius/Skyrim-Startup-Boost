"""Reclassify only samples attributed to the measured VFS on the startup thread."""
from collections import Counter
from pathlib import Path
import argparse, json, re, sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from stacks.critical import group,frames,clock,delivery,load,check,store
from stacks.early import validate_launch
from stacks.critical_sources import symbols
from stacks.families import checksum
from stacks.plugin_symbols import identity

MODULE='usvfs_x64.dll'
BUILD='5C319C3B9B375AA235C370957C2E37D5F9EEF971E0AD91EAB453994486323B66'
FILES={
    'ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4',
    'kernel32.cpp':'9AC44F4DC40498FE2E17F4E0FF7E99AD815B00CE0517590F5AD51678707177AE',
    'directory_scan.cpp':'0D37EE0FFA4B602B5A6A9A174DB7B5DC7AC0834B3B29B52FEEF2316C56A4F1CE',
}
# Direct calls reviewed against this exact source. Do not infer semantics from
# a module name alone. Empty or unrecognised sites stay in the unknown bucket.
SITES={
    'ntdll.cpp':{538:'NtQueryInformationFile',764:'NtOpenFile',807:'NtOpenFile',
                 825:'NtOpenFile',992:'NtCreateFile',1069:'NtCreateFile',1122:'NtClose',
                 1148:'NtQueryAttributesFile',1173:'NtQueryAttributesFile',1198:'NtQueryFullAttributesFile'},
    'kernel32.cpp':{154:'LoadLibraryExW',1762:'GetPrivateProfileStringA'},
    'directory_scan.cpp':{1494:'NtQueryDirectoryFile'},
}
WINDOWS=frozenset(('ntdll.dll','kernelbase.dll','kernel32.dll'))
PHASES=('launcher','pre','transition','data','dispatch')
CATEGORIES=('in_vfs','at_system_call','other_callee')


def verified_sources(folder):
    sites={}
    for file,sha in FILES.items():
        path=folder/file
        check(path.is_file() and path.resolve()==path and checksum(path).upper()==sha,'source changed '+file)
        lines=path.read_text('utf-8-sig').splitlines()
        for n,api in SITES[file].items():
            check(n<=len(lines) and re.search(r'::'+api+r'\s*\(',lines[n-1]),'changed site')
            sites[f'{file}:{n}']=api
    return sites


def owner(top,depth,location,sites):
    if depth==0:
        check(top==MODULE,'invalid leaf')
        return 'in_vfs',None
    check(depth>0 and top!=MODULE,'wrong first frame')
    if top in WINDOWS:
        site,sep,column=location.rpartition(':')
        if sep and column.isdecimal() and site in sites:
            return 'at_system_call',sites[site]
    return 'other_callee',None


def sample_rows(folder,crit):
    session=validate_launch(folder)
    times=load(folder/'result.json')['timestamps']
    main,loader=crit['main'],crit['loader']
    check(main!=loader and crit['pid']==session['game_pid'] and loader==load(folder/'arrival.json')['tid'],
          'launch identity')
    check(session['usvfs_hash']==load(folder/'launch.json')['usvfs_hash']==BUILD,'different VFS')
    mo,start,inp,end=(clock(times[k]) for k in ('mo','game','input','menu'))
    dispatch=delivery(folder)['rows'][0]['utc_ns']/1e9
    first=next(t for t,tid,_ in frames(folder,'game',session['game_pid'],inp,dispatch) if tid==loader)
    check(mo<start<inp<=first<dispatch<end,'clock order')
    for _,_,stack in frames(folder,'launcher',session['mo_pid'],mo,start):
        yield 'launcher',stack
    for stamp,tid,stack in frames(folder,'game',session['game_pid'],start,end):
        if tid!=(main if stamp<first else loader): continue
        phase='pre' if stamp<inp else 'transition' if stamp<first else 'data' if stamp<dispatch else 'dispatch'
        yield phase,stack


def collect(rows,previous):
    count=Counter()
    subset=[]
    for k,stack in rows:
        count[k]+=1
        if group(stack)!='VFS':continue
        idx,offset=next((i,o) for i,(name,o) in enumerate(stack) if name==MODULE)
        check(offset>0,'unknown VFS frame')
        # The non-leaf frame is a return PC. Use its previous byte for the source line.
        subset.append((k,stack[0][0],idx,offset-int(idx>0)))
    check(set(count)==set(PHASES) and all(count[k]==previous[k]['samples'] for k in PHASES),'sample coverage')
    singles=Counter(x[0] for x in subset)
    check(all(singles[k]==previous[k]['exclusive'].get('VFS',0) for k in PHASES),'ownership changed')
    return subset,count


def partition(rows,totals,syms,sites):
    result={}
    for key in PHASES+('game',):
        include=set(PHASES[1:]) if key=='game' else {key}
        counts=Counter(dict.fromkeys(CATEGORIES,0))
        calls=Counter()
        other=Counter()
        for k,top,depth,addr in rows:
            if k not in include:continue
            _,loc=syms[addr]
            label,api=owner(top,depth,loc,sites)
            counts[label]+=1
            if api:calls[api]+=1
            if label=='other_callee':other[top]+=1
        n=sum(totals[k] for k in include)
        check(sum(counts.values())<=n and sum(calls.values())==counts['at_system_call'] and
              sum(other.values())==counts['other_callee'],'inconsistent grouping')
        result[key]=dict(total=n,assigned=sum(counts.values()),samples=dict(counts),calls=dict(calls),
                         other_by_leaf=dict(other))
    check(result['game']['assigned']+result['launcher']['assigned']==len(rows),'overlap')
    return result


def analyze():
    path=ROOT/'.local/catalogPartsTrial'
    reference=ROOT/'verification/catalogOnly'
    base=ROOT/'.local/dirshare104b'
    image=base/'lib'/MODULE
    check(load(path/'before.json')['B'][MODULE]['sha']==BUILD,'wrong staged binary')
    files=verified_sources(base/'src/usvfs_dll/hooks')
    proof=identity(image)
    check(proof['dll_sha256'].upper()==BUILD and proof['pdb_signature_verified'],'invalid symbols')
    selected=load(reference/'critical.json')['sessions']
    payload={}
    for group_ in selected:
        tag=group_['tag']
        check(tag in ('B6','B7') and tag not in payload,'unexpected trial')
        critical=load(reference/(tag+'-critical.json'))
        check(critical['pid']==group_['pid'],'unexpected process')
        payload[tag]=collect(sample_rows(path/tag,critical),group_['phases'])
    check(len(payload)==2,'missing trial')
    addresses={r[-1] for rows,_ in payload.values() for r in rows}
    check(addresses and max(addresses)<proof['bytes_in_image'],'untrusted symbol address')
    syms=symbols(image,addresses)
    return dict(binary=proof,sources=FILES,reviewed_sites=len(files),unit='samples',
                game_uses_one_thread_at_a_time=True,launcher_includes_workers=True,
                reports={tag:partition(rows,count,syms,files) for tag,(rows,count) in payload.items()})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    options=cli.parse_args()
    data=analyze()
    result=options.out
    result.parent.mkdir(parents=True,exist_ok=True)
    if result.exists():check(load(result)==data,'stored measurement differs')
    else:store(result,data)
    print(json.dumps({k:v['game'] for k,v in data['reports'].items()}))
