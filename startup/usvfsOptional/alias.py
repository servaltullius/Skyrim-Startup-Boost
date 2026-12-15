"""Exercise a real 8.3 alias as a virtual destination. Never write under that destination."""
from pathlib import Path
import ctypes
import json
import os
import sys
from startup.usvfsOptional.offline import digest, equal, run


def aliases(root):
    directory = Path(os.environ['ProgramFiles'])
    alias = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(directory),alias,len(alias))
    if not 0<n<len(alias) or '~' not in alias.value or not directory.samefile(alias.value):
        raise RuntimeError('No real short name on the test volume')
    leaf = 'OptionalVirtualOnly'
    if (directory/leaf).exists():
        raise RuntimeError('Unexpected physical destination')
    commands = root/'alias.tsv'
    commands.write_text(''.join(f'D\t{dest/leaf}\t{root/"fixture"/src}\n' for dest,src in
                                  [(Path(alias.value), 'a'),(directory, 'b')]),encoding='utf8',newline='')
    results = []
    for arch in ['x64','x86']:
        for version in ['installed','candidate']:
            dump = root/f'{arch}-{version}.alias'
            run(root/version/f'Controller_{arch}.exe',commands,dump)
            data = dump.read_bytes()
            if not all(key in data for key in [leaf.encode(),b'JunctionFile.txt', b'FILE.TXT']):
                raise ValueError('Missing expected alias mappings')
            results.append(dict(arch=arch,version=version,sha256=digest(dump),bytes=len(data)))
    equal(results)
    return dict(alias=alias.value,canonical=str(directory),same_file=True,rows=results)


if __name__=='__main__':
    print(json.dumps(aliases(Path(sys.argv[1])),indent=2))
