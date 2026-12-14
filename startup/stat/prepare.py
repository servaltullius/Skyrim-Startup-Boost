"""Count physical-write invalidations without using previously invalidated metadata."""
from pathlib import Path
import sys, hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare as base, pair
WORK=ROOT/'.local/measure38'


def make():
    pair.WORK=base.WORK=WORK
    pair.make()
    dst=WORK/'src/usvfs_dll'
    (dst/'Measure.h').write_bytes((HERE/'Measure.h').read_bytes())
    p=dst/'fast_runtime.h'
    s=p.read_text(encoding='utf8')
    s=base.edit(s,'#include "hookcontext.h"','#include "hookcontext.h"\n#include "Measure.h"')
    pos=s.index('class MappedSourceRootFilter')
    key='    if (snap->hasNonAsciiRoot) {'
    s=s[:pos]+base.edit(s[pos:],key,key+'\n      ++::startup::statprobe::unknownRoot;')
    key='    ctx->redirectionTable().bumpStatDirtyEpoch();'
    s=base.edit(s,key,key+'''
    if(wasRerouted)++::startup::statprobe::routed;
    else ++::startup::statprobe::physical;''')
    key='        ctx->redirectionTable().bumpPhysicalWriteStatEpoch();'
    s=base.edit(s,key,'''        ::startup::statprobe::track(physicalPathW,ctx->redirectionTable().physicalWriteStatEpoch());
'''+key)
    p.write_text(s,encoding='utf8')
    p=dst/'hooks/directory_scan.cpp'
    s=p.read_text(encoding='utf8')
    key='  StartupCost::add(StartupCost::folder_snapshot);'
    s=base.edit(s,key,key+'''
  ::startup::statprobe::observed(context->redirectionTable().physicalWriteStatEpoch(),allowCachedStat);''')
    key='    if (allowCachedStat) {\n      subNode->data().stat.tryRead(childStat);\n    }'
    s=base.edit(s,key,key+'''
    usvfs::CachedFileStat observedStat{};
    const bool observedValid=subNode->data().stat.tryRead(observedStat);
    ::startup::statprobe::entry(observedValid,observedStat.attributes);''')
    p.write_text(s,encoding='utf8')
    p=dst/'Cost.h'
    s='#include "Measure.h"\n'+p.read_text(encoding='utf8')
    key='            log->info("STARTUPCOST1'
    s=base.edit(s,key,'            ::startup::statprobe::report(log);\n'+key)
    p.write_text(s,encoding='utf8')


def verify():
    binary=WORK/'lib/usvfs_x64.dll'
    if base.symbols(binary)!=base.exports():raise ValueError('VFS binary interface changed')
    print(hashlib.sha256(binary.read_bytes()).hexdigest().upper())

if __name__=='__main__':
    if '--verify' in sys.argv: verify()
    else: make()
