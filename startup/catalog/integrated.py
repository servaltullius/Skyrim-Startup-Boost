"""Build both startup clients from a single pinned USVFS source tree."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(HERE.parent/'ahead'))
import watched
from startup.catalog import prepare as cat
from startup.traversal import prepare as base
WORK=ROOT/'.local/integrated49'


def make():
    cat.WORK=WORK
    cat.make()
    folder=WORK/'src/usvfs_dll'
    # Compose the tree query and the directory reader without changing the
    # exports already used by MO2 or the public directory lookup behavior.
    watched.install(folder,118)
    for name,expected in PINS.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('source drift '+name)


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),cat.NAME:117,'usvfsStartupViewV2':118}:
        raise ValueError('interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


PINS={'View.h': '2ba57205e420d3ec9192cff9f373b82ef0353b99dc53909be86ef0ce6e01ac99', 'Inputs.h': 'af1ed510dc5090eda36e9b15cc774be3816501582de230c70477abcbe843ef06', 'maptracker.h': '2968a888e4b3dcc4bc35c2c40723b35c30decbec283adae1fd6835dfdec5a388'}
if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid arguments')
