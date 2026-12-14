"""Package the validated KID test build locally. Do not edit the game or MO2."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / '.local/kidVS'
NAME = 'po3_KeywordItemDistributor.dll'


def verified_package(dll, reports, folder):
    content = dll.read_bytes()
    digest = hashlib.sha256(content).hexdigest().upper()
    if not reports or not all(r['session']['kid'] == digest for r in reports):
        raise ValueError('Unverified DLL hash')
    licences = [ROOT / '.local/kid/LICENSE', ROOT / '.local/kid/extern/CommonLibSSE/LICENSE']
    for dep in ('clib-util', 'fmt', 'mergemapper', 'rsm-binary-io', 'spdlog', 'srell',
                'tsl-ordered-map', 'unordered-dense', 'xbyak'):
        licences.append(BUILD / 'vcpkg_installed/x64-windows-static/share' / dep / 'copyright')
    notices = ('Startup Index 0.1.0 for Keyword Item Distributor 3.4.0.1 (AE 1.6.1170)\n'
               'Unofficial experimental build. Original project by powerofthree.\n'
               'https://github.com/powerof3/Keyword-Item-Distributor/tree/v3.4.0\n'
               'Modified distribution prefilter and added local verification mode.\n'
               'Requires the original KID mod. Override its DLL, never load both copies.\n'
               f'SHA-256 {digest}\n')
    for f in licences:
        notices += '\n\n----- ' + f.parent.name + ' -----\n' + f.read_text(encoding='utf-8-sig')
    files = {NAME:content, 'KID-Startup-NOTICES.txt':notices.encode('utf-8')}
    folder.mkdir(exist_ok=True)
    dest = folder / f'KID-StartupIndex-0.1.0-AE1170-MO2-{digest[:8]}.zip'
    if not dest.exists():
        with ZipFile(dest, 'x') as z:
            for name, data in files.items():
                z.writestr(ZipInfo('SKSE/Plugins/' + name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(dest) as z:
        if (len(z.namelist()) != len(files) or z.testzip() or
                any(z.read('SKSE/Plugins/' + n) != b for n, b in files.items())):
            raise ValueError('Archive did not verify')
    print(dest, hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == '__main__':
    from compare import compare
    runs = [json.loads(p.read_text(encoding='utf-8')) for p in
            sorted((ROOT / 'verification/startup').glob('*.json')) if p.stem.startswith(('audit', 'stock', 'index'))]
    summary = compare(runs)
    if summary['kid_distribution']['saved'] <= 0:
        raise ValueError('No improvement in KID distribution')
    verified_package(BUILD / NAME, [r for r in runs if r['kid_mode'] != 'stock'], ROOT / 'dist')
