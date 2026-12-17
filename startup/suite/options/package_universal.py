"""Assemble a single Full package with the unchanged, audited Test 1 manager."""
from pathlib import Path
import io
import sys
import zipfile

from startup.suite import package_suite as pkg
from startup.suite.package_nexus import UNIVERSAL, BUILDS

FULL_TEST1 = '77163E5AF36AAD71D0AF19AB5A3B1A35F63BFFD46AEE73FD209E4B1C337E75CF'
CORE_TEST4 = '17C0FB27C8ABA51DCF974F346706D5154E2983D8410FFC6F39C38B43B55ABD9A'


def check_core(core):
    pkg.require(pkg.digest(core) == CORE_TEST4, 'Unverified universal ZIP')
    new = pkg.read_archive(core)
    pkg.check_manifest(new, UNIVERSAL, runtime=['1.5.97', '1.6.1170'], skse=['2.0.20', '2.2.8'])
    pkg.require(pkg.digest(new[pkg.DLL_ENTRY]) == BUILDS[UNIVERSAL] and
                new[pkg.INI_ENTRY] == (pkg.SUITE / 'Universal.ini').read_bytes(), 'Incorrect core')


def test4_readme():
    # Keep the Test 4 requirements and manager label when using the shared options guide.
    heading = '''# Skyrim Startup Boost – SKSE · MO2 옵션

**일치하는 전용 환경에서만 전체 적용 권장.** Steam Skyrim 1.5.97 + SKSE64 2.0.20 또는 1.6.1170 + SKSE64 2.2.8, 해당 게임 버전의 Address Library, Windows x64, .NET Framework 4.8, VC++ x64 14.50 이상 및 USVFS용 x86 14.44 이상이 필요합니다. MO2 2.5.2와 USVFS 0.5.7.2-pr99-alpha.9의 시험 빌드와 파일이 다르면 기본판만 사용하세요. 버전 표시가 같아도 파일이 다를 수 있습니다. 최신판을 다운그레이드하지 마세요.
'''
    full = '- Full 파일 하나에 본체 설치 ZIP과 두 옵션을 적용하는 BoostManager.exe가 있습니다. 두 버전 모두 같은 Test 4 본체를 사용합니다. Test 1·2·3 본체는 체크 해제한 뒤 교체하세요. 옵션 관리자는 검증된 Test 1 그대로이므로 화면에는 TEST 01이 표시됩니다. 이미 5/5라면 다시 적용하지 마세요.'
    lines = Path(__file__).with_name('Options.md').read_text(encoding='utf-8').splitlines(keepends=True)
    lines[:3] = heading.splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.startswith('- Full '))
    lines[index] = full + '\n'
    return ''.join(lines).encode('utf-8')


def build(old, core):
    pkg.require(pkg.digest(old) == FULL_TEST1, 'Unknown Full package')
    check_core(core)
    with zipfile.ZipFile(io.BytesIO(old)) as original:
        files = {n:original.read(n) for n in original.namelist()}
    previous, = [n for n in files if n.endswith('-MO2.zip')]
    del files[previous], files['SHA256.txt']
    files[f'Skyrim-Startup-Boost-SKSE-{UNIVERSAL}-MO2.zip'] = core
    files['README.md'] = test4_readme()
    files['SHA256.txt'] = ''.join(pkg.digest(b)+'  '+n+'\n' for n,b in sorted(files.items())).encode()
    archive = pkg.write_zip(files)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        pkg.require(z.testzip() is None and {n:z.read(n) for n in z.namelist()} == files, 'Full ZIP mismatch')
    return archive

if __name__ == '__main__':
    result = build(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    path = pkg.DIST / 'Boost-Full-Test4.zip'
    if not path.exists():
        with path.open('xb') as f:
            f.write(result)
    pkg.require(path.read_bytes() == result, 'Existing ZIP differs')
    print(path, pkg.digest(result))
