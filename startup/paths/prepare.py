"""Measure which paths in a closed MO2 launch fall out of the fast UTF-8 routing."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare as base,pair
WORK=ROOT/'.local/paths43'
NAME='usvfsStartupPathsV1'


def change(s):
    edit=base.edit
    s=edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../Session.h"')
    start=s.index('FastNtRerouteResult tryFastNtReroute(')
    stop=s.index('RedirectionInfo applyReroute(',start)
    part=s[start:stop]
    part=edit(part,'FastNtRerouteState& st)','FastNtRerouteState& st, startup::paths::Api api)')
    part=edit(part,'  using namespace usvfs;', '''  using namespace usvfs;
  namespace measure=startup::paths;
  measure::Observe check(api);''')
    part=edit(part,''' ||
      !k32DeleteTracker.empty()) {''',''') {
    check.add(measure::ineligible);
    return FastNtRerouteResult::Fallback;
  }
  if (!k32DeleteTracker.empty()) {
    check.add(measure::afterDelete);''')
    part=part.replace('return FastNtRerouteResult::NotVirtual;', 'check.add(measure::unmapped); return FastNtRerouteResult::NotVirtual;')
    part=edit(part,'utf8Len, origEndsWithSlash)) {','utf8Len, origEndsWithSlash)) {\n      check.add(measure::sourceReject);')
    part=edit(part,'if (fallbackOnDirectory && node->isDirectory()) {','if (fallbackOnDirectory && node->isDirectory()) {\n        check.add(measure::directory);')
    part=edit(part,'''                                    std::size(st.outWBuf), outWlen)) {
        return FastNtRerouteResult::Fallback;
      }''','''                                    std::size(st.outWBuf), outWlen)) {
        if (node->data().linkTarget.empty() ||
            !measure::redirected(check, ObjectAttributes->ObjectName->Buffer, inWlen,
                                origEndsWithSlash, target, node->isDirectory(),
                                st.outWBuf, std::size(st.outWBuf), outWlen)) {
          return FastNtRerouteResult::Fallback;
        }
        // This class always used to hit the live filesystem. The shortcut only
        // avoids converting the same names and looking them up a second time.
        st.hasStat = false;
      } else { check.add(measure::ascii); }''')
    part=edit(part,'    if (allowAbsentShortcut) {','    check.add(measure::physical);\n    if (allowAbsentShortcut) {')
    part=edit(part,'        return FastNtRerouteResult::KnownAbsent;', '        check.add(measure::negative);\n        return FastNtRerouteResult::KnownAbsent;')
    s=s[:start]+part+s[stop:]
    for func,api in [('NtOpenFile','openExisting'),('NtCreateFile','createExisting'),
                     ('NtQueryAttributesFile','basicInfo'),('NtQueryFullAttributesFile','fullInfo')]:
        i=s.index('NTSTATUS WINAPI usvfs::hook_'+func+'(')
        j=s.index('tryFastNtReroute(ObjectAttributes',i)
        k=s.index(', st);',j)
        if k-j>80:raise ValueError(func)
        s=s[:k]+', st, startup::paths::'+api+');'+s[k+6:]
    if s.count('tryFastNtReroute(')!=5:raise ValueError('unexpected path call sites')
    return s


def make():
    pair.WORK=base.WORK=WORK
    pair.make()
    dest=WORK/'src/usvfs_dll'
    for name in ('Session.h','LocalTarget.h'):
        (dest/name).write_bytes((HERE/name).read_bytes())
    spec=dest/'startup.def'
    spec.write_text(spec.read_text()+'    '+NAME+' @117\n',encoding='ascii')
    p=dest/'hooks/ntdll.cpp'
    p.write_text(change(p.read_text('utf8')),encoding='utf8')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),NAME:117}:
        raise ValueError('unexpected library interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid arguments')
