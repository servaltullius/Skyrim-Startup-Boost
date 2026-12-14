"""Apply the local startup patch to a private, pinned KID checkout."""
import subprocess
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KID = ROOT / '.local/kid'
CL = KID / 'extern/CommonLibSSE'


def pin(path, commit):
    actual = subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
    if actual != commit:
        raise RuntimeError(f'Expected {commit} at {path}, found {actual}')


def change(path, before, after):
    data = path.read_text(encoding='utf-8')
    if after in data:
        return
    if data.count(before) != 1:
        raise RuntimeError(f'Unexpected source at {path}')
    path.write_text(data.replace(before, after), encoding='utf-8')


if __name__ == '__main__':
    pin(KID, '95bdd472af4655ff5482732a58696ccd52d4c1a1')
    pin(CL, '37c738cfd4485628e5fa503c9833e6113e4d6abc')
    sig = 'auto format(const RE::FormType& a_formType, FormatContext& a_ctx)'
    change(CL / 'include/RE/F/FormTypes.h', sig, sig + ' const')
    change(KID / 'include/LookupFilters.h', 'namespace Item\n{',
           'namespace Startup { class Index; }\n\nnamespace Item\n{')
    change(KID / 'include/LookupFilters.h', 'Data(RE::TESForm* a_item);',
           'friend class Startup::Index;\n\t\tData(RE::TESForm* a_item);')
    src = KID / 'src/Distribute.cpp'
    change(src, '#include "Distribute.h"', '#include "Distribute.h"\n#include "StartupIndex.h"')
    change(src, '\tForEachDistributable_MT(',
           '\tstd::error_code ec;\n'
           '\tStartup::audit = std::filesystem::exists("Data/SKSE/Plugins/KID-Startup.audit", ec);\n'
           '\tlogger::info("Startup index v0.1.0 audit={}", Startup::audit);\n'
           '\tForEachDistributable_MT(')
    change(src, '\t\tdistribute(a_distributable);', '\t\tStartup::run(a_distributable);')
    for name in ('StartupIndex.h', 'StartupPatterns.h'):
        src, dest = HERE / name, KID / 'include' / name
        if not dest.exists() or src.read_bytes() != dest.read_bytes():
            shutil.copyfile(src, dest)
