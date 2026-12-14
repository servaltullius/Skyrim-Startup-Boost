"""Build an optional stream consumer. Keep the original parser as the fallback."""
from pathlib import Path
import sys,argparse
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'ahead'))
from oar import SRC,OUT,once,write,generate,inputs


def make():
    files=generate()
    main=inputs()['mainDiscovery.cpp']
    main=once(main,'namespace Parsing { void BeginDiscovery(); }',
              'namespace Parsing { void BeginDiscovery(); namespace Discovery { void startFeed() noexcept; } }')
    main=once(main,'OpenAnimationReplacer::GetSingleton().InitFactories();\n\t\t}',
              'OpenAnimationReplacer::GetSingleton().InitFactories();\n\t\t}\n\t\tParsing::Discovery::startFeed();')
    parser=files.pop(SRC/'ParsingAhead.cpp')
    body=(HERE.parent/'ahead/Ahead.inl').read_text(encoding='utf8')
    body=once(body,'guard.first=guard.arm();\n        armTime=ms(start);',
              'if(!guard.captured){guard.first=guard.arm();armTime=ms(start);}')
    for include in ('Private.h','Guard.h'):
        body=once(body,'#include "'+include+'"','#include "../../../startup/ahead/'+include+'"')
    body=once(body,'struct Context {','''inline std::shared_ptr<Batch>& primed(){
    static auto* p=new std::shared_ptr<Batch>;
    return *p;
}
struct Context {''')
    body=once(body,'auto task=std::make_shared<Batch>(audit);','''auto task=std::move(primed());
        if(task && task->audit!=audit)return;
        if(!task)task=std::make_shared<Batch>(audit);''')
    parser=once(parser,'#include "../../../startup/ahead/Ahead.inl"',
                '#include "../../../startup/stream/DirectoryTable.h"\n'+body)
    parser=once(parser,'struct Snapshot {\n        fs::path base;',
                 'struct Snapshot {\n        bool observed{};\n        fs::path base;')
    parser=once(parser,'inline Snapshot scan(const fs::directory_entry& start)',
                'inline Snapshot scan(const fs::directory_entry& start,bool prepare=true)')
    parser=once(parser,'::startup::ahead::begin(s.roots);','if(prepare)::startup::ahead::begin(s.roots);')
    marker='    inline std::optional<Snapshot> consume('
    parser=once(parser,marker,'#include "../../../startup/stream/Discovery.inl"\n'+marker)
    parser=once(parser,'::startup::ahead::consume();','''::startup::ahead::consume();
            if (s.observed && !confirmed())return {};''')
    parser=once(parser,'if (work.started || StartupBatch::reference()) return;',
                'if (work.started || StartupBatch::reference()) return;\n        Discovery::finishFeed();')
    parser=once(parser,'return Discovery::scan(std::filesystem::directory_entry(',
                'return Discovery::observed(std::filesystem::directory_entry(')
    graph=files.pop(OUT/'Ahead.ninja')
    for old,new in [('mainDiscovery.cpp','mainStream.cpp'),('ParsingAhead.cpp','ParsingStream.cpp')]:
        if graph.count(old)<3:raise ValueError(old)
        graph=graph.replace(old,new)
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerAhead.'+ext,'OpenAnimationReplacerStream.'+ext)
    files[SRC/'mainStream.cpp']=main
    files[SRC/'ParsingStream.cpp']=parser
    files[OUT/'Stream.ninja']=graph
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(make(),parser.parse_args().verify)
