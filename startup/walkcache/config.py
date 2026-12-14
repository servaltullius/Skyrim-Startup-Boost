"""Generate CRDW settings for a new local study. Never modify a user's INI."""
from pathlib import Path
import hashlib, re,sys


def material(source,directory,mode):
    if mode not in (b'CACHE',b'LOAD'):raise ValueError('Only explicit settings')
    where=directory.as_posix()+'/'
    if not directory.is_absolute() or not where.isascii() or any(c in where for c in ';\r\n\x00') or len(where)>200:
        raise ValueError('Unsafe cache directory')
    if not re.search(br'(?m)^ShowPopUp=b:false\r?$',source):
        raise ValueError('Unexpected prompt setting')
    if source.count(b'Mode=s:ACCELERATE')!=1 or source.count(b'CacheDirectory=s:Data/SKSE/Plugins/')!=1:
        raise ValueError('Unexpected source')
    return source.replace(b'Mode=s:ACCELERATE',b'Mode=s:'+mode).replace(
                b'CacheDirectory=s:Data/SKSE/Plugins/',b'CacheDirectory=s:'+where.encode())


def prepare(source,base):
    if base.exists():raise FileExistsError(base)
    if not base.is_absolute() or base.resolve()!=base:raise ValueError('real path required')
    original=source.read_bytes()
    base.mkdir()
    for folder in ('first','second'):
        directory=base/folder
        directory.mkdir()
        for mode in (b'CACHE',b'LOAD'):
            data=material(original,directory,mode)
            out=base/(folder+'-'+mode.decode()+'.ini')
            with out.open('xb') as f:f.write(data)
            print(out.name,hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
