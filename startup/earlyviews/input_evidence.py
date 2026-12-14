"""Separate the two DevBench automation backends from a physical keyboard test."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]


def inspect(menu,devbench,controls,move=None,world=None):
    if not (menu['pid']>0 and menu['main'] and menu['inputReady'] and menu['controlsReady']):
        raise ValueError('SPS not ready at menu')
    incompatible='unexpected input polling prologue (keyboard input unavailable)' in devbench
    if not incompatible or menu['keyboardReady'] is not False:
        raise ValueError('different default input state')
    if controls.count('first input poll, ready')!=1:
        raise ValueError('missing or duplicate SPS confirmation')
    row={'default_automation':menu['keyboardReady'],'sps':menu['controlsReady'],
         'any_automation':menu['inputReady'],'default_polling_message':incompatible,
         'physical_test':False}
    if move is not None:
        if move!=dict(pid=menu['pid'],indices=[0,1,0],held=[]):
            raise ValueError('unexpected menu response')
        row['movement']=move['indices']
    if world is not None:
        if not (world['pid']==menu['pid'] and world['controlsReady'] and world['inputReady']
                and not world['keyboardReady'] and world['checked'] and world['playerLoaded']
                and 'HUD Menu' in world['menus'] and world['frame']>world['earlierFrame']+200):
            raise ValueError('world or automation state')
        row['post_load_frames']=world['frame']-world['earlierFrame']
    return row


def report():
    result=[]
    for trial,tags in [('catalogPartsTrial',('A1','A2')),('earlyArmedTrial',tuple(f'B{i}' for i in range(1,9)))]:
        for tag in tags:
            folder=ROOT/'.local'/trial/tag
            def data(name):return json.loads((folder/(name+'.json')).read_bytes())
            def log(name):return (folder/(name+'.log')).read_text('utf8',errors='replace')
            menu=data('menu')
            if menu['pid']!=data('session')['game_pid']:raise ValueError('session mismatch')
            save=tag=='B8'
            state=inspect(menu,log('devbench'),log('SPSControls'),
                          data('movement') if save else None,data('save') if save else None)
            result.append(dict(label=tag,trial=trial,**state))
    return result


if __name__=='__main__':
    rows=report()
    target=ROOT/'verification/earlyViews/inputs.json'
    target.write_text(json.dumps(rows,indent=1)+'\n','utf8')
    print(len(rows),rows[-1])
