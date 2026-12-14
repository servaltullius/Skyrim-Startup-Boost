"""Run guarded file-only work while the engine creates its graphics device."""
from pathlib import Path
import argparse
from oar import HERE,SRC,OUT,once,write,generate,inputs


def make():
    files=generate()
    main=inputs()['mainDiscovery.cpp']
    main=once(main,'namespace Parsing { void BeginDiscovery(); }',
              'namespace Parsing { void BeginDiscovery(); namespace Discovery { void launch() noexcept; } }')
    main=once(main,'OpenAnimationReplacer::GetSingleton().InitFactories();\n\t\t}',
              'OpenAnimationReplacer::GetSingleton().InitFactories();\n\t\t}\n\t\tParsing::Discovery::launch();')
    parser=files.pop(SRC/'ParsingAhead.cpp')
    body=(HERE/'Ahead.inl').read_text(encoding='utf8')
    body=once(body,'void parse(const std::vector<Entry>& roots){',
              'void parse(const std::vector<Entry>& roots,bool armed=false){')
    body=once(body,'guard.first=guard.arm();\n        armTime=ms(start);',
              'if(!armed){guard.first=guard.arm();armTime=ms(start);}')
    for include in ('Private.h','Guard.h'):
        body=once(body,'#include "'+include+'"','#include "../../../startup/ahead/'+include+'"')
    parser=once(parser,'#include "../../../startup/ahead/Ahead.inl"',body)
    parser=once(parser,'inline Snapshot scan(const fs::directory_entry& start)',
                'inline Snapshot scan(const fs::directory_entry& start,bool prepare=true,bool validateLinks=false)')
    parser=once(parser,'++s.dirs;',r'''++s.dirs;
            if(validateLinks){
                auto a=::GetFileAttributesW(item.path().c_str());
                if(a==INVALID_FILE_ATTRIBUTES || !(a&FILE_ATTRIBUTE_DIRECTORY) ||
                    (a&FILE_ATTRIBUTE_REPARSE_POINT))throw std::runtime_error("directory");
            }''')
    parser=once(parser,'::startup::ahead::begin(s.roots);','if(prepare)::startup::ahead::begin(s.roots);')
    marker='    inline std::optional<Snapshot> consume('
    parser=once(parser,marker,'#include "../../../startup/ahead/Graphics.inl"\n'+marker)
    parser=once(parser,'::startup::ahead::consume();','''::startup::ahead::consume();
            if (!validate(s,start))return {};''')
    parser=once(parser,'if (work.started || StartupBatch::reference()) return;',r'''if(Discovery::graphics().started){
            logger::info("OARG2 pid={} ready={} elapsed={}",::GetCurrentProcessId(),
                int(Discovery::graphics().returned.load()),Discovery::elapsed(Discovery::graphics().start));
            return;
        }
        if (work.started || StartupBatch::reference()) return;''')
    graph=files.pop(OUT/'Ahead.ninja')
    for old,new in [('mainDiscovery.cpp','mainGraphics.cpp'),('ParsingAhead.cpp','ParsingGraphics.cpp')]:
        if graph.count(old)<3:raise ValueError(old)
        graph=graph.replace(old,new)
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerAhead.'+ext,'OpenAnimationReplacerGraphics.'+ext)
    files[SRC/'mainGraphics.cpp']=main
    files[SRC/'ParsingGraphics.cpp']=parser
    files[OUT/'Graphics.ninja']=graph
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(make(),parser.parse_args().verify)
