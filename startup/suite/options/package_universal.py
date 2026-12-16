"""Assemble a single Full package with the unchanged, audited Test 1 manager."""
from pathlib import Path
import io
import sys
import zipfile

from startup.suite import package_suite as pkg
from startup.suite.package_nexus import UNIVERSAL, BUILDS

FULL_TEST1 = '77163E5AF36AAD71D0AF19AB5A3B1A35F63BFFD46AEE73FD209E4B1C337E75CF'
CORE_TEST3 = '2B0BEEA06E869F504E5A3A859D8CEF432C3E495F46084F3704A99F9DD8C449A0'

def build(old, core):
    pkg.require(pkg.digest(old) == FULL_TEST1, 'Unknown Full package')
    pkg.require(pkg.digest(core) == CORE_TEST3, 'Unverified universal ZIP')
    new = pkg.read_archive(core)
    pkg.check_manifest(new, UNIVERSAL, runtime=['1.5.97', '1.6.1170'], skse=['2.0.20', '2.2.8'])
    pkg.require(pkg.digest(new[pkg.DLL_ENTRY]) == BUILDS[UNIVERSAL] and
                new[pkg.INI_ENTRY] == (pkg.SUITE / 'Universal.ini').read_bytes(), 'Incorrect core')
    with zipfile.ZipFile(io.BytesIO(old)) as original:
        files = {n:original.read(n) for n in original.namelist()}
    previous, = [n for n in files if n.endswith('-MO2.zip')]
    del files[previous], files['SHA256.txt']
    files[f'Skyrim-Startup-Boost-SKSE-{UNIVERSAL}-MO2.zip'] = core
    files['README.md'] = Path(__file__).with_name('Options.md').read_bytes()
    files['SHA256.txt'] = ''.join(pkg.digest(b)+'  '+n+'\n' for n,b in sorted(files.items())).encode()
    archive = pkg.write_zip(files)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        pkg.require(z.testzip() is None and {n:z.read(n) for n in z.namelist()} == files, 'Full ZIP mismatch')
    return archive

if __name__ == '__main__':
    result = build(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    path = pkg.DIST / 'Boost-Full-Test3.zip'
    if not path.exists():
        with path.open('xb') as f:
            f.write(result)
    pkg.require(path.read_bytes() == result, 'Existing ZIP differs')
    print(path, pkg.digest(result))
