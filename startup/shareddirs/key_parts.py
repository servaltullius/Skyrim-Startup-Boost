"""Attribute catalog invalidations without collecting paths, settings, or names."""
from pathlib import Path
import argparse, json
from startup.shareddirs.render_auto import script as parent, DLL, HERE, render, checksum, regular, edit

FIELDS=('version','roots','scanner','inventory','files','preferences','order','loader')


def extend(raw):
    source=raw.decode('utf-8')
    anchor='    key=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()'
    source=edit(source,anchor,anchor+"""
    if options['audit']:
        result['_parts']={n:hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
            for n,value in zip("""+repr(FIELDS)+""",params)}""")
    old="            exclusive(base/('reuse-'+str(os.getpid())+'.json'),json.dumps(details).encode('ascii'))"
    source=edit(source,old,"            details['parts']=result['_parts']\n"+old)
    compile(source,'StartupCatalog.py','exec')
    return source.encode('utf8')


def script(options):
    return extend(parent(options))


def create(**kwargs):
    build=regular(HERE.parents[1]/'.local/dirshare104b/lib/usvfs_x64.dll')
    if checksum(build)!=DLL:raise ValueError('different binary')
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
