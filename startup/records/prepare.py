"""Create a guarded Modex v2.2.1 test build from a disposable source archive."""
from pathlib import Path
import argparse
import hashlib
import zipfile

REV = '7e69a4e45cc0f876db7737ee84c877321bcf24ce'
CPP = 'C6BB1681E3E70C5161E8FAB7661086EC6ECCCB9DC5F1ED1CAC958340EFB36D57'
HEADER = '5E9B001ED41F792CBC979D5363E867D9D48FBCC5C0D86AD78ED06D459CF87E39'
LOG = 'E088B2FA01DA2435E935F25D045321CA36E92C9B1D00C5CD60B62C3BAA6DA09B'
PCH = 'D558940E3384B8CA0A8B920AFB58BA4CEC24C6A01EFD270616C980CE1368C790'
METHOD = 'std::unordered_map<RE::FormID, CellRecord>& out_cells)'
NEW_METHOD = METHOD[:-1] + ', ::startup::records::Batch& batch)'
NAME = 'std::string pluginName = ValidateTESFileName(a_file);'
BEFORE = r'''
        const auto mode = batch.begin(*a_file, pluginName);
        const bool eligible = mode == ::startup::records::Status::ok;
        const bool use = eligible && batch.fast && batch.errors == 0 && batch.opened % 64 != 1;
        std::size_t cursor{};
        bool valid = true;
        const auto point = ::startup::records::Batch::Timer::now();
        if (use) {
            ++batch.accelerated;
            for (const auto& cell : batch.index.list) {
                const auto runtimeID = a_file->GetRuntimeFormID(cell.rawID);
                batch.record(cell.rawID, runtimeID, cell.found, cell.edid);
                count += cell.found;
                out_cells.try_emplace(runtimeID, CellRecord{cell.edid, pluginName});
            }
            batch.mapUs += batch.us(point);
        } else {
'''
AFTER = r'''
            batch.originalUs += batch.us(point);
            if (eligible) {
                batch.finish(valid, cursor);
            }
        }
'''
OBSERVE = r'''const std::string_view text = gotEDID ? edid : "";
                batch.record(a_file->currentform.formID, formID, gotEDID, text);
                if (eligible) batch.confirm(cursor++, a_file->currentform.formID, gotEDID, text, valid);
                '''
START = r'''const auto marker = ::GetFileAttributesW(L"Data\\SKSE\\Plugins\\ModexRecords.fast");
        ::startup::records::Batch batch(marker != INVALID_FILE_ATTRIBUTES && !(marker & FILE_ATTRIBUTE_DIRECTORY));
        '''
DECL = 'std::unordered_map<RE::FormID, CellRecord> cellMap;'
END = 'for (const auto& [formID, record] : cellMap)'
PATCHES = {
    'src/Main.cpp': ('20AD59B524AD67AAAF144F15A272D845FCD2B6BB3D6A0C5DDD992A2FC5B689AC', [
        ('#include "core/Hooks.h"', '#include "core/Hooks.h"\n#include "BackgroundIndex.h"'),
        ('case SKSE::MessagingInterface::kPostLoadGame:',
         'case SKSE::MessagingInterface::kInputLoaded:\n\t\t\t::startup::records::begin();\n\t\t\tbreak;\n\t\tcase SKSE::MessagingInterface::kPostLoadGame:')]),
    'src/core/PrettyLog.h': (LOG, [('condition, msg, __VA_ARGS__', 'condition, msg __VA_OPT__(,) __VA_ARGS__')]),
    'src/PCH.h': (PCH, [('using namespace Modex::PrettyLog;', '''using namespace Modex::PrettyLog;
template<class X, class Y> constexpr auto min(X x, Y y) { return x < y ? x : y; }
template<class X, class Y> constexpr auto max(X x, Y y) { return x > y ? x : y; }''')]),
    'src/data/Data.h': (HEADER, [
        ('#pragma once', '#pragma once\nnamespace startup::records { struct Batch; }'), (METHOD, NEW_METHOD)]),
    'src/data/Data.cpp': (CPP, [
        ('#include "Data.h"', '#include "Data.h"\n#include "CellSession.h"'),
        (METHOD, NEW_METHOD), (NAME, NAME + BEFORE),
        ('// Only insert if not already present', OBSERVE + '// Only insert if not already present'),
        ('} while (a_file->SeekNextForm(true));', '} while (a_file->SeekNextForm(true));' + AFTER),
        (DECL, START + DECL),
        ('CacheCells(file, cellMap)', 'CacheCells(file, cellMap, batch)'),
        (END, 'batch.report(cellMap);\n\t\t' + END),
    ]),
}


def prepare(base, check=False):
    root = (base / 'build-modex').resolve(strict=True)
    if root.parent != base.resolve(strict=True) or (root / '.git').exists():
        raise ValueError('Use a disposable archive extraction')
    with zipfile.ZipFile(base / (REV + '.zip')) as z:
        changes = []
        for file, (expected, pairs) in PATCHES.items():
            raw = z.read(file)
            path = root / file
            if not path.resolve().is_relative_to(root) or hashlib.sha256(raw).hexdigest().upper() != expected:
                raise ValueError(file)
            target = raw.decode('utf8')
            for a, b in pairs:
                if target.count(a) != 1:
                    raise ValueError((file, a))
                target = target.replace(a, b)
            data = target.encode('utf8')
            current = path.read_bytes()
            if current == data:
                continue
            if current != raw or check:
                raise ValueError(f'Unexpected file {file}')
            changes.append((path, data))
        for path, data in changes:
            path.write_bytes(data)
        print('Verified', len(PATCHES), 'files, applied', len(changes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base', type=Path, nargs='?', default=Path('.local/study22'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    prepare(args.base, args.check)
