"""Build the standalone paired add-on from the same sources used in the trial."""
from pathlib import Path
from startup.kit.manage import digest,require
from startup.walkcache.addon import canonical,HELPER
from startup.walkcache.build_addon import build_data,manager
from startup.meta.paired import METASRC
HERE=Path(__file__).resolve().parent


def reading_template():
    data=(HERE/'ReadAhead.py').read_text('utf8')+'\n\n'+(HERE/'TrialPlugin.py').read_text('utf8')
    require(data.count('TRIAL = None')==1,'reader template')
    return data.encode('utf8')


def require_matching_vfs(payload,addon):
    import json
    manifest=addon['catalog.json']
    pin=digest(manifest)
    require(json.loads(manifest)['tested']['usvfs_x64.dll']==digest(payload),
            'companion does not target the packaged VFS')
    require(addon['catalog.py'].splitlines().count(("ADDON_PIN='"+pin+"'").encode('ascii'))==1,'companion catalog pin')


def paired_data(tested,binary,*,catalog_template=None):
    import json
    files=build_data(tested,binary)
    manifest=json.loads(files['catalog.json'])
    if catalog_template is not None:
        from startup.walkcache.addon import TEMPLATE
        require(catalog_template.count(b'SETTINGS = None')==1 and b'from startup.' not in catalog_template,
                'standalone catalog template')
        compile(catalog_template,'StartupCatalog.py','exec')
        files[TEMPLATE]=catalog_template
        manifest['files'][TEMPLATE]=digest(catalog_template)
    files[METASRC]=reading_template()
    manifest['files'][METASRC]=digest(files[METASRC])
    require(digest(binary)==manifest['files'][HELPER],'inventory helper')
    files['catalog.json']=canonical(manifest)
    code=manager(digest(files['catalog.json'])).decode('utf8')
    pair=(HERE/'paired.py').read_text('utf8')
    pair=pair[pair.index('METADATA='):]
    require(code.count('installer=CatalogInstall(')==1 and code.count('def main():')==1,'catalog manager')
    code=code.replace('installer=CatalogInstall(','installer=PairedInstall(')
    code=code.replace('def main():',pair+'\n\ndef main():')
    require('from startup.' not in code,'paired dependencies')
    compile(code,'catalog.py','exec')
    files['catalog.py']=code.encode('utf8')
    return files
