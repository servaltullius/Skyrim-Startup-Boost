"""Package ActiveStartupSuite as a deterministic MO2/Vortex Data-root ZIP.

Select --beta1 or --beta2 before build or verify for an integrated beta candidate.

build   check the pinned DLL and INI, then write the ZIP under SkyrimStartup/dist in the build root
        and record its receipt in verification/suitePhase2/package.json
verify  re-check an existing archive: ZIP layout and attributes, PE exports, forbidden strings,
        documents (byte-equal to what this repository generates) and manifest
"""
import argparse
import contextlib
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import struct
import sys
import textwrap
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / 'startup/suite'
DOCS = SUITE / 'docs'
LICENSE_DIR = DOCS / 'licenses'
REPO_INI = SUITE / 'ActiveStartupSuite.ini'
DIST = Path(os.environ.get('SKYRIM_BUILD_ROOT') or 'G:/skyrim-build') / 'SkyrimStartup/dist'
RECEIPT = ROOT / 'verification/suitePhase2/package.json'

BETA2_INI = SUITE / 'Beta2.ini'
BETA2_RECEIPT = ROOT / 'verification/suiteBeta2/package.json'
BETA2_VERSION = '1.2.0-beta.2'
BETA_INI = SUITE / 'Beta1.ini'
BETA_RECEIPT = ROOT / 'verification/suiteBeta1/package.json'
NAME = 'ActiveStartupSuite'
VERSION = '1.1.0'
BETA_VERSION = '1.2.0-beta.1'
RUNTIME = '1.6.1170'
SKSE_VERSION = '2.2.8'
PREFIX = f'{NAME}-AE1170-v{VERSION}-'

DLL_ENTRY = 'SKSE/Plugins/ActiveStartupSuite.dll'
INI_ENTRY = 'SKSE/Plugins/ActiveStartupSuite.ini'
README_ENTRY = 'Docs/ActiveStartupSuite/README.md'
NOTICES_ENTRY = 'Docs/ActiveStartupSuite/THIRD_PARTY_NOTICES.txt'
MANIFEST_ENTRY = 'Docs/ActiveStartupSuite/manifest.json'
ENTRIES = tuple(sorted((DLL_ENTRY, INI_ENTRY, README_ENTRY, NOTICES_ENTRY, MANIFEST_ENTRY)))

EXPORTS = ('SKSEPlugin_Load', 'SKSEPlugin_Query', 'SKSEPlugin_Version')
FORBIDDEN_STRINGS = ('.fast', '.audit', 'StartupScan')
BLOCKED_SUFFIXES = ('.py', '.pyc', '.pyw', '.cmd', '.bat', '.ps1', '.psm1', '.vbs', '.js', '.exe',
                    '.fast', '.audit')
ZIP_TIME = (2026, 12, 15, 0, 0, 0)
# ZIP_TIME as the MS-DOS (time, date) words stored in every local and central header.
ZIP_DOS_TIME = (ZIP_TIME[3] << 11 | ZIP_TIME[4] << 5 | ZIP_TIME[5] // 2,
                (ZIP_TIME[0] - 1980) << 9 | ZIP_TIME[1] << 5 | ZIP_TIME[2])
ZIP_LEVEL = 9
# MS-DOS "archive" bit with create_system 0 (MS-DOS). It must be non-zero: zipfile replaces an
# external_attr of 0 with 0o600 << 16, a Unix mode that has no meaning for create_system 0.
ZIP_ATTR = 0x20
MAX_ENTRY_SIZE = 4 << 20  # declared uncompressed and compressed size, checked before anything is decompressed
MAX_TOTAL_SIZE = 8 << 20  # declared uncompressed total, and the archive file itself
CENTRAL_HEADER_SIZE = 46  # fixed part of a central directory record
ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, ValueError, NotImplementedError, struct.error)
LOCAL_HEADER = struct.Struct('<4s5H3L2H')  # 30-byte local file header
END_RECORD = struct.Struct('<4s4H2LH')     # 22-byte end of central directory record

# REL::kLicenseNotice in CommonLibSSE-NG src/REL/Module.cpp, as compiled into the DLL's .rdata section.
COMMONLIB_NOTICE = ('CommonLibSSE-NG unknown (statically linked) is licensed under GPL-3.0-or-later with a '
                    'Modding Exception. Source: https://github.com/alandtse/CommonLibSSE-NG')


class PackageError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise PackageError(message)


@dataclass(frozen=True)
class Pin:
    size: int
    sha256: str


@dataclass(frozen=True)
class Payload:
    """Exact bytes allowed in the archive. Tests substitute their own fixtures."""
    dll: Pin = Pin(886_784, '53277996CC6B44A328B91393FB9D03DD85A13B29B8EDF0B9C33CDA08DFF0A45D')
    ini: Pin = Pin(782, 'E4F92F9B9BF59D686D484FA3B34EF880F1B21879D866FB3B6F8211CD92DD2F82')
    version: str = VERSION


BETA = Payload(
    dll=Pin(927232, 'B7C055FD3A95BBE06752A713355B420932ACA714AB2D6CC4C7EA8AB1933854D4'),
    ini=Pin(865, 'A4220A5C845DC4FA75F26FC174DD20282FE35DE8211E9C0EF19CB84DD7FD554D'),
    version=BETA_VERSION,
)


BETA2 = Payload(
    dll=Pin(973312, 'A9C031FA4F7F9F32D3C90F73F7F833BF525B9EDDD955137BFE6F4ABCC5CFD6E9'),
    ini=Pin(971, '49D232FD9EDC3E04052A284FB686E2EF223ABD382861B31D9B2FF7D64DD96AB2'),
    version=BETA2_VERSION,
)


@dataclass(frozen=True)
class License:
    component: str
    file: str
    sha256: str  # of the vendored copy after CRLF -> LF


# Linker inputs of ActiveStartupSuite.dll per startup/trace/build-msvc.ps1, narrowed to the
# libraries whose object modules the release PDB records. Texts are vendored byte-for-byte
# (line endings normalised) from the trees the DLL was built from.
LICENSES = (
    License('CommonLibSSE-NG', 'CommonLibSSE-NG-COPYING.txt',
            'F817886EE6BB65ED3098A7987B1E9781653D15C71F85589CE0D2AF663C66D373'),
    License('CommonLibSSE-NG', 'CommonLibSSE-NG-EXCEPTIONS.md',
            '649272D176502CE31CD1314810F4B27035BF08417B4F09C6A2971D13EA4A7ABA'),
    License('CommonLibSSE-NG', 'CommonLibSSE-NG-LICENSE-MIT.txt',
            'F8F983D0D1E2BB361F117487465F21F5F4047ACCA3610F7ABA3482D524C83CE4'),
    License('MinHook', 'MinHook-LICENSE.txt',
            'D5C2224982B0B95A16B098A561335FA93F3EAF4D0AA964B7843EDB986DF78DC8'),
    License('spdlog', 'spdlog-LICENSE.txt',
            '334D9489BED5E2C83623466B81621E6A3883A8A87DE8B4751D6FAA2B57B5444F'),
)

_TITLE = f'{NAME} {VERSION} - third-party notices'
_QUOTE = textwrap.fill(f'"{COMMONLIB_NOTICE}"', width=75, initial_indent='   ', subsequent_indent='   ',
                       break_long_words=False, break_on_hyphens=False)

NOTICES_HEADER = f"""{_TITLE}
{'=' * len(_TITLE)}

ActiveStartupSuite.dll statically links the third-party code listed below.
The list comes from the linker inputs in startup/trace/build-msvc.ps1,
narrowed to the libraries whose object modules the release PDB records.

1. CommonLibSSE-NG v12.1.0, with one source file modified (see below)
   https://github.com/alandtse/CommonLibSSE-NG
   (tag v12.1.0, commit 8ffc2b74af015f837de53cc02b0cb470a15678e4)
   License: GPL-3.0-or-later WITH Modding Exception AND GPL-3.0 Linking
   Exception (with Corresponding Source). Full texts: section A (COPYING.txt)
   and section B (EXCEPTIONS.md). Section C is the MIT license of the
   original code it was based on, kept for attribution.

   Library notice. The DLL's .rdata section contains the static string
   REL::kLicenseNotice from the library's src/REL/Module.cpp:
{_QUOTE}
   The DLL has no .rsrc section and no version resource.

   Modified file (GPL-3.0 section 5(a)): src/SKSE/Trampoline.cpp.
   When startup/trace/build-msvc.ps1 builds ActiveStartupSuite, it runs
   startup/combo/prepare-optional.ps1. That script checks the SHA-256 of
   the library's src/SKSE/Trampoline.cpp and include/SKSE/Trampoline.h,
   writes a patched copy of Trampoline.cpp and compiles the copy into
   ActiveStartupSuite.Optional.obj, which is statically linked into the
   DLL. The library checkout and commonlibsse-ng.lib are not changed.
   The copy differs from the original as follows:
   - Added at the top: #include "SKSE/Impl/PCH.h", #include
     "OptionalStorage.h" (startup/combo/OptionalStorage.h) and a
     thread_local pointer startup::bridge::request.
   - Added at the end: the helpers startup::bridge::supportsLocalRoute
     and startup::bridge::reserve. reserve sets request to the plugin's
     own trampoline while it calls Trampoline::create, then clears it.
   - Patched in two places:
     - Trampoline::create returns early, before
       stl::report_and_fail("failed to create trampoline"), when the
       allocation that failed is the plugin's own trampoline
       reservation (startup::bridge::reserve) on the current thread.
       Every other caller still reaches report_and_fail.
     - Trampoline::write_5branch takes a local route for destinations
       registered through startup::bridge::LocalRoute (declared in
       startup/combo/OptionalStorage.h): the branch is written straight
       to the destination and no trampoline entry is allocated or
       written. All other branches use the original code.
   The patch script was last changed on 2026-12-13. The DLL in this
   package was linked on 2026-12-15.

   Corresponding Source (GPL-3.0 section 6). This package contains object
   code only. Its Corresponding Source is the ActiveStartupSuite source
   (startup/suite and the module sources that build-msvc.ps1
   compiles with STARTUP_SUITE_MODULE=1, with the headers they include),
   startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,
   startup/combo/prepare-optional.ps1, startup/combo/OptionalStorage.h,
   the CommonLibSSE-NG tree named above, the MinHook v1.3.4 source
   (buffer.c, hook.c and trampoline.c, compiled into the DLL, with their
   headers) and the spdlog v1.16.0 source with the settings its linked
   spdlog.lib was built with (static, SPDLOG_COMPILED_LIB,
   SPDLOG_USE_STD_FORMAT and SPDLOG_WCHAR_TO_UTF8_SUPPORT; xmake configs
   std_format and wchar on, wchar_filenames off). None of it is included
   in this package, and it has not been published yet. It has to be made
   available under the GPL-3.0 terms before this package is conveyed to
   anyone else.

2. MinHook v1.3.4, including Hacker Disassembler Engine 64 C
   https://github.com/TsudaKageyu/minhook (tag v1.3.4)
   buffer.c, hook.c and trampoline.c are compiled into the DLL.
   hde64.c from the same release is compiled into commonlibsse-ng.lib.
   License: BSD-2-Clause. Full text: section D.

3. spdlog v1.16.0
   https://github.com/gabime/spdlog (tag v1.16.0)
   Compiled library, built with SPDLOG_USE_STD_FORMAT, so the fmt library
   mentioned in its license is not linked.
   License: MIT. Full text: section E.

Not included in the DLL:
- DirectXTK 24.2.0 is a linker input, but the PDB records no object module
  from DirectXTK.lib.
- DirectXMath 2024.02 is header-only. The PDB holds its type names and no
  DirectXMath function.
- The Microsoft Visual C++ runtime (MSVCP140.dll, VCRUNTIME140.dll and
  related DLLs) is loaded from the system and is not shipped here.
"""

SECTIONS = (
    ('A', 'CommonLibSSE-NG - COPYING.txt (GNU General Public License v3)', 'CommonLibSSE-NG-COPYING.txt'),
    ('B', 'CommonLibSSE-NG - EXCEPTIONS.md', 'CommonLibSSE-NG-EXCEPTIONS.md'),
    ('C', 'CommonLibSSE-NG - licenses/LICENSE-MIT.txt (original MIT code)', 'CommonLibSSE-NG-LICENSE-MIT.txt'),
    ('D', 'MinHook v1.3.4 - LICENSE.txt (MinHook and HDE 32/64)', 'MinHook-LICENSE.txt'),
    ('E', 'spdlog v1.16.0 - LICENSE', 'spdlog-LICENSE.txt'),
)


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def text_bytes(raw):
    return raw.replace(b'\r\n', b'\n')


def default_build_dir():
    base = os.environ.get('SKYRIM_BUILD_ROOT')
    root = Path(base) if base else Path('G:/skyrim-build')
    return root / 'SkyrimStartup/native/windows/x64/releasedbg'


# --- PE ----------------------------------------------------------------------------------

def pe_exports(data):
    """Return the exported names of an x64 PE32+ DLL, rejecting anything malformed.

    Every name must resolve the way the loader resolves it: through the ordinal table into the
    export address table, to a non-null, non-forwarded RVA backed by file data, with the names
    in ASCII order so that GetProcAddress's binary search finds them.
    """
    size = len(data)
    require(size >= 0x40 and data[:2] == b'MZ', 'not a PE image: missing MZ header')
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    require(pe + 24 <= size and data[pe:pe + 4] == b'PE\0\0', 'not a PE image: missing PE signature')
    machine, sections, _, _, _, optional_size, flags = struct.unpack_from('<HHIIIHH', data, pe + 4)
    require(machine == 0x8664, f'not an x64 image (machine {machine:#06x})')
    require(flags & 0x2000, 'PE image is not a DLL')
    optional = pe + 24
    require(optional_size >= 120 and optional + optional_size <= size, 'truncated optional header')
    require(struct.unpack_from('<H', data, optional)[0] == 0x20B, 'not a PE32+ image')
    require(struct.unpack_from('<I', data, optional + 108)[0] >= 1, 'no export data directory')
    export_rva, export_size = struct.unpack_from('<II', data, optional + 112)
    require(export_rva and export_size, 'image has no export table')
    require(export_size >= 40, f'export directory size {export_size} is smaller than IMAGE_EXPORT_DIRECTORY (40)')
    table = optional + optional_size
    require(0 < sections <= 96 and table + 40 * sections <= size, 'truncated section table')
    mapped = []
    for i in range(sections):
        virtual_size, address, raw_size, raw_pointer = struct.unpack_from('<IIII', data, table + 40 * i + 8)
        require(raw_pointer + raw_size <= size, 'section raw data outside the file')
        # In memory a section spans VirtualSize (SizeOfRawData when VirtualSize is 0). Only the part
        # that is also inside SizeOfRawData comes from the file; the rest of SizeOfRawData is
        # FileAlignment padding that the loader never maps.
        span = virtual_size or raw_size
        backed = min(virtual_size, raw_size) if virtual_size else raw_size
        mapped.append((address, span, raw_pointer, backed))

    def locate(rva, length):
        """File offset of [rva, rva + length) and the end of the file data of its section."""
        for address, span, pointer, backed in mapped:
            if address <= rva < address + span:
                require(rva + length <= address + backed, f'RVA {rva:#x} (+{length}) has no file data')
                return pointer + rva - address, pointer + backed
        raise PackageError(f'RVA {rva:#x} is not mapped by any section')

    directory, _ = locate(export_rva, export_size)
    functions_count, names_count, functions_rva, names_rva, ordinals_rva = struct.unpack_from(
        '<IIIII', data, directory + 20)
    require(functions_count <= 4096 and names_count <= 4096, 'implausible export counts')
    if not names_count:
        return []
    require(functions_count, 'export names without an export address table')
    functions, _ = locate(functions_rva, 4 * functions_count)
    pointers, _ = locate(names_rva, 4 * names_count)
    ordinals, _ = locate(ordinals_rva, 2 * names_count)
    names = []
    for i in range(names_count):
        name_rva, = struct.unpack_from('<I', data, pointers + 4 * i)
        start, limit = locate(name_rva, 1)
        end = data.find(b'\0', start, min(limit, start + 512))
        require(end > start, f'malformed export name at RVA {name_rva:#x}')
        try:
            name = data[start:end].decode('ascii')
        except UnicodeDecodeError:
            raise PackageError(f'non-ASCII export name at RVA {name_rva:#x}: {data[start:end]!r}') from None
        index, = struct.unpack_from('<H', data, ordinals + 2 * i)
        require(index < functions_count,
                f'export {name} has ordinal index {index}, outside the {functions_count}-entry address table')
        target, = struct.unpack_from('<I', data, functions + 4 * index)
        require(target, f'export {name} has a null address')
        require(not export_rva <= target < export_rva + export_size, f'export {name} is a forwarder')
        locate(target, 1)
        names.append(name)
    require(all(a < b for a, b in zip(names, names[1:])),
            'export names are not in ascending ASCII order (GetProcAddress uses a binary search)')
    return names


def forbidden_strings(data):
    folded = data.lower()
    return [f'{text} ({encoding})' for text in FORBIDDEN_STRINGS for encoding in ('ascii', 'utf-16-le')
            if text.lower().encode(encoding) in folded]


def check_pin(data, pin, label):
    require(len(data) == pin.size, f'{label} size {len(data)} != pinned {pin.size}')
    require(digest(data) == pin.sha256, f'{label} SHA-256 {digest(data)} != pinned {pin.sha256}')


def check_dll(data, pin):
    check_pin(data, pin, 'DLL')
    names = pe_exports(data)
    missing = [name for name in EXPORTS if name not in names]
    require(not missing, 'DLL lacks exports: ' + ', '.join(missing))
    hits = forbidden_strings(data)
    require(not hits, 'DLL contains forbidden strings: ' + ', '.join(hits))
    return names


def check_ini(data, pin, repo_ini):
    check_pin(data, pin, 'INI')
    require(repo_ini.is_file(), f'missing repository INI {repo_ini}')
    require(data == repo_ini.read_bytes(), f'INI differs from {repo_ini.name} in the repository')
    hits = forbidden_strings(data)
    require(not hits, 'INI contains forbidden strings: ' + ', '.join(hits))


# --- documents ---------------------------------------------------------------------------

def check_document(data, label):
    require(data, f'{label} is empty')
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        raise PackageError(f'{label} is not UTF-8') from None
    hits = forbidden_strings(data)
    require(not hits, f'{label} contains forbidden strings: ' + ', '.join(hits))
    return data


def license_text(entry):
    path = LICENSE_DIR / entry.file
    require(path.is_file(), f'missing license text {path}')
    data = text_bytes(path.read_bytes())
    require(digest(data) == entry.sha256, f'license text changed: {entry.file}')
    return data.removeprefix(b'\xef\xbb\xbf')


def notices(version=VERSION):
    texts = {entry.file: license_text(entry) for entry in LICENSES}
    rule = '=' * 80
    title = f'{NAME} {version} - third-party notices'
    header = NOTICES_HEADER.replace(_TITLE + '\n' + '=' * len(_TITLE), title + '\n' + '=' * len(title), 1)
    if version == BETA2_VERSION:
        header = header.replace('package was linked on 2026-12-15.', 'package was linked on 2026-12-16.')
        header = header.replace('startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,',
                                'startup/kid/KidLoops.asm, startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,')
    parts = [header.encode()]
    for letter, title, file in SECTIONS:
        body = texts[file]
        parts.append(f'\n{rule}\n{letter}. {title}\n{rule}\n\n'.encode() + body.rstrip(b'\n') + b'\n')
    return check_document(b''.join(parts), 'THIRD_PARTY_NOTICES.txt')


def readme(version=VERSION):
    path = DOCS / {BETA_VERSION: 'Beta1.md', BETA2_VERSION: 'Beta2.md'}.get(version, 'README.md')
    require(path.is_file(), f'missing {path}')
    return check_document(text_bytes(path.read_bytes()), str(path))


MANIFEST_KEYS = frozenset(('schema', 'name', 'version', 'runtime', 'skse', 'install_root', 'files'))
MANIFEST_ROW_KEYS = frozenset(('path', 'size', 'sha256'))


def manifest(files, version=VERSION, *, runtime=RUNTIME, skse=SKSE_VERSION):
    rows = [dict(path=name, size=len(data), sha256=digest(data)) for name, data in sorted(files.items())]
    doc = dict(schema=1, name=NAME, version=version, runtime=runtime, skse=skse, install_root='Data',
               files=rows)
    return (json.dumps(doc, indent=2) + '\n').encode()


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


# --- archive -----------------------------------------------------------------------------

def write_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = ZIP_ATTR
            archive.writestr(info, files[name], compresslevel=ZIP_LEVEL)
    return buffer.getvalue()


def zip_call(action, label):
    """Run a zipfile operation on untrusted bytes, turning library errors into PackageError."""
    try:
        return action()
    except ZIP_ERRORS as exc:
        raise PackageError(f'{label}: {type(exc).__name__}: {exc}') from None


def check_entry_name(name):
    require(name and name.isascii() and not any(c in name for c in '\\:\0') and not name.startswith('/'),
            f'unsafe entry path {name!r}')
    parts = name.split('/')
    require(all(part not in ('', '.', '..') for part in parts), f'path escape in entry {name!r}')
    lower = name.casefold()
    require(not lower.endswith(BLOCKED_SUFFIXES), f'blocked file type {name!r}')
    require(not lower.endswith('.dll') or name == DLL_ENTRY, f'third-party DLL {name!r}')
    require(name in ENTRIES, f'unexpected entry {name!r}')


def check_layout(body, archive, infos):
    """Require the exact byte layout write_zip produces: local records packed from offset 0, then
    the central directory, then a comment-less end record as the last 22 bytes. Rejects prepended
    data (polyglots, SFX stubs), gaps between records, trailing data, archive comments and ZIP64
    records. Returns the file offset of each entry's compressed data."""
    require(archive.comment == b'', 'archive has a comment')
    require(len(body) >= LOCAL_HEADER.size + END_RECORD.size, 'archive is too short')
    end = len(body) - END_RECORD.size
    signature, disk, cd_disk, here, total, cd_size, cd_offset, comment_size = END_RECORD.unpack_from(body, end)
    require(signature == b'PK\x05\x06' and comment_size == 0,
            'end of central directory is not the last 22 bytes (trailing bytes or comment)')
    require(disk == cd_disk == 0 and here == total == len(infos), 'end of central directory record is inconsistent')
    require(cd_offset + cd_size == end, 'central directory does not end at the end record')
    # Extra fields and comments are already rejected, so each record is the fixed part plus the name.
    # Anything else in that span (a ZIP64 end record and locator, 76 bytes) changes the size.
    require(cd_size == sum(CENTRAL_HEADER_SIZE + len(info.orig_filename.encode('ascii')) for info in infos),
            f'central directory is {cd_size} bytes, not the size of its {len(infos)} records (ZIP64 or extra data)')
    offset = 0
    starts = []
    for info in infos:
        label = info.filename
        require(info.compress_size <= MAX_ENTRY_SIZE,
                f'{label} declares {info.compress_size} compressed bytes, over the {MAX_ENTRY_SIZE}-byte entry limit')
        require(info.header_offset == offset, f'{label} does not start where the previous record ends')
        require(offset + LOCAL_HEADER.size <= cd_offset, f'{label} local header overlaps the central directory')
        (signature, _, flags, method, mod_time, mod_date, crc, compressed, size,
         name_size, extra_size) = LOCAL_HEADER.unpack_from(body, offset)
        start = offset + LOCAL_HEADER.size
        require(signature == b'PK\x03\x04' and body[start:start + name_size] == info.orig_filename.encode('ascii')
                and extra_size == 0 and (flags, method, crc, compressed, size) ==
                (info.flag_bits, info.compress_type, info.CRC, info.compress_size, info.file_size),
                f'{label} local header differs from the central directory')
        require((mod_time, mod_date) == ZIP_DOS_TIME,
                f'{label} local header time {mod_date:#06x}/{mod_time:#06x} differs from the central directory')
        starts.append(start + name_size)
        offset = start + name_size + info.compress_size
        require(offset <= cd_offset, f'{label} data overlaps the central directory')
    require(offset == cd_offset, 'unexpected data before the central directory')
    return starts


def inflate(raw, info):
    """Decompress one entry's raw deflate data without zipfile. The output is capped one byte past
    the declared size, which read_archive has already bounded, so a forged size cannot make it run
    away. The stream must produce exactly the declared bytes, end inside the slice with nothing after
    its final block, and match the declared CRC."""
    label = info.filename
    decompressor = zlib.decompressobj(-15)
    try:
        out = decompressor.decompress(raw, info.file_size + 1)
    except zlib.error as exc:
        raise PackageError(f'corrupt entry data: error: {exc} ({label})') from None
    require(len(out) <= info.file_size, f'{label} inflates to more than its declared {info.file_size} bytes')
    require(decompressor.eof, f'{label} deflate stream does not end within its compressed data')
    require(len(out) == info.file_size, f'{label} inflates to {len(out)} bytes, not its declared {info.file_size}')
    require(decompressor.unused_data == b'' and decompressor.unconsumed_tail == b'',
            f'{label} has bytes after the end of its deflate stream')
    require(zlib.crc32(out) & 0xFFFFFFFF == info.CRC, f'CRC mismatch in {label}')
    return out


def read_archive(body):
    require(body[:4] == b'PK\x03\x04',
            'not a ZIP archive that starts with a local file header (leading bytes or other data)')
    archive = zip_call(lambda: zipfile.ZipFile(io.BytesIO(body)), 'not a ZIP archive')
    with archive:
        infos = archive.infolist()
        # zipfile rewrites backslashes and drops text after NUL in .filename; check the raw name.
        for info in infos:
            check_entry_name(info.orig_filename)
        names = [info.filename for info in infos]
        require(len({name.casefold() for name in names}) == len(names), 'duplicate entries')
        require(tuple(names) == ENTRIES, f'entries {names} != {list(ENTRIES)}')
        total = 0
        for info in infos:
            label = info.filename
            require(info.compress_type == zipfile.ZIP_DEFLATED, f'{label} is not deflated')
            require(info.date_time == ZIP_TIME, f'{label} has timestamp {info.date_time}')
            require(not info.flag_bits & 0x1, f'{label} is encrypted')
            require(info.flag_bits == 0, f'{label} has general purpose flags {info.flag_bits:#06x}')
            require(info.create_system == 0 and info.external_attr == ZIP_ATTR and info.internal_attr == 0,
                    f'{label} has file attributes system={info.create_system} external={info.external_attr:#x} '
                    f'internal={info.internal_attr:#x}, expected MS-DOS {ZIP_ATTR:#x}')
            require(info.extra == b'' and info.comment == b'', f'{label} has an extra field or a comment')
            require(info.file_size <= MAX_ENTRY_SIZE,
                    f'{label} declares {info.file_size} bytes, over the {MAX_ENTRY_SIZE}-byte entry limit')
            total += info.file_size
        require(total <= MAX_TOTAL_SIZE, f'entries declare {total} bytes in total, over the {MAX_TOTAL_SIZE}-byte limit')
        starts = check_layout(body, archive, infos)
    # Decompress exactly the compressed span that check_layout tied to each local header.
    return {info.filename: inflate(body[start:start + info.compress_size], info)
            for info, start in zip(infos, starts)}


def check_manifest(files, version=VERSION, *, runtime=RUNTIME, skse=SKSE_VERSION):
    try:
        doc = json.loads(files[MANIFEST_ENTRY])
    except (ValueError, RecursionError) as exc:  # includes UnicodeDecodeError and JSONDecodeError
        raise PackageError(f'manifest is not JSON: {type(exc).__name__}: {exc}') from None
    require(isinstance(doc, dict), 'manifest is not an object')
    require(set(doc) == MANIFEST_KEYS, f'manifest keys {sorted(doc)} != {sorted(MANIFEST_KEYS)}')
    require(is_int(doc['schema']) and doc['schema'] == 1, f'manifest schema {doc["schema"]!r} is not the integer 1')
    expected = dict(name=NAME, version=version, runtime=runtime, skse=skse, install_root='Data')
    require({key: doc[key] for key in expected} == expected, 'manifest header mismatch')
    rows = doc['files']
    require(isinstance(rows, list) and all(isinstance(row, dict) and set(row) == MANIFEST_ROW_KEYS for row in rows),
            'manifest files malformed')
    listed = [row['path'] for row in rows]
    require(listed == [name for name in ENTRIES if name != MANIFEST_ENTRY], f'manifest lists {listed}')
    for row in rows:
        data = files[row['path']]
        require(is_int(row['size']) and row['size'] == len(data), f'manifest size mismatch for {row["path"]}')
        require(row['sha256'] == digest(data), f'manifest SHA-256 mismatch for {row["path"]}')
    return digest(files[MANIFEST_ENTRY])


def has_build_path(data):
    # Match complete, readable source locations. Short byte patterns alone
    # also occur in compressed tables and x64 instructions.
    for encoding, pattern in (('utf-8', rb'[A-Za-z]:[\\/][^\0]+\0'),
                              ('utf-16-le', rb'[A-Za-z]\0:\0[\\/]\0(?:(?!\0\0)..)+\0\0')):
        for match in re.finditer(pattern, data, re.DOTALL):
            try:
                text = match.group().decode(encoding)
            except UnicodeDecodeError:
                continue
            if not text.startswith('://', 1) and text[:-1].isprintable():
                return True
    return False


def verify_archive(body, payload=Payload(), repo_ini=REPO_INI):
    files = read_archive(body)
    exports = check_dll(files[DLL_ENTRY], payload.dll)
    check_ini(files[INI_ENTRY], payload.ini, repo_ini)
    if payload.version == BETA2_VERSION:
        require(tuple(exports) == EXPORTS, 'Beta 2 must export exactly the three SKSE symbols')
        for section in ('GlobalLocations', 'MasterSize', 'SourceLists', 'SourceTrial', 'Ahead', 'Wheeler',
                        'DiscoverRoots', 'OverlapStudy', 'LoaderStudy', 'RootTrial', 'AttrTrial', 'EngineTrial',
                        'PluginFiles', 'DynamicCastCache'):
            require(all(section.encode(enc) not in files[DLL_ENTRY] for enc in ('ascii', 'utf-16le')),
                    f'Unexpected experimental module {section}')
    if payload.version in (BETA_VERSION, BETA2_VERSION):
        # Compiler source locations and the CodeView PDB name can disclose
        # local project names even if no other files are shipped.
        require(not has_build_path(files[DLL_ENTRY]), 'beta DLL contains an absolute build path')
    manifest_sha = check_manifest(files, payload.version)
    # The documents are generated from this repository, so they must match byte for byte. A
    # manifest recomputed over edited documents is not enough.
    for name, expected in ((README_ENTRY, readme(payload.version)), (NOTICES_ENTRY, notices(payload.version))):
        require(files[name] == expected, f'{name} differs from the document the repository generates')
    listed = {name: data for name, data in files.items() if name != MANIFEST_ENTRY}
    require(files[MANIFEST_ENTRY] == manifest(listed, payload.version), f'{MANIFEST_ENTRY} is not the canonical manifest')
    return dict(sha256=digest(body), size=len(body), manifest=manifest_sha, exports=exports,
                entries=[dict(path=name, size=len(files[name]), sha256=digest(files[name])) for name in ENTRIES])


def archive_name(body, version=VERSION):
    return f'{NAME}-AE1170-v{version}-' + digest(body)[:10] + '.zip'


def assemble(build_dir, payload=Payload(), repo_ini=REPO_INI):
    """Check the sources and return (archive bytes, receipt) without writing anything."""
    sources = {label: build_dir / f'{NAME}.{label}' for label in ('dll', 'ini')}
    for path in sources.values():
        require(path.is_file(), f'missing build output {path}')
    dll, ini = (sources[label].read_bytes() for label in ('dll', 'ini'))
    exports = check_dll(dll, payload.dll)
    check_ini(ini, payload.ini, repo_ini)
    version = payload.version
    files = {DLL_ENTRY: dll, INI_ENTRY: ini, README_ENTRY: readme(version), NOTICES_ENTRY: notices(version)}
    files[MANIFEST_ENTRY] = manifest(files, version)
    body = write_zip(files)
    require(write_zip(files) == body, 'archive writer is not deterministic')
    checked = verify_archive(body, payload, repo_ini)
    receipt = dict(
        archive=archive_name(body, version), size=len(body), sha256=checked['sha256'], manifest=checked['manifest'],
        name=NAME, version=version, runtime=RUNTIME, skse=SKSE_VERSION, entries=checked['entries'],
        dll=dict(source=str(sources['dll']), size=len(dll), sha256=digest(dll), machine='x64', exports=exports,
                 forbidden_strings_absent=list(FORBIDDEN_STRINGS)),
        ini=dict(source=str(sources['ini']), size=len(ini), sha256=digest(ini),
                 repository=repo_ini.relative_to(ROOT).as_posix() if repo_ini.is_relative_to(ROOT) else str(repo_ini),
                 repository_equal=True),
        licenses=[dict(component=entry.component, file=f'startup/suite/docs/licenses/{entry.file}',
                       sha256=entry.sha256) for entry in LICENSES],
        zip=dict(timestamp='2026-12-15 00:00:00', method='deflate', level=ZIP_LEVEL, order='sorted',
                 create_system=0, external_attr=f'{ZIP_ATTR:#x}', extra_fields=False, comment=False,
                 max_entry_size=MAX_ENTRY_SIZE, max_total_size=MAX_TOTAL_SIZE,
                 python=platform.python_version(), zlib=zlib.ZLIB_RUNTIME_VERSION),
    )
    return body, receipt


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):  # never hide the original error
            temp.unlink(missing_ok=True)
        raise


def build(build_dir, dist=DIST, receipt_path=RECEIPT, payload=Payload(), repo_ini=REPO_INI):
    body, receipt = assemble(build_dir, payload, repo_ini)
    target = dist / receipt['archive']
    if target.exists():
        require(target.read_bytes() == body, f'{target} exists with different bytes')
    else:
        write_bytes(target, body)
    on_disk = target.read_bytes()
    require(on_disk == body, f'{target} changed after writing')
    verify_archive(on_disk, payload, repo_ini)
    write_bytes(receipt_path, (json.dumps(receipt, indent=2, ensure_ascii=False) + '\n').encode())
    return target, receipt


def verify_file(path, payload=Payload(), repo_ini=REPO_INI):
    size = path.stat().st_size
    require(size <= MAX_TOTAL_SIZE, f'{path.name} is {size} bytes, over the {MAX_TOTAL_SIZE}-byte limit')
    body = path.read_bytes()
    result = verify_archive(body, payload, repo_ini)
    if path.name.startswith(f'{NAME}-AE1170-v'):
        require(path.name == archive_name(body, payload.version), f'{path.name} does not match its SHA-256 {result["sha256"]}')
    return dict(archive=path.name, **result)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    releases = cli.add_mutually_exclusive_group()
    releases.add_argument('--beta2', action='store_true', help='use Beta 2 pins, documentation and build directory')
    releases.add_argument('--beta1', action='store_true', help='use Beta 1 pins, documentation and build directory')
    commands = cli.add_subparsers(dest='command', required=True)
    make = commands.add_parser('build', help='package the pinned build outputs')
    make.add_argument('--build-dir', type=Path)
    make.add_argument('--dist', type=Path, default=DIST)
    make.add_argument('--receipt', type=Path)
    check = commands.add_parser('verify', help='verify an existing archive')
    check.add_argument('archive', type=Path, nargs='?', help='default: ZIP named by the release receipt')
    args = cli.parse_args(argv)
    if args.beta2:
        payload, ini, receipt, subdir = BETA2, BETA2_INI, BETA2_RECEIPT, 'beta2'
    elif args.beta1:
        payload, ini, receipt, subdir = BETA, BETA_INI, BETA_RECEIPT, 'beta1'
    else:
        payload, ini, receipt, subdir = Payload(), REPO_INI, RECEIPT, None
    try:
        if args.command == 'build':
            directory = default_build_dir()
            if subdir:
                directory = directory.parents[3] / subdir / 'SkyrimStartup/native/windows/x64/releasedbg'
            receipt = args.receipt or receipt
            target, result = build(args.build_dir or directory, args.dist, receipt, payload, ini)
            result = dict(path=str(target), **result)
        else:
            if args.archive is None:
                record = json.loads(receipt.read_bytes())
                require(isinstance(record, dict) and isinstance(record.get('archive'), str), 'Invalid receipt')
                filename = record['archive']
                require(re.fullmatch(re.escape(f'{NAME}-AE1170-v{payload.version}-') + r'[0-9A-F]{10}\.zip', filename),
                        'Invalid release receipt')
                result = verify_file(DIST / filename, payload, ini)
                require(result['sha256'] == record.get('sha256'), 'Receipt SHA-256 mismatch')
            else:
                result = verify_file(args.archive, payload, ini)
    except (OSError, PackageError, json.JSONDecodeError) as exc:
        print(f'FAIL {exc}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print('PASS', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
