"""Bind the isolated trial's mapper to the pinned export and inventory tool."""
from pathlib import Path
import argparse
import json
from startup.walkcache import render_mapper as render
from startup.walkcache.mapper import checksum,regular
from startup.traversal.prepare import edit

HERE=Path(__file__).resolve().parent
REFERENCE='4866244545a11b8667ba26aaf81607a04bf8354b729f1336723553afee527095'
original=render.script


def script(options,digest):
    if not options['audit'] or options['sha256']!=REFERENCE:raise ValueError('trial only')
    source=original(dict(options,snapshot_dll=digest)).decode('utf8')
    adapter=(HERE/'candidate.py').read_text('utf8')
    source=edit(source,'def fingerprint(org,options,runner=inventory):',
                adapter+'\n\ndef fingerprint(org,options,runner=dir_inventory):')
    compile(source,'StartupCatalog.py','exec')
    return source.encode('utf8')


def create(*,entries=False,**kwargs):
    branch='entries108' if entries else 'dirshare104b'
    digest=checksum(regular(HERE.parents[1]/'.local'/branch/'lib/usvfs_x64.dll'))
    try:
        render.script=lambda options:script(options,digest)
        return render.create(**kwargs)
    finally:
        render.script=original


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--audit',action='store_true')
    parser.add_argument('--entries',action='store_true')
    print(json.dumps(create(**vars(parser.parse_args()))))
