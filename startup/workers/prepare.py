"""Generate a private worker-limit experiment on the startup-only OAR source."""
from pathlib import Path
import sys,argparse
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'ties'))
from scoped import scoped,once,write,OUT
from prepare import inputs,SRC

PREFIX='#include "../../../startup/workers/Workers.h"\n'
START=r'''    std::error_code jobError;
    std::unique_ptr<::startup::jobs::Session> team;
    if (Settings::bAsyncParsing && !StartupBatch::reference() &&
        std::filesystem::is_regular_file("Data/SKSE/Plugins/OARStartup.workers",jobError) && !jobError) {
        try { team=std::make_unique<::startup::jobs::Session>(); }
        catch (...) { logger::warn("OAR worker queues unavailable, using standard tasks"); }
    }'''
END=r'''    const auto parents=team?team->parents.size():0;
    const auto leaves=team?team->leaves.size():0;
    const auto rootJobs=team?team->parents.sent.load():0;
    const auto leafJobs=team?team->leaves.sent.load():0;
    team.reset();
    logger::info("OARW1 parents={} leaves={} rootJobs={} leafJobs={} futures={} legacy={}",
        parents,leaves,rootJobs,leafJobs,parseResults.modParseResultFutures.size(),parseResults.legacyParseResultFutures.size());'''


def generate():
    alt=scoped()
    graph=alt[OUT/'Scoped.ninja']
    p=SRC/'OpenAnimationReplacerScoped.cpp'
    engine=alt[p]
    mark='Parsing::ParseResults parseResults;'
    engine=once(engine,mark,mark+'\n'+START)
    mark='logger::info("Added parsed legacy replacer mods.");'
    engine=once(engine,mark,mark+'\n'+END)
    parse=inputs()['ParsingDiscovery.cpp']
    for name,layer in [('ParseModDirectory','true'),('ParseModSubdirectory','false'),('ParseLegacyCustomConditionsDirectory','false')]:
        parse=once(parse,'std::async(std::launch::async, '+name+',','::startup::jobs::submit<'+layer+'>('+name+',')
    new={}
    for stem,body in (('OpenAnimationReplacerScoped',engine),('ParsingDiscovery',parse)):
        orig=stem+'.cpp'
        dest=stem.replace('Discovery','').replace('Scoped','')+'Workers.cpp'
        if graph.count(orig)<2: raise ValueError(orig)
        graph=graph.replace(orig,dest)
        new[SRC/dest]=PREFIX+body
    new[OUT/'Workers.ninja']=graph.replace('OpenAnimationReplacerScoped.','OpenAnimationReplacerWorkers.')
    return new


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    write(scoped(),True)
    write(generate(),args.verify)
