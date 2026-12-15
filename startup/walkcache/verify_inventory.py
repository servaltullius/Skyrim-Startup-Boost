"""Exercise the actual MO2 helper on a private synthetic mod tree."""
from pathlib import Path
import argparse
import ctypes
import json
import subprocess
from tempfile import TemporaryDirectory

from startup.walkcache.mapper import ROOTS, need


def verify(binary):
    with TemporaryDirectory(dir=binary.parent) as tmp:
        folder = Path(tmp)
        mods, data, overwrite = (folder/s for s in ('mods', 'Data', 'overwrite'))
        profile = folder/'modlist.txt'
        resource = mods/'First'/'meshes'
        other = mods/'둘째'/'meshes'
        for p in (resource, other, data, overwrite):
            p.mkdir(parents=True)
        file = resource/'a.hkx'
        file.write_bytes(b'abc')
        (other/'a.hkx').write_bytes(b'Q')
        profile.write_text('+First\n+둘째\n', encoding='utf8')

        def read():
            p = subprocess.run([binary, profile, mods, data, overwrite, *ROOTS],
                               capture_output=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            return json.loads(p.stdout)['stamp']

        base = read()
        result = {'stable': read() == base}
        file.write_bytes(b'XYZ')
        result['same_size_same_listing'] = read() == base
        file.write_bytes(b'XYZ3')
        result['size'] = read() != base
        file.write_bytes(b'abc')
        alternate = file.with_name('a2.hkx')
        file.rename(alternate)
        result['rename'] = read() != base
        alternate.rename(file)
        profile.write_text('+둘째\n+First\n', encoding='utf8')
        result['priority'] = read() != base
        profile.write_text('+First\n-둘째\n', encoding='utf8')
        result['disabled'] = read() != base
        profile.write_text('+First\n+둘째\n', encoding='utf8')
        (overwrite/'meshes').mkdir()
        result['empty_directory'] = read() != base
        (overwrite/'meshes/a.hkx').write_bytes(b'abc')
        result['overwrite'] = read() != base
        (overwrite/'meshes/a.hkx').unlink()
        (overwrite/'meshes').rmdir()
        need(read() == base)
        change = ctypes.windll.kernel32.SetFileAttributesW
        need(change(str(file), 0x22))
        result['hidden'] = read() != base
        need(change(str(file), 0x20))
        result['restored'] = read() == base
        file.unlink()
        result['deleted'] = read() != base
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    observed = verify(parser.parse_args().binary.resolve(strict=True))
    print(json.dumps(observed))
    need(all(observed.values()), 'Incomplete inventory validation')
