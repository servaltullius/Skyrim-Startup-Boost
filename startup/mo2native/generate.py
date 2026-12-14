"""Generate a value-only reader from the installed release sources for local tests."""
from pathlib import Path
from hashlib import sha256
import argparse
import re

BASE = Path(__file__).resolve().parent
HASHES = {
    'modinfo.cpp': '62E5E1176E877FE3ABFEF01C56588AD4BD3B6D6E040278EFB61BF08EB96BA450',
    'modinforegular.cpp': 'A8D454954B916B81E733B5F5F702398286857FC3D009D2ADA2CDFBE2A0AEFB73',
    'modinforegular.h': '24020F8127BCAAE00F1CA141E37CD6703635A42F8E2332F02C0B5ED4CBE9E06F',
}


def original(source, name):
    data = (source / name).read_bytes()
    if sha256(data).hexdigest().upper() != HASHES[name]:
        raise ValueError(f'Expected official 2.5.2 {name}')
    return data.decode('utf-8').replace('\r\n', '\n')


def cut(text, start, end):
    a = text.index(start)
    b = text.index(end, a + len(start))
    return text[a:b]


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected occurrence count of {old[:45]}')
    return text.replace(old, new)


def method_parts(cpp):
    method = cut(cpp, 'void ModInfoRegular::readMeta()', 'void ModInfoRegular::saveMeta()')
    body = method[method.index('{')+1:method.rindex('}')].strip('\n')
    validation = cut(body, '  QStringList categories =', '  int numFiles =')
    reader = once(body, validation, '')
    reader = once(reader, 'QString categoriesString =', 'categoriesString =')
    # Do not carry a QObject out of the reader. Stage only value types.
    reader = once(reader, '  m_MetaInfoChanged = false;', '''  const int tweaks = metaFile.beginReadArray("INI Tweaks");
  metaFile.endArray();
  noTweaks = (tweaks == 0);
  valid = (metaFile.status() == QSettings::NoError);''')
    # A missing Nexus timestamp is evaluated at application time, not when the
    # batch happens to run. Explicitly empty and missing are distinct.
    reader = once(reader, '  m_NexusLastModified = QDateTime::fromString(',
                  '  useCurrentTime = !metaFile.contains("nexusLastModified");\n'
                  '  m_NexusLastModified = QDateTime::fromString(')
    reader = once(reader, 'metaFile.value("nexusLastModified", QDateTime::currentDateTimeUtc())',
                  'metaFile.value("nexusLastModified")')
    return reader, validation


def render(source):
    cpp = original(source, 'modinforegular.cpp')
    header = original(source, 'modinforegular.h')
    reader, categories = method_parts(cpp)
    decl = cut(header, '  QString m_InstallationFile;', '  NexusBridge m_NexusBridge;')
    names = sorted(set(re.findall(r'\bm_\w+', reader)) - {'m_Path'})
    fields = []
    for line in decl.splitlines():
        m = re.search(r'\b(m_\w+);$', line)
        if m and m[1] in names:
            fields.append(line)
    fields.append('  MOBase::VersionInfo m_Version;')
    declarations = '\n'.join(fields)
    if set(re.findall(r'\bm_\w+', declarations)) != set(names):
        raise ValueError('unhandled metadata field')
    declarations = once(declarations, 'bool m_HasCustomURL;', 'std::optional<bool> m_HasCustomURL;')
    declarations = once(declarations, 'm_EndorsedState;',
                        'm_EndorsedState = MOBase::EndorsedState::ENDORSED_UNKNOWN;')
    declarations = once(declarations, 'm_TrackedState;',
                        'm_TrackedState = MOBase::TrackedState::TRACKED_UNKNOWN;')
    transfer = []
    compare = []
    for name in names:
        if name == 'm_HasCustomURL':
            transfer.append(f'if (data.{name}) {name} = *data.{name};')
            compare.append(f'if ({name}.has_value() != rhs.{name}.has_value() || {name} != rhs.{name}) return false;')
        elif name == 'm_NexusLastModified':
            transfer.append('m_NexusLastModified = data.nexusModified(QDateTime::currentDateTimeUtc());')
            compare.append('if (useCurrentTime != rhs.useCurrentTime || '
                           'm_NexusLastModified != rhs.m_NexusLastModified) return false;')
        else:
            transfer.append(f'{name} = std::move(data.{name});')
            if name.endswith('Version'):
                compare.append(f'if ({name}.canonicalString() != rhs.{name}.canonicalString() || '
                               f'{name}.isValid() != rhs.{name}.isValid()) return false;')
            else:
                compare.append(f'if ({name} != rhs.{name}) return false;')
    declaration = (BASE/'Snapshot.in').read_text(encoding='utf-8')
    for key, replacement in (('FIELDS', declarations), ('READER', reader),
                             ('COMPARE', '\n    '.join(compare))):
        declaration = once(declaration, f'// @{key}@', replacement)
    apply = ('\n'.join(transfer) + '\nconst QString& categoriesString = data.categoriesString;\n' +
             categories + '\nm_MetaInfoChanged = false;\n')
    return {'Snapshot.h': declaration, 'Apply.inc': apply,
            'Stamp.h': (BASE/'Stamp.h').read_text(encoding='utf-8')}


def write(out, files):
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = out / name
        if target.is_symlink():
            raise ValueError('linked output')
        if target.exists() and target.read_text(encoding='utf-8') == data:
            continue
        target.write_text(data, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('out', type=Path)
    args = cli.parse_args()
    write(args.out, render(args.source))
