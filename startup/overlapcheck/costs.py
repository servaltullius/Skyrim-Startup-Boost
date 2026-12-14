"""Cross-check the three proposed optimizations against existing measurements."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from stacks.critical import group,clock,frames,load,store,check,read
from stacks.report import Functions,checksum

SOURCE=ROOT/'verification/catalogOnly'
OUT=ROOT/'verification/overlapcheck'
TRIAL=ROOT/'.local/catalogPartsTrial'
INDEX=('po3_KeywordItemDistributor.dll','SkyPatcher.dll','po3_SpellPerkItemDistributor.dll',
       'DynamicArmorVariants.dll','SoundRecordDistributor.dll','RaceSwapper.dll','InventoryInjector.dll')


def label(exports):
    # Collapse overloads, never infer a function by proximity.
    tokens={name.split('@@')[0] for name in exports}
    return next(iter(tokens)) if len(tokens)==1 else None


def toolkit(qtfile):
    obj=Functions(qtfile)
    obj.pe.parse_data_directories(directories=[0])
    names=defaultdict(set)
    for sym in obj.pe.DIRECTORY_ENTRY_EXPORT.symbols:
        if sym.name and not sym.forwarder and sym.address in obj.ranges:
            names[sym.address].add(sym.name.decode('ascii','replace'))
    return obj,{addr:label(tags) for addr,tags in names.items()}


def outermost(stack,image,names):
    for m,rva in reversed(stack):
        if m=='qt6core.dll':
            tag=names.get(image.resolve(rva))
            if tag:return tag
    return 'unknown'


def segment(timeline,expected,tool):
    tids=defaultdict(list)
    for t,tid,stack in timeline:
        tids[tid].append((t,stack))
    check(sum(map(len,tids.values()))==expected['samples'],'launcher sample count')
    top=sorted(tids.values(),key=len,reverse=True)
    check(len(top)>1 and len(top[0])>len(top[1]),'thread tie')
    ct=Counter()
    phases=defaultdict(list)
    for t,stack in top[0]:
        if group(stack)!='qt6core.dll':continue
        name=outermost(stack,*tool)
        if 'QSettings' in name:key='settings'
        elif 'QDirIterator' in name:key='iterator'
        elif 'QRegularExpression' in name:key='regex'
        elif 'QEventLoop' in name:key='event_loop'
        else:key='other'
        ct[key]+=1
        phases[key].append(t)
    check(sum(ct.values())<=expected['exclusive']['qt6core.dll'],'Qt6 coverage')
    return dict(busiest=len(top[0]),next=len(top[1]),qt6=sum(ct.values()),samples=dict(ct),
                observed={k:[round(min(v),4),round(max(v),4)] for k,v in phases.items()})


def compare(one,two):
    a=one['inventory']
    b=two['inventory']
    check({k:v for k,v in one.items() if k!='inventory'}=={k:v for k,v in two.items() if k!='inventory'} and
          {k:v for k,v in a.items() if k!='seconds'}=={k:v for k,v in b.items() if k!='seconds'},'counts changed')
    check(a['tagShifts']==a['duplicatesInFile']==a['unmapped']==0,'mixed record identities')
    check(a['plugins']==one['implicit']+one['checked']<=one['listed'],'active list')
    z=a['counts']
    check(a['physical']==a['distinct']+z['Superseded']==z['Records'],'record coverage')
    check(a['bytes']==a['headers']+a['groups']*24+z['Bytes'],'byte coverage')
    check(all(sum(row[k] for row in a['byType'].values())==v for k,v in z.items()),'type coverage')
    pct={k:round(z[k]*100/z[d],4) for k,d in [('Superseded','Records'),('EarlierBytes','Bytes'),
        ('EarlierPayload','UnpackedPayload'),('EarlierCompressed','Compressed')] if z[d]}
    return dict(seconds=[a['seconds'],b['seconds']],digest=a['digest'],percent=pct)


def bands(row):
    top=row['selected']
    broad=top['13760']
    sizes=broad['owners']
    check(sum(sizes.values())==broad['samples']<=row['samples'],'duplicate attribution')
    check(sizes['decompression']==row['exclusive']['decompression'],'compression outside band')
    return dict(total=row['samples'],branch=broad['samples'],native=sizes['skyrimse.exe'],
                decompression=sizes['decompression'],other=broad['samples']-sizes['skyrimse.exe']-sizes['decompression'],
                first_to_last=round(broad['last']-broad['first'],6),dispatch=top['13690']['samples'])


def listeners(data):
    rows={r['plugin']:r for r in data['callbacks']}
    check(len(rows)==len(data['callbacks']) and set(INDEX)<=rows.keys(),'selection drift')
    total=round(sum(rows[k]['ms'] for k in INDEX),3)
    check(0<total<data['listeners']*1000,'interval overlap')
    return dict(wall_s=data['listeners'],named_group_ms=total,
                all_neighbors_isolated=sum(rows[k]['clear']==len(data['labels']) for k in INDEX),
                selected=[{k:rows[n][k] for k in ('plugin','ms','clear')} for n in INDEX])


def inspect(qtfile,second):
    first=load(OUT/'records.json')
    checked=compare(first,load(second))
    tool=toolkit(qtfile)
    result=[]
    for row in load(SOURCE/'critical.json')['sessions']:
        tag=row['tag']
        folder=TRIAL/tag
        info=load(folder/'session.json')
        ts=clock(info['mo'])
        check(info['game_pid']==row['pid'] and qtfile.stat().st_mtime<=ts,'binary or timing drift')
        check(all(info[k]==v for k,v in first['profile_inputs'].items()),'wrong profile')
        body=read(folder/'mo_interface.log')
        check('moshortcut://:SKSE' in body,'shortcut path')
        timeline=((stamp-ts,tid,s) for stamp,tid,s in frames(folder,'launcher',info['mo_pid'],ts,clock(info['game'])))
        prior=row['phases']
        result.append(dict(tag=tag,launcher=segment(timeline,prior['launcher'],tool),
                          loader=bands(prior['data']),pre=prior['pre']['samples']))
    check([q['tag']for q in result]==['B6','B7'],'traces')
    data=listeners(load(SOURCE/'work.json')['wall'])
    latest=load(ROOT/'verification/earlyViews/comparison.json')['effect']
    delta=round(latest['ready']['early_mean']-20,6)
    residual=round(latest['ready']['early_mean']-latest['before_listeners']['early_mean']-
                   latest['listeners']['early_mean'],6)
    return dict(inputs=checked,traces=result,callback_groups=data,qt_sha=checksum(qtfile),
                prior_to_twenty=delta,all_other_s=residual)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('qtfile',type=Path)
    cli.add_argument('second',type=Path)
    args=cli.parse_args()
    result=inspect(args.qtfile,args.second)
    store(OUT/'costs.json',result)
    print(result['traces'],result['callback_groups']['named_group_ms'],result['all_other_s'])
