"""Package only our MO2 plugin, native inventory and lifecycle manager."""
from pathlib import Path
import ast
import sys
from io import BytesIO
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from statistics import mean
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import write_once, digest, sha, require, json_load
from startup.walkcache.addon import FILE,HELPER,TEMPLATE,canonical
from startup.walkcache.render_mapper import script

SRC=Path(__file__).resolve().parent
KIT=SRC.parent/'kit'
EVIDENCE=ROOT/'verification/mapper'
PRIVATE=ROOT/'.local'
TRIAL=PRIVATE/'verifiedTrial'


def manager(pin):
    src=(SRC/'addon.py').read_text('utf-8')
    core=(KIT/'manage.py').read_text('utf-8').split('class Kit:')[0]
    core=core.split("PIN='REPLACE_WITH_MANIFEST_DIGEST'",1)
    require(len(core)==2,'manager format')
    core=core[0].split('HERE=')[0]+'\n'+core[0].split('HERE=')[1].split('\n',1)[1]+core[1]
    mat=(SRC/'config.py').read_text('utf-8').split('def material(',1)[1].split('def prepare(',1)[0]
    imports=src[src.index('from startup.kit.manage'):src.index('ADDON_PIN=')]
    require(src.count('CATALOG_MANIFEST_DIGEST')==1,'manager marker')
    merged=core+'\n\ndef material('+mat+'\n'+src.replace(imports,'').replace('CATALOG_MANIFEST_DIGEST',pin)
    require('from startup.' not in merged,'external imports')
    compile(merged,'catalog.py','exec')
    return merged.encode('utf-8')


def script_settings(source):
    found=[n.value for n in ast.parse(source).body if isinstance(n,ast.Assign)
           and len(n.targets)==1 and getattr(n.targets[0],'id',None)=='SETTINGS']
    require(len(found)==1,'template marker')
    return ast.literal_eval(found[0])


def commands():
    for name in ('검사','적용','확인','복원'):
        p=name+'.cmd'
        raw=(KIT/p).read_bytes().replace(b'manage.py',b'catalog.py').replace(b' --photos',b'')
        require(raw.count(b'catalog.py')==2 and b'manage.py' not in raw,'command')
        yield p,raw


def package_inputs(trial):
    original=json_load(trial/'before.json')
    verified=json_load(trial/'mapper.json')
    meta={p:original['control'][p] for p in ('SkyrimSE.exe','ModOrganizer.exe','CRDW.dll','CRDW.ini')}
    meta['usvfs_x64.dll']=json_load(trial/'B1/session.json')['usvfs_hash']
    rendered=(trial/'held'/FILE).read_bytes()
    example=script_settings(rendered)
    require(digest(rendered)==verified['script'].upper() and script(example)==rendered,'changed mapper')
    require(sha(PRIVATE/'Inventory63.exe')==verified['inventory'].upper()==example['sha256'].upper(),
            'inventory proof')
    require(example['ini'].upper()==meta['CRDW.ini'],'config')
    return meta


def build_data(tested,inventory):
    files={TEMPLATE:script(None),HELPER:inventory}
    raw=canonical(dict(version=1,tested=tested,files={n:digest(f) for n,f in files.items()}))
    files['catalog.json']=raw
    files['catalog.py']=manager(digest(raw))
    files.update(commands())
    return files


def archive(files):
    out=BytesIO()
    with ZipFile(out,'w') as z:
        for name,data in sorted(files.items()):
            i=ZipInfo(name,(2026,12,13,0,0,0))
            i.compress_type=ZIP_DEFLATED
            z.writestr(i,data)
    raw=out.getvalue()
    with ZipFile(BytesIO(raw)) as z:
        require({k:z.read(k) for k in z.namelist()}==files,'archive')
    return raw


def pack():
    measurements=json_load(EVIDENCE/'comparison.json')
    runs=measurements['runs']
    require([x['mapper']['mode'] for x in runs]==['CACHE','CACHE','off','LOAD','LOAD','off','off','LOAD']
            and runs[-1]['save']['frames']>200,'real launches and save required')
    effect=json_load(EVIDENCE/'effect.json')['mo_to_ready']
    require(mean(effect['automatic'])<mean(effect['base']),'no improvement')
    tested=package_inputs(TRIAL)
    files=build_data(tested,(PRIVATE/'Inventory63.exe').read_bytes())
    require(measurements['mapper']==json_load(TRIAL/'mapper.json'),'proof')
    files['README.md']=(SRC/'ADDON.md').read_bytes()
    raw=archive(files)
    require(raw==archive(files),'not repeatable')
    h=digest(raw)
    path=ROOT/'dist'/('StartupCatalog-63-Personal-'+h[:10]+'.zip')
    if not path.exists():write_once(path,raw)
    require(sha(path)==h,'different package')
    info=dict(archive=path.name,size=len(raw),sha256=h,manifest=digest(files['catalog.json']))
    (EVIDENCE/'package.json').write_bytes(canonical(info))
    print(info)


if __name__=='__main__':
    pack()
