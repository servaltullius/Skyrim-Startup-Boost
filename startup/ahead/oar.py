"""Prepare file-only work at input time, keeping condition evaluation at DataLoaded."""
from pathlib import Path
from hashlib import sha256
import sys,argparse
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'ties'))
from scoped import scoped,once,write,OUT
from prepare import inputs,SRC
DIGEST='eb7d91707ac963f6ab455b59f9a9e8bfb23b140cc684eb47c659a85e75d760a1'
INC='#include "../../../startup/ahead/Private.h"\n'


def generate():
    existing=scoped()
    result={SRC/'ReplacerModsScoped.cpp':existing[SRC/'ReplacerModsScoped.cpp']}
    graph=existing[OUT/'Scoped.ninja']
    src=SRC/'AnimationFileHashCache.cpp'
    raw=src.read_bytes().replace(b'\r\n',b'\n')
    if sha256(raw).hexdigest()!=DIGEST:
        raise ValueError(src)
    digest=(HERE.parent/'assethash/Background.inl').read_text('utf8').split('void start(')[0]
    digest=once(digest,'struct Handle {','struct Info { std::uint64_t stamp{},size{}; std::string hash; };\nstruct Handle {')+'}\n'
    h=once(raw.decode('utf8'),'#include <Utils.h>', '#include <Utils.h>\n'+INC+digest+
           '#include "../../../startup/ahead/Hash.inl"')
    h=once(h,'// Search cached hashes first','if(auto* reader=::startup::ahead::Reader::current)return reader->calculate(a_fullPath);\n\t// Search cached hashes first')
    parser=inputs()['ParsingDiscovery.cpp']
    parser=once(parser,'#include "Settings.h"','#include "Settings.h"\n#include "../../../startup/ahead/Ahead.inl"')
    parser=once(parser,'s.ms = elapsed(begin);','s.ms = elapsed(begin);\n        ::startup::ahead::begin(s.roots);')
    parser=once(parser,'logger::info("OARD1 ', '::startup::ahead::consume();\n            logger::info("OARD1 ')
    marker='std::vector<ReplacementAnimationFile> ParseAnimationsInDirectory('
    parser=once(parser,marker,'''std::vector<ReplacementAnimationFile> ParseAnimationsInDirectory(const std::filesystem::directory_entry& entry, bool legacy)
    {
        return ::startup::ahead::select(entry, legacy);
    }

    std::vector<ReplacementAnimationFile> ParseOriginalAnimations(''')
    parser=once(parser,'auto res = ParseAnimationsInDirectory(fileEntry, a_bIsLegacy);','auto res = ParseOriginalAnimations(fileEntry, a_bIsLegacy);')
    import re
    parser,n=re.subn(r'(for \(const auto& fileEntry : std::filesystem::(?:recursive_)?directory_iterator\(\w+\)\) \{)',
                       r'\1\n                if(::startup::ahead::Reader::current)::startup::ahead::examine(fileEntry);',parser)
    if n!=4:raise ValueError(n)
    parser=once(parser,'logger::warn("skipping {}{} at {}','if(!::startup::ahead::Reader::current)logger::warn("skipping {}{} at {}')
    oar=INC+existing[SRC/'OpenAnimationReplacerScoped.cpp']
    oar=once(oar,'Parsing::ParseResults parseResults;', '::startup::ahead::Closing closeAhead;\n\tParsing::ParseResults parseResults;')
    for name,new,data in [('ParsingDiscovery.cpp','ParsingAhead.cpp',parser),
                           ('AnimationFileHashCache.cpp','AnimationFileHashCacheAhead.cpp',h),
                           ('OpenAnimationReplacerScoped.cpp','OpenAnimationReplacerAhead.cpp',oar)]:
        if graph.count(name)!=3:raise ValueError(name)
        graph=graph.replace(name,new)
        result[SRC/new]=data
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerScoped.'+ext,'OpenAnimationReplacerAhead.'+ext)
    result[OUT/'Ahead.ninja']=graph
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(generate(),parser.parse_args().verify)
