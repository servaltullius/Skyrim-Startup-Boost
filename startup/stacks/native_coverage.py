"""Join archived CPU leaf samples to AE library entries at exact unwind boundaries.
No matching by distance. No executable or user-profile changes.
"""
import argparse
import struct
from collections import Counter, defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.report import Functions,GAME,GAME_SHA,checksum
from combo.compare import load,check
from records.verify import store

LIB_SHA='C4093C569A3C83B26587F4B9EA4C55DE9AE6E73B84A2AF9FB3FBD30E2FE0D452'
SOURCES={'86-B6':'referenceCompiled','86-B7':'referenceCompiled','90-B6':'referenceBranches'}

def decode(data):
    """Read local format 2, using the format described by CommonLibSSE REL/ID.h."""
    check(len(data)>=32,'header missing')
    version=struct.unpack_from('<6I',data)
    check(version[:5]==(2,1,6,1170,0),'library version')
    n=version[-1]
    check(data[24:24+n]==b'SkyrimSE.exe' and len(data)>=32+n,'image name')
    width,total=struct.unpack_from('<II',data,24+n)
    pos=32+n
    check(width==8 and 0<total<=len(data)-pos,'size')
    def value(previous,opcode):
        nonlocal pos
        check(0<=opcode<=7,'tag')
        if opcode==1:return previous+1
        length=(8,0,1,1,2,2,2,4)[opcode]
        check(pos+length<=len(data),'missing parameter')
        amount=int.from_bytes(data[pos:pos+length],'little')
        pos+=length
        if opcode in (2,4):return previous+amount
        if opcode in (3,5):return previous-amount
        return amount
    key=offset=0
    result={}
    for i in range(total):
        check(pos<len(data),'truncated')
        tag=data[pos]
        pos+=1
        key=value(key,tag&15)
        step=width if tag&128 else 1
        offset=step*value(offset//step,(tag>>4)&7)
        check(0<=key<=0xffffffffffffffff and 0<=offset<2**32 and key not in result,'bad entry')
        result[key]=offset
    check(pos==len(data),'trailing bytes')
    return result

def classify(positions,resolve,entries):
    counts=Counter()
    skipped=Counter()
    for pos,n in positions.items():
        check(isinstance(n,int) and n>0,'bad count')
        fn=resolve(int(pos,16))
        if fn is None:skipped['no_unwind_range']+=n
        elif fn not in entries:skipped['no_exact_id']+=n
        elif len(entries[fn])!=1:skipped['multiple_ids']+=n
        else:counts[entries[fn][0]]+=n
    check(counts.total()+skipped.total()==sum(positions.values()),'lost samples')
    return {'total':sum(positions.values()),'matched':counts.total(),'unmatched':dict(skipped),
            'top':{str(key):count for key,count in counts.most_common(45)}}

def measure(game,library):
    check(checksum(game)==GAME_SHA and checksum(library)==LIB_SHA,'input digest')
    funcs=Functions(game)
    entries=defaultdict(list)
    symbols=decode(library.read_bytes())
    for i,a in symbols.items():
        if a in funcs.ranges:entries[a].append(i)
    runs={}
    for label,source in SOURCES.items():
        folder=ROOT/'verification'/source
        name=label.split('-')[1]
        doc=load(folder/(name+'-critical.json'))
        check(doc['pid']>0 and doc['main']!=doc['loader'],'bad source')
        data={}
        for phase,row in doc['sections'].items():
            if not row.get('engine'):continue
            group=classify(row['engine'],funcs.resolve,entries)
            check(dict(row['leaf']).get(GAME,group['total'])==group['total'],'leaf total')
            data[phase]=group
        runs[label]=data
    return dict(game=GAME_SHA,library=LIB_SHA,entries=len(symbols),functions=len(funcs.ranges),
                exact_starts=len(entries),runs=runs)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('game',type=Path)
    p.add_argument('library',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    doc=measure(a.game,a.library)
    for label,data in doc['runs'].items():
        for phase,group in data.items():
            if phase not in ('input_setup','data','listeners'):continue
            print(label,phase,group['matched'],group['total'],list(group['top'].items())[:8])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    store(a.output,doc)
