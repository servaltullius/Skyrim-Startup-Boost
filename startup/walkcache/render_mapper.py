"""Render a standalone, profile-bound MO2 mapper using a pre-built local binary."""
from pathlib import Path
import argparse
import json
import hashlib
from startup.walkcache.mapper import regular,checksum,PROVIDER
from startup.walkcache.config import material

SRC=Path(__file__).resolve().parent


def script(options):
    include=(
        'from startup.walkcache.config import material\n'
        'from startup.walkcache.inspect_cache import equivalent, scan')
    code=(SRC/'mapper.py').read_text('utf8')
    embedded='\n\n'.join((SRC/name).read_text('utf8').split("if __name__==",1)[0]
                         for name in ('config.py','inspect_cache.py'))
    if code.count(include)!=1 or code.count('SETTINGS = None')!=1:raise ValueError('renderer inputs')
    code=code.replace(include,embedded).replace('SETTINGS = None','SETTINGS = '+ascii(options))
    compile(code,'StartupCatalog.py','exec')
    return code.encode('utf8')


def create(folder,profile,game,provider,config,exe,storage,output,log,audit=False):
    for d in (folder,profile,game,storage):
        regular(d,True)
    if not (profile.parent==folder/'profiles' and provider.name.lower()=='crdw.dll'
            and config.name.lower()=='crdw.ini' and checksum(provider)==PROVIDER):
        raise ValueError('unsupported profile or provider')
    if any(storage.iterdir()):raise FileExistsError(storage)
    if log.name.lower()!='crdw.log':raise ValueError('expected CRDW log')
    regular(log.parent,True)
    material(regular(config).read_bytes(),storage/'trees'/('0'*64)/'two'/'list',b'LOAD')
    profile_options=dict(instance=str(folder),profile=str(profile),game=str(game),binary=str(exe),storage=str(storage),
                         ini=checksum(config),sha256=checksum(exe),log=str(log),max_versions=2,audit=audit)
    raw=script(profile_options)
    with output.open('xb') as f:f.write(raw)
    return dict(script=hashlib.sha256(raw).hexdigest(),inventory=checksum(exe))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('folder','profile','game','provider','config','exe','storage','output','log'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--audit',action='store_true')
    print(json.dumps(create(**vars(parser.parse_args()))))
