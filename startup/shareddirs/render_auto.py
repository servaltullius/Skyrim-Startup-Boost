"""Render a profile-specific catalog with two-generation validation. No trial switches."""
from pathlib import Path
import argparse,json
from startup.shareddirs.render import HERE,REFERENCE,edit,original,render,checksum,regular

DLL='5c319c3b9b375aa235c370957c2e37d5f9eef971e0ad91eab453994486323b66'


def script(options):
    if options is not None and (options['sha256']!=REFERENCE or not options['audit']):
        raise ValueError('unsupported scanner or settings')
    text=original(options).decode('utf8')
    source=(HERE/'candidate.py').read_text('utf8')
    require=source.split('\ndef dir_inventory(',1)
    if len(require)!=2:raise ValueError('adapter format')
    auto=(HERE/'auto.py').read_text('utf8')
    adapter=require[0]+'\nSNAPSHOT_DLL='+repr(DLL)+'\nSNAPSHOT_EXE='+repr(REFERENCE)+'\n'+auto
    text=edit(text,'def fingerprint(org,options,runner=inventory):',
              adapter+'\n\ndef disk_key(org,options,runner=inventory):')
    text=edit(text,"json.dumps(dict(key=key,files=files))",
              "json.dumps(dict(key=key,files=files,snapshot=r['inventory'].get('_snapshot')))")
    if 'selection' in text or 'from startup.' in text or text.count('def fingerprint(')!=1:
        raise ValueError('trial dependency')
    compile(text,'StartupCatalog.py','exec')
    return text.encode('utf8')


def create(**kwargs):
    build=regular(HERE.parents[1]/'.local/dirshare104b/lib/usvfs_x64.dll')
    if checksum(build)!=DLL:raise ValueError('different binary')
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
