"""Generate isolated variants from the unchanged Batch source and Ninja graph."""
import argparse
import difflib
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT/'.local/oar/src'
OUT = ROOT/'.local/oarOut'
HASHES = {
    'main.cpp':'c869625f11d1e41a5247c1a7b5de2bec0707db1166f8ea9cecff417d05aacb8f',
    'Parsing.cpp':'28ebfc5a36db4126a7e23cf84f82566b853125da96df1bbe4f44b53e7fa1f6e2',
}


def change(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Unexpected OAR source at '+old[:40])
    return text.replace(old,new)


def make_sources(main, parsing, audit):
    main = change(main,'void MessageHandler(', 'namespace Parsing { void BeginDiscovery(); }\n\nvoid MessageHandler(')
    main = change(main,'case SKSE::MessagingInterface::kDataLoaded:', '''case SKSE::MessagingInterface::kInputLoaded:
        Parsing::BeginDiscovery();
        break;
    case SKSE::MessagingInterface::kDataLoaded:''')
    parsing = change(parsing,'#include <future>', '''#include <future>
#include <mutex>
#include <chrono>
#include "StartupBatch.h"''')
    parsing = change(parsing,'\tvoid ParseDirectory(', (HERE/'StartupDiscovery.inl').read_text(encoding='utf-8')+'\n\n\tvoid ParseDirectory(')
    begin = parsing.index('\t\tfor (std::filesystem::recursive_directory_iterator i(a_directory)')
    end = parsing.index('\n\t\tif (Settings::bAsyncParsing)',begin)
    original = parsing[begin:end]
    if audit:
        # Run the untouched traversal and original processing, checking even the order.
        code = '''        const auto ready = Discovery::consume(a_directory);
        const auto started = Discovery::Clock::now();
        std::vector<std::filesystem::path> seen;
''' + original.replace('i.disable_recursion_pending();\n\t\t\t\t}', 'seen.push_back(entry.path());\n\t\t\t\t\ti.disable_recursion_pending();\n\t\t\t\t}')
        if code.count('seen.push_back') != 2:
            raise ValueError('Unrecognized pruning logic')
        code += '''        size_t errors = !ready || seen.size() != ready->roots.size() ? 1 : 0;
        if (!errors) for (size_t idx=0; idx<seen.size(); ++idx)
            errors += seen[idx].native() != ready->roots[idx].path().native();
        logger::info("OARDcheck {} {} {}", seen.size(), errors, Discovery::elapsed(started));
'''
    else:
        start = original.index('\t\t\t\tstd::string stemString')
        stop = original.index('\n\t\t\t} else {', start)
        body = original[start:stop]
        if body.count('i.disable_recursion_pending();')!=2:
            raise ValueError('Unknown roots')
        # Both branches share the exact mod and legacy parsing code.
        body = body.replace('i.disable_recursion_pending();','return true;')
        code = '''        const auto parseRoot = [&](const std::filesystem::directory_entry& entry) {
''' + body + '''
            return false;
        };
        if (const auto ready = Discovery::consume(a_directory)) {
            for (const auto& entry : ready->roots) parseRoot(entry);
        } else {
            logger::info("OARDfallback");
            for (std::filesystem::recursive_directory_iterator i(a_directory), end; i != end; ++i) {
                auto entry = *i;
                if (!Utils::IsDirectory(entry)) continue;
                if (!IsPathValid(entry.path()) || parseRoot(entry)) i.disable_recursion_pending();
            }
        }
'''
    return {'main.cpp':main, 'Parsing.cpp':parsing[:begin]+code+parsing[end:]}


def make(audit=False):
    name = 'DiscoveryCheck' if audit else 'Discovery'
    graph = (OUT/'build.ninja').read_text(encoding='utf-8')
    files={}
    for path,digest in HASHES.items():
        data=(SRC/path).read_bytes().replace(b'\r\n',b'\n')
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError('Unexpected OAR input '+path)
        files[path]=data.decode('utf-8')
    patch=''
    for path,text in make_sources(files['main.cpp'],files['Parsing.cpp'],audit).items():
        new=path.replace('.cpp', name+'.cpp')
        (SRC/new).write_text(text,encoding='utf-8',newline='\n')
        graph=graph.replace(path,new)
        patch+=''.join(difflib.unified_diff(files[path].splitlines(True),text.splitlines(True),'a/src/'+path,'b/src/'+path))
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacer.'+ext,'OpenAnimationReplacer'+name+'.'+ext)
    (OUT/(name+'.ninja')).write_text(graph,encoding='utf-8',newline='\n')
    if not audit:
        (HERE/'discovery.patch').write_text(patch,encoding='utf-8',newline='\n')


if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('--audit',action='store_true')
    make(cmd.parse_args().audit)
