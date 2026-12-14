"""Rebuild the two local consumers without retraining the game."""
from pathlib import Path
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.buffers.build_groups import OLD,POST,MERGE
from startup.ordered.prepare import kid,pg,KID,INPUTS,PRIVATE
from startup.compiler.replace_units import rebuild
KID_PINS=('414F96E39FB3125C0253FED2D028A5B1C078DB2BE0FB6A0DF14DBF15CA14D8F2',
          '4E1136B5A55604B8865B3582D840D7FC4728880CB033A6334B0925D1FF45BB76',
          'C20DFFBBBCCE73AF8171D4CC77553347878F595D8810BBF133E4052638B8B65C')
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('pg','kid') or not re.fullmatch('[a-zA-Z0-9_-]+',sys.argv[2]):
        raise ValueError('expected key and new folder name')
    folder=PRIVATE/sys.argv[2]
    if sys.argv[1]=='pg':rebuild(folder,key='pg',inputs=INPUTS,sources=pg,pins=(OLD,POST,MERGE))
    else:rebuild(folder,key='kid',inputs=(KID,),sources=kid,pins=KID_PINS)
