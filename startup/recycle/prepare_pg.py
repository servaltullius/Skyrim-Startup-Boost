"""Create only the time-bounded PGLite integration outside its checkout."""
import hashlib
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.patterns.prepare import once,prepare

PIN='2B1C4DD922C67754971894BFE1C017650D74F2079D7659CF924ED97F83BC9173'


def phase(key,call,capture):
    return ('::startup::reuse::phase("'+key+'", ['+capture+'] { '+call+' },\n'
            '        [](auto... x){ Logger::info("StartupReuse1'+' {}'*18+'",x...); });')


def render(s):
    s=once(s,'#include "Runtime.hpp"','#include "Runtime.hpp"\n#include "Phase.h"')
    s=once(s,'    runtime.onDataLoaded();','    '+phase('pgData','runtime.onDataLoaded();','&runtime'))
    return once(s,'            registerFacegenStreams();\n            facegenMs = lap();',
              '            '+phase('pgFace','registerFacegenStreams();','this')+'\n            facegenMs = lap();')


def generate(repo,dest):
    original=repo/'PGLite/src/Runtime.cpp'
    if hashlib.sha256(original.read_bytes()).hexdigest()!=PIN.lower():raise ValueError('unexpected PGLite version')
    prepare(repo,dest)
    content=render(original.read_text('utf-8'))
    path=dest/'Runtime.cpp'
    if not path.exists():
        with path.open('x',encoding='utf-8',newline='\n') as out:out.write(content)
    if content!=path.read_text('utf-8'):raise ValueError('previously edited integration')
    print(hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':
    if len(sys.argv)!=3:raise ValueError('need upstream checkout and generated directory')
    generate(*[Path(a).resolve() for a in sys.argv[1:]])
