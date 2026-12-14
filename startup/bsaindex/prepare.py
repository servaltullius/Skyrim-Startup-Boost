"""Private consumer of the standalone directory reader. No edits to the stock source tree."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.compiler.rebuild import PRIVATE, digest, need

HERE = Path(__file__).resolve().parent
LIB = PRIVATE / 'pg59/PGLib'
HEADER = LIB / 'include/common/BethesdaDirectory.hpp'
IMPL = LIB / 'src/common/BethesdaDirectory.cpp'
PINS = {
    HEADER: 'C8C63154252D0F71F0CA700E29EF9AA044ADAA0514E402C357631A50E3D21C7E',
    IMPL: '45DE9043D291CA8CFB2A018B36982E1D59BF844F0BB0E68023E059E4BDF5B234',
}


def edit(code, before, after):
    need(code.count(before) == 1, 'unexpected source context ' + before[:70])
    return code.replace(before, after)


def files():
    for path, pin in PINS.items():
        need(digest(path) == pin, 'original directory implementation changed')
    outputs = {}
    for path in (LIB / 'include').rglob('*'):
        need(path.resolve() == path, 'linked header')
        if path.is_file():
            outputs[path.relative_to(LIB).as_posix()] = path.read_bytes()
    header = HEADER.read_text('utf-8-sig')
    header = edit(header, '#include <bsa/tes4.hpp>', '#include <bsa/tes4.hpp>\n#include "DirectoryView.h"')
    header = edit(header, 'bsa::tes4::archive a,', '::startup::bsa_index::Archive a,')
    header = edit(header, 'bsa::tes4::archive archive;', '::startup::bsa_index::Archive archive;')
    outputs['include/common/BethesdaDirectory.hpp'] = header.encode('utf8')
    outputs['include/common/DirectoryView.h'] = (HERE / 'DirectoryView.h').read_bytes()
    cpp = IMPL.read_text('utf-8-sig')
    cpp = edit(cpp, '#include <algorithm>', '''#include <algorithm>
#include <atomic>
#include <chrono>

namespace {
struct ArchiveStats {
    bool enabled{};
    std::size_t indexed{}, entries{}, native{};
};
thread_local ArchiveStats archiveStats;
std::atomic<std::size_t> archiveReads{};
}''')
    cpp = edit(cpp, 'const bsa::tes4::archive& bsaObj', 'const auto& bsaObj')
    start = cpp.index('        const auto& file = bsaObj[parentPath][filename];')
    stop = cpp.index('\n    }\n\n    if (outFileBytes.empty())', start)
    cpp = cpp[:start] + '''        archiveReads.fetch_add(1, std::memory_order_relaxed);
        const bool found = bsaObj.with_file(parentPath, filename, [&](const bsa::tes4::file& entry) {
            binary_io::any_ostream aos { std::in_place_type<binary_io::memory_ostream> };
            try {
                entry.write(aos, bsaVersion);
            } catch (...) {
                Logger::error(L"Failed to read file: {}", relPath.wstring());
                return;
            }
            outFileBytes = aos.get<binary_io::memory_ostream>().rdbuf();
        });
        if (!found)
            throw std::runtime_error("File not found in BSA archive");''' + cpp[stop:]
    cpp = edit(cpp, '    const std::vector<std::wstring> bsaFiles = bsaLoadOrder();',
               '''    const std::vector<std::wstring> bsaFiles = bsaLoadOrder();
    archiveStats = {};
    std::error_code markerError;
    const auto marker = m_dataDir / L"SKSE" / L"Plugins" / L"SkyrimStartupArchives.fast";
    archiveStats.enabled = std::filesystem::is_regular_file(std::filesystem::symlink_status(marker, markerError))
        && !markerError;
    const auto indexStart = std::chrono::steady_clock::now();''')
    cpp = edit(cpp, '''        addBSAToFileMap(bsaName);
    }
}''', '''        addBSAToFileMap(bsaName);
    }
    const auto indexMs = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - indexStart).count();
    Logger::info("Archive directory enabled={} candidates={} indexed={} entries={} native={} ms={}",
        archiveStats.enabled, bsaFiles.size(), archiveStats.indexed, archiveStats.entries,
        archiveStats.native, indexMs);
    archiveStats = {};
}''')
    cpp = edit(cpp, '    bsa::tes4::archive bsaObj;', '    ::startup::bsa_index::Archive bsaObj;')
    cpp = edit(cpp, '        bsaVersion = bsaObj.read(bsaPath);', '''        bsaVersion = bsaObj.read(bsaPath, archiveStats.enabled);
        if (const auto* view = bsaObj.index()) {
            ++archiveStats.indexed;
            archiveStats.entries += view->count();
        } else ++archiveStats.native;''')
    cpp = edit(cpp, '    for (const auto& [folderKey, folder] : bsaStructPtr->archive) {',
               '    bsaStructPtr->archive.visit([&](const auto& folderKey, const auto& folder) {')
    cpp = edit(cpp, '''            Logger::error(L"Failed to get file pointer from BSA: {}", bsaName);
            continue;
        }
    }
}''', '''            Logger::error(L"Failed to get file pointer from BSA: {}", bsaName);
            return;
        }
    });
}''')
    cpp = edit(cpp, '            file.bsaFile->archive.clear();\n}', '''            file.bsaFile->archive.clear();
    Logger::info("Archive directory reads before engine handover={}",
        archiveReads.exchange(0, std::memory_order_relaxed));
}''')
    outputs[IMPL.name] = cpp.encode('utf8')
    return outputs
