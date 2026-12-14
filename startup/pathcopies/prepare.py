"""Reproduce only local path construction in an offline, single-thread fixture."""
from pathlib import Path
import json,hashlib
from collections import Counter

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'.local/branches89/src'
TARGET=ROOT/'.local/copies106'
PINS={'unicodestring.h':'DA4C0F27842D8379CF02E61DE8747E917ACAE66CB8FAEBBD4349EFC1A10FB15C',
      'unicodestring.cpp':'1F9DF2B6EB48CD986AFB232F0E7C4755B3B9F9B667C183684902BB41DD5A6237',
      'ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4'}


def check(ok,label):
    if not ok:
        raise ValueError(label)


def pin(relative):
    path=SOURCE/relative
    check(hashlib.sha256(path.read_bytes()).hexdigest().upper()==PINS[path.name],path.name)
    return path.read_text('utf8')


def count(doc):
    check(doc['main']!=doc['loader'],'wrong timeline')
    check(sum(x['n'] for x in doc['rows'])==doc['calls'],'incomplete count')
    result=Counter()
    for x in doc['rows']:
        if x['operation']!='create':
            continue
        check(x['n']>0 and x['thread'] in ('main','worker'),'invalid source')
        result['calls']+=x['n']
        result['mapped_calls']+=x['n']*int(x['route'].startswith('mapped_'))
        result['timed']+=x['timed']
        result['wall_us']+=x['us']
        result['native_us']+=x['inside_us']
        if x['thread']=='worker' and x['route']=='mapped_top' and x['result']=='success':
            result['loader_top']+=x['n']
    check(0<result['loader_top']<=result['mapped_calls']<=result['calls'],'missing sample')
    return {k:round(v,1) for k,v in result.items()}


def render():
    head=pin('shared/unicodestring.h')
    code=pin('shared/unicodestring.cpp')
    nt=pin('usvfs_dll/hooks/ntdll.cpp')
    part=head[head.index('namespace usvfs'):head.index('template <>')]
    part=part.replace('  friend struct ::std::formatter<UnicodeString, char>;','')
    return '\n'.join([head[:head.index('#pragma once')],part,
        code[code.index('namespace usvfs'):],'using usvfs::UnicodeString;',
        nt[nt.index('template <typename T>\nusing unique_ptr_deleter'):nt.index('HandleTracker& ntdllHandleTracker')],
        nt[nt.index('RedirectionInfo applyReroute(const usvfs::CreateRerouter'):nt.index('struct FindCreateTarget')],
        nt[nt.index('unique_ptr_deleter<OBJECT_ATTRIBUTES>\nmakeObjectAttributes'):nt.index('DLLEXPORT NTSTATUS WINAPI usvfs::hook_NtQueryInformationByName')]])


def main():
    stats={r:count(json.loads((ROOT/f'verification/resolvedCalls/{r}.json').read_text('utf8'))) for r in ('B3','B4')}
    TARGET.mkdir(exist_ok=True)
    h=TARGET/'original.inl'
    contents=render()
    if h.exists():
        check(h.read_text('utf8')==contents,'previously edited fixture')
    else:
        with h.open('x',encoding='utf8',newline='\n') as f:
            f.write(contents)
    print(json.dumps(stats))


if __name__=='__main__':
    main()
