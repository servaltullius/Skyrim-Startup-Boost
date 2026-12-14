"""Stage a separate USVFS build with one process-local context lock experiment."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.branches import prepare as branches
from startup.traversal.prepare import edit

WORK=ROOT/'.local/context99'
PINS={'hookcontext.cpp':'5CDF74119CD2A1A805B32422BDBB46AE330DD8DDC397EA20F8CDFCD2E362AC68',
      'Report.inl':'F9C281B982994AC2092052ABC5B1FE3987648D7D676FE9CC1A84A3178A6AC91E',
      'hookcontext.h':'2362C7C95CBA461D31EC9F77565E55851FC331EC63F1E6D22F28E0226469EA7E'}


def local_context(text):
    s=edit(text,'#include "hookcontext.h"','#include "hookcontext.h"\n#include "ContextGate.h"')
    s=edit(s,'  s_Instance = this;', '''  ::startup::context::initialize(module);
  s_Instance = this;''')
    for enter,leave,shared in [('enterRead(100)','leaveRead()','false'),('enterWrite(100)','leaveWrite(100)','true')]:
        marker='  s_Instance->m_Tree.'+enter+';'
        s=edit(s,'  s_Instance->m_Mutex.wait(200);\n'+marker,
               '  ::startup::context::choice().enter(s_Instance->m_Mutex,'+shared+');\n'+marker)
        marker='  instance->m_Tree.'+leave+';'
        s=edit(s,marker+'\n  instance->m_Mutex.signal();',
               marker+'\n  ::startup::context::choice().leave(instance->m_Mutex);')
    return s


def extra_report(text):
    s=edit(text,'#include "Storage.h"','#include "Storage.h"\n#include "ContextGate.h"')
    return edit(s,'    const auto bstat=branches::session.stop();','''    const auto bstat=branches::session.stop();
    auto& gate=::startup::context::choice();
    const auto cg=gate.snapshot();
    log->info("STARTUPCONTEXT1 {} {} {} {} {} {} {} {} {}",pid,
              int(gate.wanted()),int(gate.active()),::startup::context::Gate::spin,
              cg.reads,cg.writes,cg.leaves,cg.depth,cg.peak);''')


def build():
    if WORK.exists() or WORK.is_symlink():raise ValueError('missing clean checkout')
    branches.WORK=WORK
    branches.build()
    folder=WORK/'src/usvfs_dll'
    for name,pin in PINS.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest().upper()!=pin:
            raise ValueError('unexpected input '+name)
    for name,update in [('hookcontext.cpp',local_context),('Report.inl',extra_report)]:
        path=folder/name
        path.write_text(update(path.read_text(encoding='utf8')),encoding='utf8')
    (folder/'ContextGate.h').write_bytes((HERE/'ContextGate.h').read_bytes())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        branches.scratch.integrated.WORK=WORK
        branches.scratch.integrated.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
