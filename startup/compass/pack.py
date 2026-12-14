"""Bundle the exact locally tested CNO binary, dependency notices and upstream credits."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from prepare import CNO, LIB, VR, W

BASE=W.parents[1]
DLL='CompassNavigationOverhaul.dll'
TARGET='SKSE/Plugins/'+DLL
REPORT=BASE/'verification/compass'


def checked(file):
    return hashlib.sha256(file.read_bytes()).hexdigest().upper()


def package(report):
    binary=W/'out/plugin'/DLL
    digest=checked(binary)
    rows=[r for r in report['runs'] if r['compass']==digest]
    if not rows or not any(r['hud']['After replacing:'] and
                           r['hud']['Finished loading HUD patches'] and
                           r['devbench'].get('save',{}).get('playerLoaded') for r in rows):
        raise ValueError('No matching in-game compass and save validation for this DLL')
    originals={r['compass'] for r in report['runs'] if r['compass']!=digest}
    if len(originals)!=1 or None in originals:
        raise ValueError('No unique reference')
    original=next(iter(originals))
    licenses={'CompassNavigationOverhaul':W/'upstream/plugin/LICENSE',
              'CommonLibSSE':W/'upstream/common/LICENSE','OpenVR':W/'OpenVR-LICENSE.txt'}
    for dep in ('directxmath','directxtk','spdlog','fmt','rapidcsv','xbyak'):
        licenses[dep]=W/'vcpkg_installed/x64-windows-static-md/share'/dep/'copyright'
    body=f"""Compass Navigation Overhaul 2.2.0 by alexsylex
Local test build for Skyrim SE 1.6.1170.
Requires the original mod and its prerequisites including Infinity UI.
Only the six-second startup sleep in source/main.cpp was removed.
Install as a separate MO2 override with higher priority than the original.
Disable the override to restore the original. Do not combine with other replacement DLLs.
Tested original SHA256 {original}
This build SHA256 {digest}
https://github.com/alexsylex/CompassNavigationOverhaul/tree/{CNO}
https://github.com/alandtse/CommonLibVR/tree/{LIB}
https://github.com/ValveSoftware/openvr/tree/{VR}
"""
    data={TARGET:binary.read_bytes(),
          'Docs/CompassStartup/README.txt':body.encode('utf8')}
    for key,file in licenses.items():
        data['Docs/CompassStartup/'+key+'-LICENSE.txt']=file.read_bytes()
    filename=BASE/'dist'/f'CNO-2.2.0-Startup-Test-{digest[:8]}-MO2.zip'
    filename.parent.mkdir(exist_ok=True)
    with ZipFile(filename,'x') as archive:
        for key,blob in data.items():
            archive.writestr(ZipInfo(key),blob,compress_type=ZIP_DEFLATED)
    with ZipFile(filename) as archive:
        if archive.namelist()!=list(data) or any(archive.read(k)!=v for k,v in data.items()):
            raise ValueError('Local package verification failed')
    return dict(archive=filename.name,sha256=checked(filename),dll=digest,
                original=original,files=list(data),plugin_source=CNO,commonlib_source=LIB,openvr=VR)


if __name__=='__main__':
    result=package(json.loads((REPORT/'comparison.json').read_text(encoding='utf8')))
    (REPORT/'package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(result['archive'],result['sha256'])

