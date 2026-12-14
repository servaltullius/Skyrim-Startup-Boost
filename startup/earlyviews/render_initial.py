"""Generate an isolated controller bound to the specific private USVFS build."""
from pathlib import Path
import argparse, json
from startup.shareddirs.key_parts import script as parent, DLL, HERE, render, checksum, regular

PIN='e78ad448419b3f4740419af4934a948401771f1b99fab3f05fb4895556a104ad'


def script(options):
    prior=parent(options)
    expected=("SNAPSHOT_DLL="+repr(DLL)).encode('ascii')
    if prior.count(expected)!=1 or prior.count(DLL.encode('ascii'))!=1:
        raise ValueError('unrecognized template')
    new=prior.replace(expected,("SNAPSHOT_DLL="+repr(PIN)).encode('ascii'))
    compile(new,'StartupCatalog.py','exec')
    return new


def create(**kwargs):
    build=regular(HERE.parents[1]/'.local/earlyViews128/lib/usvfs_x64.dll')
    if checksum(build)!=PIN:raise ValueError('different binary')
    original=render.script
    try:
        render.script=script
        return render.create(**kwargs)
    finally:
        render.script=original


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        cli.add_argument(key,type=Path)
    cli.add_argument('--audit',action='store_true')
    print(json.dumps(create(**vars(cli.parse_args()))))
