"""Prepare a local, source-only form-table experiment. No installer or game paths."""
from pathlib import Path
import hashlib, shutil, subprocess, argparse
import pefile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ORIGINAL=ROOT/'.local/engineForms95'
WORK=ROOT/'.local/paged95'
COMMIT='af982b0b57d8d8935686faaf1f8c49508baf0bd1'
LIBRARY='1533381f7e431c2d1c37ace868ffd9442ccbb2c3'


def same(condition, why):
    if not condition:raise ValueError(why)


def replace(s, old, new, count=1):
    same(s.count(old)==count,'unexpected upstream structure '+old[:48])
    return s.replace(old,new)


def git(*args):
    return subprocess.check_output(['git','-C',str(ORIGINAL),*args]).decode('utf8').strip()


def cache_source(s):
    s=replace(s,'#include "tree_lod_reference_caching.h"',
              '#include "tree_lod_reference_caching.h"\n#include "../formpages/Plugin.h"')
    start=s.index('        using HashMap =')
    end=s.index('#ifdef SKYRIM_AE',start)
    s=s[:start]+'''        namespace pages = ::startup::formpages::plugin;

        inline RE::TESForm* TESForm_GetFormByNumericId(RE::FormID id)
        {
            auto& table = pages::cache();
            if (auto* cached = table.find(id)) return cached;
            auto* form = RE::TESForm::LookupByID(id);
            if (form) table.prime(id, form);
            return form;
        }

'''+s[end:]
    s=replace(s,'            const std::uint8_t  masterId = (*a_formIdPtr & 0xFF000000) >> 24;',
              '            const auto id = *a_formIdPtr;',4)
    s=replace(s,'g_formCache[masterId].erase(baseId);','pages::cache().erase(id);',2)
    s=replace(s,'''                HashMap::accessor a;
                if (!g_formCache[masterId].emplace(a, baseId, formPointer)) {
                    logger::trace("replacing an existing form in form cache"sv);
                    a->second = formPointer;
                }

                TreeLodReferenceCaching::detail::RemoveCachedForm(baseId);''','''                pages::cache().publish(id, formPointer, [baseId](bool replaced) {
                    if (replaced) logger::trace("replacing an existing form in form cache"sv);
                    TreeLodReferenceCaching::detail::RemoveCachedForm(baseId);
                });''',2)
    s=replace(s,'            for (auto& map : g_formCache)\n                map.clear();',
              '            pages::cache().clear();',2)
    s=replace(s,'        detail::ReplaceFormMapFunctions();',
              '        ::startup::formpages::plugin::start();\n        detail::ReplaceFormMapFunctions();')
    same('g_formCache' not in s and s.count('RemoveCachedForm(baseId)')==4,'cache owners')
    return s


def main_source(s):
    s=replace(s,'#include "settings.h"','#include "settings.h"\n#include "formpages/Plugin.h"')
    for event,stage in [('kDataLoaded','data'),('kPostLoadGame','save')]:
        begin='    case SKSE::MessagingInterface::'+event+':\n        {'
        s=replace(s,begin,begin+'\n            ::startup::formpages::plugin::report("'+stage+'");')
    return s


def prepare():
    same(not WORK.exists() and not WORK.is_symlink(),'new working folder required')
    same(git('rev-parse','HEAD')==COMMIT and
         git('-C','extern/CommonLibSSE','rev-parse','HEAD')==LIBRARY and
         git('status','--porcelain')=='','upstream checkout')
    # Copy tracked project files only. CommonLibSSE is built from its separately
    # verified submodule with CommonLibPath set at configure time.
    WORK.mkdir()
    for rel in git('ls-files','-z').split('\0'):
        if not rel or rel=='extern/CommonLibSSE':continue
        p=ORIGINAL/rel
        same(p.resolve()==p and p.is_file() and p.is_relative_to(ORIGINAL),'checkout path')
        q=WORK/rel
        q.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,q)
    for file,edit in [('src/patches/form_caching.h',cache_source),('src/main.cpp',main_source)]:
        target=WORK/file
        target.write_text(edit(target.read_text('utf8')),encoding='utf8',newline='\n')
    (WORK/'src/formpages').mkdir()
    for n in ['Index.h','Original.h','Plugin.h']:
        shutil.copyfile(HERE/n,WORK/'src/formpages'/n)


def properties(image):
    with pefile.PE(str(image),fast_load=True) as pe:
        pe.parse_data_directories(directories=[0,1,13])
        return dict(machine=pe.FILE_HEADER.Machine,
                    exports={e.name.decode('ascii'):e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols},
                    dependencies=sorted(e.dll.decode('ascii').lower()
                        for name in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT')
                        for e in getattr(pe,name,[])),
                    characteristics=pe.OPTIONAL_HEADER.DllCharacteristics)


def verify():
    a=ROOT/'.local/efBuild95/EngineFixes.dll'
    b=ROOT/'.local/efPaged95/EngineFixes.dll'
    for n in ['Index.h','Original.h','Plugin.h']:
        same((HERE/n).read_bytes()==(WORK/'src/formpages'/n).read_bytes(),'header drift')
    for file,edit in [('src/patches/form_caching.h',cache_source),('src/main.cpp',main_source)]:
        same((WORK/file).read_text('utf8')==edit((ORIGINAL/file).read_text('utf8')),'source drift')
    x,y=properties(a),properties(b)
    same(x==y and x['machine']==0x8664,'changed binary interface')
    same(b'StartupFormPages1' in b.read_bytes() and b'StartupFormPages1' not in a.read_bytes(),'wrong build')
    print('exports',sorted(y['exports']),'dependencies',len(y['dependencies']))
    print(hashlib.sha256(b.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--verify',action='store_true')
    if p.parse_args().verify:verify()
    else:prepare()
