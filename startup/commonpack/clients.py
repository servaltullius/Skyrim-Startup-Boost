"""Select only the three versioned consumers on the measured common setup."""
from pathlib import Path
import json,sys
from zipfile import ZipFile
from startup.commonpack.prepare import ROOT,DIST,STEPS,reference,prepare,digest,json_load,require
from startup.kit.portability import package

GROUPS={
    'keyword':('po3_KeywordItemDistributor.dll','KID-Startup.queries','SkyrimStartupOrdered.fast'),
    'animations':('OpenAnimationReplacer.dll','OARStartup.fastAhead','OARStartup.fastSort'),
    'forms':('SkyrimStartupForms.dll','SkyrimStartupForms.fast'),
}
ORIGINALS={'keyword':'po3_KeywordItemDistributor.dll','animations':'OpenAnimationReplacer.dll',
           'forms':'SkyPatcher.dll'}


def selection():
    config,files=reference()
    shared=package('commonLayer')
    personal=package('earlyViews')
    core=config['core']|config['extra']
    require({x:v['sha'] for x,v in shared['payload'].items()}==core|config['vfs'],
            'inconsistent shared configuration')
    require(all(shared[k]==personal[k] for k in ('mo2','runtime','required','prior','loader')),
            'incompatible deployments')
    names=[k for group in GROUPS.values() for k in group]
    require(len(set(names))==len(names)==8 and not (set(names)&core.keys()),'not independent files')
    extra={k:personal['payload'][k]['sha'] for k in names}
    require(set(ORIGINALS.values())<=personal['dependencies'].keys(),'unknown consumers')
    proof=json_load(ROOT/'verification/earlyViews/package.json')
    with ZipFile(DIST/proof['archive']) as z:
        for name,expected in extra.items():
            key='payload/'+name
            blob=z.read(key)
            require(digest(blob)==expected,'archive drift')
            files[key]=blob
    return dict(core=core,extra=extra,vfs=config['vfs'],extended=list(STEPS)),files


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('expected new local trial path')
    prepare(Path(sys.argv[1]),clients=True)
