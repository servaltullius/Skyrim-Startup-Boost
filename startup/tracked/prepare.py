"""Keep the original read when a launch contains a conflicting deletion."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.paths import prepare as parent
from startup.traversal import prepare as base
WORK=ROOT/'.local/tracked44'


def make():
    parent.WORK=WORK
    parent.make()
    dest=WORK/'src/usvfs_dll'
    (dest/'Tracked.h').write_bytes((HERE/'Tracked.h').read_bytes())
    p=dest/'Session.h'
    s=p.read_text('utf8')
    s=s[:s.index('inline bool redirected(')]+s[s.index('inline BOOL update('):]
    p.write_text(s.replace('STARTUPPATH','STARTUPTRACK'),encoding='utf8')
    p=dest/'hooks/ntdll.cpp'
    s=p.read_text('utf8')
    i=s.index('FastNtRerouteResult tryFastNtReroute(')
    j=s.index('RedirectionInfo applyReroute(',i)
    body=s[i:j]
    body=base.edit(body,'startup::paths::Api api)','startup::paths::Api api,\n                                     const usvfs::HookCallContext& call)')
    body=base.edit(body,'    check.add(measure::afterDelete);','''    check.add(measure::afterDelete);
    if(measure::selectExisting(ObjectAttributes,st,call,api,check))
      return FastNtRerouteResult::Redirected;''')
    # This test changes only the branch formerly blocked by the tracker.
    k=body.index('        if (node->data().linkTarget.empty() ||')
    end=body.index('      st.usOut.Length',k)
    body=body[:k]+'''        return FastNtRerouteResult::Fallback;
      }
'''+body[end:]
    body=body.replace('check.add(measure::unmapped); ','')
    for n in ['ineligible','sourceReject','directory','physical','negative']:
        body=body.replace('check.add(measure::'+n+');','')
    s=s[:i]+s[j:]
    begin=s.index('int NextDividableBy(')
    s=s[:begin]+'#include "../Tracked.h"\n\n'+body+s[begin:]
    for api in ['openExisting','createExisting','basicInfo','fullInfo']:
        x=', st, startup::paths::'+api
        s=base.edit(s,x+');',x+', callContext);')
    p.write_text(s,encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        parent.WORK=WORK
        parent.verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid args')
