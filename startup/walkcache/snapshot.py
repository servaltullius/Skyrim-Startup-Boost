"""Conservative private cross-check for a portable MO2 run.

Uses directory names, file names and lengths, as consumed by CRDW 1.1.5.
Walks the physical roots of this portable layout, including displaced files.
It is a test check. It does not attempt to reconstruct MO2 path precedence.
"""
from pathlib import Path
import hashlib,json,os,stat,sys,time


def digest(folder,profile,roots):
    start=time.monotonic()
    if not profile or profile in ('.','..') or Path(profile).name!=profile:
        raise ValueError('profile')
    if not roots or any(not n.isascii() or not n.replace('_','').replace('-','').isalnum() for n in roots):
        raise ValueError('root set')
    roots={n.casefold() for n in roots}
    table=folder/'profiles'/profile/'modlist.txt'
    original=table.read_bytes()
    enabled=[s[1:] for s in original.decode('utf-8-sig').splitlines()
             if s.startswith('+') and not s.lower().endswith('_separator')]
    if not enabled or any(not s or s in ('.','..') or Path(s).name!=s for s in enabled):
        raise ValueError('invalid MO2 mod folder')
    h=hashlib.sha256()
    h.update(original)
    n,m=0,0
    def checked(st):
        if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('linked paths require separate validation')
    def walk(base):
        nonlocal n,m
        with os.scandir(base) as entries:
            for item in sorted(entries,key=lambda e:e.name):
                info=item.stat(follow_symlinks=False)
                checked(info)
                h.update(item.name.encode('utf8')+b'\0')
                if stat.S_ISDIR(info.st_mode):
                    h.update(b'D')
                    m+=1
                    walk(item.path)
                elif stat.S_ISREG(info.st_mode):
                    h.update(b'F'+info.st_size.to_bytes(8,'little'))
                    n+=1
                else:raise ValueError('non-regular resource')
        h.update(b'\0')
    bases=[folder/'Stock Game'/'Data',*(folder/'mods'/name for name in enabled),folder/'overwrite']
    for base in bases:
        checked(base.lstat())
        h.update(str(base).encode('utf8')+b'\0')
        def choose(where):
            with os.scandir(where) as entries:
                for item in sorted(entries,key=lambda e:e.name):
                    if item.name.casefold() in roots:
                        checked(item.stat(follow_symlinks=False))
                        h.update(item.name.encode('utf8')+b'\0')
                        walk(item.path)
        choose(base)
        rd=base/'Root'/'Data'
        if rd.exists():
            checked(rd.parent.lstat())
            checked(rd.lstat())
            h.update(b'Root/Data\0')
            choose(rd)
    if not n or table.read_bytes()!=original: raise ValueError('invalid inventory')
    return dict(stamp=h.hexdigest(),files=n,subfolders=m,enabled=len(enabled),elapsed=round(time.monotonic()-start,6))


if __name__=='__main__':
    print(json.dumps(digest(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])))
