"""Find repeated search operations on the loader after the first data event."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from startup.stacks.critical_sources import ROOT, LOCAL, measured_sources, load, delivery, frames, clock, check, symbols, store
from startup.stacks.plugin_symbols import readable
from collections import Counter
def select(block):
    def anyfn(s):return any(s in name for name,src in block)
    def file(s):return any(src.split(':')[0]==s for name,src in block)
    if file('KeywordDependencies.h') and anyfn('_Traits_find'):return 'keyword-substring'
    if anyfn('Plan::build'):
        if anyfn('normalizedModelPath'):return 'normalize'
        if anyfn('std::ranges::_Sort') and file('algorithm'):return 'sort'
        if anyfn('Batch') or file('Batch.h'):return 'classify'
        if anyfn('addTargets'):return 'targets'
        if anyfn('::_Hash') or anyfn('::_Uhash'):return 'hash'
        return 'plan-other'
    if anyfn('Uses::build'):return 'uses'
    if anyfn('OfflineOutput::restore'):return 'restore'
    return 'other'
def summarize(d,folder):
    base=load(d/'before.json')
    modules=measured_sources(d,{**base['plugins'],**{k:v['sha'] for k,v in base['B'].items()}})
    out={}
    for tag in ['B6','B7']:
        p=d/tag
        crit=load(folder/(tag+'-critical.json'))
        timing=load(p/'result.json')['timestamps']
        first=delivery(p)['rows'][0]['utc_ns']/1e9
        stacks=[b for t,tid,b in frames(p,'game',crit['pid'],first,clock(timing['menu'])) if tid==crit['loader']]
        check(len(stacks)==crit['sections']['listeners']['samples'],'listener selection')
        out[tag]={}
        for name in ['pglite.dll','po3_keyworditemdistributor.dll']:
            blocks=[[pc for mod,pc in b if mod==name] for b in stacks]
            syms=symbols(modules[name],{pc for b in blocks for pc in b},formatter=readable)
            counts=Counter(select([syms[x] for x in b]) for b in blocks if b)
            check(counts.total()==dict(crit['sections']['listeners']['inclusive'])[name],'stack comparison')
            out[tag][name]={'samples':counts.total(),'groups':dict(counts.most_common())}
    return out


if __name__=='__main__':
    folder=ROOT/'verification/catalogReady'
    result=summarize(LOCAL/'catalogReadyTrial',folder)
    store(folder/'listeners.json',result)
    print(result)
