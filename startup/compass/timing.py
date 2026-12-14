"""Offline SKSE, compass and graphics startup timing for the local pack."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from early import analyze, event, expect, get_events, read, samples, segment, stamp

CNO = 'CompassNavigationOverhaul'
CE = 'CompareEquipmentNG'


def single(log, label):
    lines=[line for line in log.splitlines() if label in line]
    expect(len(lines)==1,'Expected one '+label)
    return lines[0]


def compass(game, eq, cno, skse):
    order=re.findall(r'^loading plugin "(.+?)"\s*$',skse,re.M)
    expect(order.count(CNO)==order.count(CE)==1 and order.index(CNO)==order.index(CE)+1,
           'The comparison plugins must be adjacent')
    before=event(game,single(eq,'Compare Equipment NG Plugin Loaded'))
    banner=single(cno,'Loading CompassNavigationOverhaul 2.2.0.0...')
    dt=datetime.strptime(banner.split(' [',1)[0],'%m/%d/%y - %H:%M:%S.%f').replace(tzinfo=game.tzinfo)
    expect(0<=(dt-game).total_seconds()<=600 and dt>=before,'Different run or reversed log')
    expect('Succesfully loaded!' in cno and 'Successfully registered for Infinity UI messages!' in cno,
           'Missing compass initialization')
    expect(not re.search(r'\[(?:error|critical)\]',cno,re.I),'Compass error')
    messages={s:cno.count(s) for s in ['Started loading HUD patches','After replacing:',
             'Finished loading HUD patches','QuestItemList added to HUD elements',
             'Extensions initialization finished','Obtained NND API','Failed to obtain NND API']}
    return before,dt,messages


def hud_snapshot(hud, session, messages):
    expect(hud['pid']==session['game_pid'], 'HUD capture from a different game')
    batch=hud['values']
    expect(batch['ok'] and len(batch['results'])==len(hud['paths'])==len(set(hud['paths'])),
           'Incomplete HUD query')
    expect(all(x['ok'] and not x['truncated'] for x in batch['results']),'Incomplete HUD results')
    data=dict(zip(hud['paths'],(x['value'] for x in batch['results'])))
    prefix='_root.HUDMovieBaseInstance.'
    c=prefix+'CompassShoutMeterHolder.Compass.'
    q=prefix+'QuestItemList.'
    expect(data[c+'_name']=='Compass' and data[q+'_name']=='QuestItemList','Wrong HUD elements')
    expect(all(data[key]=={} for key in (c+'SetUnits',c+'SetMarkers',q+'AddToHudElements')),
           'Missing menu members')
    expect(all(messages[k] for k in ('Started loading HUD patches','After replacing:',
               'Finished loading HUD patches','QuestItemList added to HUD elements',
               'Extensions initialization finished')), 'HUD patching not confirmed')
    return dict(compass=data[c+'_name'],quest_list=data[q+'_name'],visible=data[c+'_visible'],
                xscale=data[c+'_xscale'],members_read=['SetUnits','SetMarkers','AddToHudElements'])


def measured(folder):
    rec=analyze(folder)
    sess=rec['session']
    timeline,threads=get_events(folder,rec)
    start=timeline['game']
    def log(k):return read(folder/(k+'.log'))
    skse=log('skse64')
    loaded=re.findall(r'^plugin (.+?) loaded correctly \(handle \d+\)',skse,re.M)
    expect(len([v for v in loaded if v.lower().startswith(CNO.lower()+'.dll ')])==1,
           'Expected SKSE success for one compass DLL')
    menu=json.loads(read(folder/'menu.json'))
    expect(menu['main'] and 'Main Menu' in menu['menus'] and 'Loading Menu' not in menu['menus'] and
           not menu['messageBoxOpen'] and menu['pid']==sess['game_pid'],'Menu did not pass')
    t={'game':start,'engine_preload':timeline['preload'],
       'cs':stamp(log('CommunityShaders'),'CommunityShaders v',start)}
    details={}
    if 'compass' in sess:
        t['ce_done'],t['compass'],details=compass(start,log(CE),log(CNO),skse)
        if 'save' in rec['devbench']:
            details['snapshot']=hud_snapshot(json.loads(read(folder/'hud.json')),sess,details)
    t.update(skse_fcl=timeline['skse_fcl'],
             post=stamp(log('FasterCellLookup'),'Phase: kPostLoad ',start),
             postpost=timeline['postpost'],d3d=timeline['d3d'],
             original_swap=stamp(log('SkyrimUpscaler'),'created original SwapChain',start),
             proxy=timeline['proxy'],pbr=timeline['pbr'],
             init3d=stamp(log('CommunityShaders'),'Calling original Init3D',start),input=timeline['input'])
    expect(all(x<=y for x,y in zip(t.values(),list(t.values())[1:])), 'Unexpected phase order')
    stages={f'{a}_to_{b}':round((t[b]-t[a]).total_seconds(),6) for a,b in zip(t,list(t)[1:])}
    stages['game_to_input']=rec['seconds']['game_to_input']
    stages['input_to_menu']=round((timeline['menu']-t['input']).total_seconds(),3)
    stages['mo_to_menu']=rec['seconds']['mo_to_menu']
    stages['mo_to_game']=rec['seconds']['mo_to_game']
    cpu={}
    path=folder.parent/'process.csv'
    if path.is_file():
        pts=samples(path,sess)
        for a,b in [('postpost','d3d'),('d3d','proxy'),('proxy','input')]:
            covered=[p for p in pts if t[a]<=p['time']<=t[b]]
            if len(covered)<3:continue
            x,y=covered[0]['time'],covered[-1]['time']
            cpu[a+'_to_'+b]=dict(from_ms=round((x-t[a]).total_seconds()*1000,1),
                                 to_ms=round((t[b]-y).total_seconds()*1000,1),
                                 **segment(covered,threads,x,y))
    config={k:sess[k] for k in ('profile','mo2','modlist','plugins','usvfs_hash','kid','crc','trace')}
    config['compass_ini']=sess.get('compass_ini')
    config['skse_count']=len(loaded)
    config['skse_plugins']=sha256('\n'.join(sorted(loaded)).encode()).hexdigest()
    return dict(label=folder.name,game=sess['game'],config=config,compass=sess.get('compass'),
                seconds=stages,system=rec['system_cpu'],interior=cpu,hud=details,devbench=rec['devbench'])


def summarize(rows):
    expect(bool(rows) and len({r['game'] for r in rows})==len(rows),'Missing or duplicate session')
    expect(all(r['config']==rows[0]['config'] for r in rows),'Configuration or loaded plugins changed')
    groups={}
    for row in rows:
        groups.setdefault(row['compass'] or 'archive',[]).append(row['seconds'])
    medians={k:{name:round(median(item[name] for item in group),6) for name in group[0]}
             for k,group in groups.items()}
    return dict(medians=medians,runs=rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',type=Path,nargs='+')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    report=summarize([measured(d) for d in args.folders])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report['medians'],indent=2))

