"""Prepare an independent lookup experiment using the tested tkl.1 sources."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / '.local/usvfsLookup'
sys.path.insert(0,str(ROOT/'startup/mo2'))
from prepare import put, replace_once


def transform(src):
    body = '''    fs::path::iterator iter = path.begin();
    return findNode(path, iter);'''
    if src.count(body)!=2:
        raise ValueError('Wrong upstream directory tree')
    src=src.replace(body, '    return lookupDrivePath(path);')
    where='  NodePtrT findNode(const fs::path& path)\n'
    src=replace_once(src, where,
        '#if defined(USVFS_LOOKUP_TRIAL)\n'
        '  NodePtrT originalLookup(const fs::path& path)\n'
        '  {\n'+body+'\n  }\n'
        '  const NodePtrT originalLookup(const fs::path& path) const\n'
        '  {\n'+body+'\n  }\n'
        '#endif\n'+where)
    marker='  NodePtrT findNode(const fs::path& name, fs::path::iterator& iter)\n'
    insert=r'''  // Convert each absolute drive path once, keeping comparison and ownership
  // unchanged. Other root syntaxes retain the original Boost path traversal.
  NodePtrT lookupDrivePath(const fs::path& path) const
  {
    const auto& p = path.native();
    if (p.size() < 3 || p[1] != L':' || (p[2] != L'\\' && p[2] != L'/') ||
        !((p[0] >= L'A' && p[0] <= L'Z') || (p[0] >= L'a' && p[0] <= L'z'))) {
      fs::path::iterator iter = path.begin();
      return findNode(path, iter);
    }
    DecomposablePath parts(path.string());
    const NodeT* current = this;
    for (;;) {
      const auto it = current->m_Nodes.find(parts.current());
      if (it == current->m_Nodes.end())
        return {};
      if (!parts.next())
        return it->second;
      current = it->second.get().get();
    }
  }

'''
    return replace_once(src,marker,insert+marker)


def prepare():
    meta=json.loads((ROOT/'verification/mo2/package.json').read_text(encoding='utf8'))
    pkg=ROOT/'dist'/meta['archive']
    if hashlib.sha256(pkg.read_bytes()).hexdigest().upper()!=meta['sha256']:
        raise ValueError('Unexpected tkl.1 package')
    with ZipFile(pkg) as z:
        for name in z.namelist():
            if not name.startswith('source/usvfs/'):
                continue
            rel=name[len('source/usvfs/'):]
            path=SOURCE/rel
            if not path.resolve().is_relative_to(SOURCE.resolve()):
                raise ValueError(rel)
            path.parent.mkdir(parents=True,exist_ok=True)
            raw=z.read(name)
            if rel in ('src/shared/directory_tree.h','include/usvfs/usvfs_version.h','CMakeLists.txt'):
                s=raw.decode('utf8').replace('\r\n','\n')
                if rel.endswith('directory_tree.h'):
                    s=transform(s)
                elif rel.endswith('version.h'):
                    if s.count('alpha.9-tkl.1')!=2:
                        raise ValueError('Unknown input version')
                    s=s.replace('alpha.9-tkl.1','alpha.9-tkl.2')
                else:
                    s+='''
if(USVFS_LOOKUP_TEST)
    add_executable(tree_lookup "${USVFS_LOOKUP_TEST}/Lookup.cpp")
    target_link_libraries(tree_lookup PRIVATE shared shlwapi)
    target_include_directories(tree_lookup PRIVATE src/usvfs_dll)
    target_compile_definitions(tree_lookup PRIVATE USVFS_LOOKUP_TRIAL)
endif()
'''
                put(path,s)
            elif not path.exists():
                path.write_bytes(raw)
            elif path.read_bytes()!=raw:
                raise ValueError(f'Edited source: {rel}')


if __name__=='__main__':
    prepare()
