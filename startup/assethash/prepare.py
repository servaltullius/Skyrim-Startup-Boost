"""Isolated background digest experiment on the order-audited OAR source."""
from pathlib import Path
import sys
import argparse
from hashlib import sha256
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from ties.prepare import OUT,SRC,once,write,generate,inputs

DIGEST='eb7d91707ac963f6ab455b59f9a9e8bfb23b140cc684eb47c659a85e75d760a1'
INCLUDE='#include "../../../startup/assethash/Metadata.h"\n'


def patched():
    existing=generate()
    files=inputs()
    src=SRC/'AnimationFileHashCache.cpp'
    raw=src.read_bytes().replace(b'\r\n',b'\n')
    if sha256(raw).hexdigest()!=DIGEST:
        raise ValueError(src)
    hashfile=once(raw.decode('utf8'),'#include <Utils.h>', '#include <Utils.h>\n'+INCLUDE+
                  '#include "../../../startup/assethash/Background.inl"')
    hashfile=once(hashfile,'// Calculate a hash from the animation file','''const auto hint = ::startup::assets::probe(a_fullPath,lastWriteTime,fileSize);
    if (hint.use) {
        hashCache.SaveHash(a_fullPath,lastWriteTime,fileSize,hint.info->hash);
        return hint.info->hash;
    }
    // Calculate a hash from the animation file''')
    hashfile=once(hashfile,'\n\treturn ret;\n}', '\n    hint.verify(ret);\n\treturn ret;\n}')
    parser=INCLUDE+files['ParsingDiscovery.cpp']
    parser=once(parser,'s.ms = elapsed(begin);','''s.ms = elapsed(begin);
        if (Settings::bFilterOutDuplicateAnimations) ::startup::assets::start(s.roots);''')
    parser=once(parser,'logger::info("OARD1 ', '::startup::assets::consume();\n            logger::info("OARD1 ')
    # Do not change legacy conditions, config selection, partial paths or iteration order.
    for method,kind,expected in [('IsDirectory','true',1),('IsRegularFile','false',3)]:
        call=f'Utils::{method}(fileEntry)'
        if parser.count(call)!=expected:
            raise ValueError(method)
        parser=parser.replace(call,f'::startup::assets::test(fileEntry,{kind},[&] {{ return {call}; }})')
    oar=INCLUDE+existing[SRC/'OpenAnimationReplacerTies.cpp']
    oar=once(oar,'\n\tCreateReplacerMods();','\n\tCreateReplacerMods();\n\t::startup::assets::finish();')
    graph=existing[OUT/'Ties.ninja']
    result={}
    for name,data in [('ParsingDiscovery.cpp',parser),('AnimationFileHashCache.cpp',hashfile),
                      ('OpenAnimationReplacerTies.cpp',oar)]:
        new=name.replace('.cpp','Asset.cpp')
        if graph.count(name)!=3:
            raise ValueError(name)
        graph=graph.replace(name,new)
        result[SRC/new]=data
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerTies.'+ext,'OpenAnimationReplacerAsset.'+ext)
    result[OUT/'Asset.ninja']=graph
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(patched(),parser.parse_args().verify)
