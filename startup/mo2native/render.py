"""Bind the catalog to the new public directory API for the local comparison."""
from pathlib import Path
import argparse, json
from startup.earlyviews.render import PIN as PRIOR
from startup.moactivity.render import create, script as parent

VFS='explicitFolders140'
PIN='945e308d4958830dde035cf369a05ebe46864d248fff47094828269d7849fa43'


def script(options):
    body=parent(options)
    if body.count(PRIOR.encode('ascii'))!=1:
        raise ValueError('catalog binding changed')
    payload=body.replace(PRIOR.encode('ascii'),PIN.encode('ascii'))
    compile(payload,'StartupCatalog.py','exec')
    return payload


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        cli.add_argument(key,type=Path)
    cli.add_argument('--audit',action='store_true')
    print(json.dumps(create(script_factory=script,build_folder=VFS,pin=PIN,**vars(cli.parse_args()))))
