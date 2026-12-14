"""Build #21 plus a private, session-only comparison of a virtual subtree."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare as base,pair
WORK=ROOT/'.local/ahead45'
NAME='usvfsStartupViewV1'


def make():
    pair.WORK=base.WORK=WORK
    pair.make()
    install(WORK/'src/usvfs_dll',NAME)


def install(dest,symbol,index=117):
    (dest/'View.h').write_bytes((HERE/'View.h').read_bytes())
    spec=dest/'startup.def'
    spec.write_text(spec.read_text()+f'    {symbol} @{index}\n',encoding='ascii')
    p=dest/'maptracker.h'
    marker='  bool empty() const noexcept'
    s=base.edit(p.read_text('utf8'),marker,r'''  bool intersectsTree(std::wstring_view root) const
  {
    std::shared_lock<std::shared_mutex> guard(m_mutex);
    for (const auto& entry : m_map) {
      const auto& key=entry.first;
      const auto n=(std::min)(key.size(),root.size());
      if (n==0 || (n<root.size() && root[n]!=L'\\') ||
          (n<key.size() && key[n]!=L'\\')) continue;
      if (::CompareStringOrdinal(root.data(),(int)n,key.data(),(int)n,TRUE)==CSTR_EQUAL)
        return true;
    }
    return false;
  }

'''+marker)
    p.write_text(s,encoding='utf8')
    p=dest/'hooks/ntdll.cpp'
    p.write_text(p.read_text('utf8')+'\n#include "../View.h"\n',encoding='utf8')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),NAME:117}:
        raise ValueError('unexpected library interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid args')
