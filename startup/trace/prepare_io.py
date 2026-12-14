"""Build a separate local statistics variant of the verified tkl.2 source."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT/'.local/usvfsIO'


def prepare():
    meta = json.loads((ROOT/'verification/lookup/package.json').read_text(encoding='utf-8'))
    archive = ROOT/'dist'/meta['archive']
    if hashlib.sha256(archive.read_bytes()).hexdigest().upper() != meta['sha256']:
        raise ValueError('Wrong tkl.2 package')
    with ZipFile(archive) as z:
        for item in z.infolist():
            if not item.filename.startswith('source/usvfs/') or item.is_dir():
                continue
            target = SOURCE/item.filename[len('source/usvfs/'):]
            if not target.resolve().is_relative_to(SOURCE.resolve()):
                raise ValueError('Unexpected package path')
            target.parent.mkdir(parents=True, exist_ok=True)
            data = z.read(item)
            if target.name == 'directory_tree.h':
                s = data.decode().replace('\r\n','\n')
                old = '    return lookupDrivePath(path);'
                if s.count(old) != 2:
                    raise ValueError('Unknown directory tree revision')
                s = s.replace('namespace usvfs::shared\n', '''namespace LookupProfile {
std::int64_t start() noexcept;
void finish(std::int64_t, const wchar_t*, std::size_t, bool) noexcept;
}
namespace usvfs::shared
''',1)
                data = s.replace(old, '''    const auto begin = LookupProfile::start();
    auto result = lookupDrivePath(path);
    if (begin)
      LookupProfile::finish(begin, path.native().data(), path.native().size(), !!result);
    return result;''').encode()
            elif target.name == 'usvfs_version.h':
                if data.count(b'alpha.9-tkl.2') != 2:
                    raise ValueError('Wrong version')
                data = data.replace(b'alpha.9-tkl.2', b'alpha.9-tkl.2-io')
            if not target.exists() or target.read_bytes()!=data:
                target.write_bytes(data)
    for name in ('LookupProfile.h','LookupProfile.cpp'):
        target = SOURCE/'src/usvfs_dll'/name
        data = (HERE/name).read_bytes()
        if not target.exists() or target.read_bytes()!=data:
            target.write_bytes(data)


if __name__=='__main__':
    prepare()
