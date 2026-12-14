"""Batch-local ordered data for two independently built consumers."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.buffers.prepare_groups import files as groups,INPUTS
from startup.traversal.prepare import edit
from startup.compiler.rebuild import PRIVATE,digest,need

KID=PRIVATE/'kidVS/Rules/src/LookupForms.cpp'
DEPS=PRIVATE/'trained84/kid/include/KeywordDependencies.h'
SOURCE='B0B8941E148EBBD6C8E77B9A62FF23B59A803B755D8927CFB2E66005CEE176BF'
HEAD='02CA9AD823506EE2A56818F74E39CAA989EF390A72FF5545FC3B6F2DCCA860E3'


def extra():
    return {name:(HERE/name).read_bytes() for name in ('Order.h','OrderedMode.h')}


def kid():
    need(digest(KID)==SOURCE and digest(DEPS)==HEAD,'keyword source changed')
    src=KID.read_text('utf8')
    src=edit(src,'../../../../startup/rules/Activity.h','../../../startup/rules/Activity.h')
    src=edit(src,'#include "KeywordDependencies.h"','#include "OrderedMode.h"\n#include "KeywordDependencies.h"')
    src=edit(src,'::startup::rules::Lifetime scope;','''::startup::rules::Lifetime scope;
        ::startup::ordered::Counts searchBatch;''')
    src=edit(src,'Dependencies::ResolveKeywords(a_distributable);','Dependencies::ResolveKeywords(a_distributable,searchBatch);')
    src=edit(src,'scope.work.report();','''scope.work.report();
        const auto& t=searchBatch;
        logger::info("OrderK1 {} {} {} {} {} {} {} {} {} {} {} {} {}",::GetCurrentProcessId(),
                      int(t.flags.fast),int(t.flags.audit),t.total,t.eligible,t.indexed,t.grams,t.searched,
                      t.candidates,t.checked,t.different,t.used,t.scanned);''')
    header=DEPS.read_text('utf8')
    header=edit(header,'void ResolveKeywords(Distributable<T>& keywords)',
                'void ResolveKeywords(Distributable<T>& keywords,::startup::ordered::Counts& searchBatch)')
    point='keyword_less::RelativeOrderMap orderMap;'
    header=edit(header,point,'''::startup::ordered::FirstSubstring<RE::BGSKeyword*> searchIndex;
            // The keyword map is complete after call_once and read-only for this type.
            if ((searchBatch.flags.fast || searchBatch.flags.audit) && !searchBatch.different) {
                std::size_t needed=0;
                for(const auto& item:keywordForms){
                    for(const auto& word:item.filters.processedFilters.ANY)
                        if(word.size()>=3)++needed;
                    if(needed>=12)break;
                }
                if(needed>=12 && allKeywords.size()>=64){
                    ++searchBatch.eligible;
                    if(searchIndex.build(std::as_const(allKeywords))){
                        ++searchBatch.indexed;
                        searchBatch.grams+=searchIndex.grams();
                    }
                }
            }
            '''+point)
    point='const auto containsKeyword = [&](const std::string& name) -> RE::BGSKeyword* {'
    header=edit(header,point,point+'''
                    const auto original=[&]() -> RE::BGSKeyword* {''')
    header=edit(header,'if (keywordName.contains(name)) {',
                '++searchBatch.scanned;\n                        if (keywordName.contains(name)) {')
    header=edit(header,'return nullptr;','''return nullptr;
                    };
                    return searchBatch.match(searchIndex,name,original);''')
    return {**extra(),KID.name:src.encode(),DEPS.name:header.encode()}


def pg():
    files=groups()
    s=files['Plan.cpp'].decode('utf-8')
    s=edit(s,'#include "Settings.h"','#include "Settings.h"\n#include "OrderedMode.h"')
    s=edit(s,'    // Planned in path order,', '''    const auto selection=::startup::ordered::mode();
    ::startup::ordered::PathOrder<Uses::UsesByPath> sortedIndex;
    const auto orderStart=std::chrono::steady_clock::now();
    const bool complete=(selection.fast || selection.audit) && sortedIndex.build(uses.byPath());
    std::uint64_t verifiedNames=0, wrongNames=0, claimed=0, skipped=0, directUses=0, singletons=0;
    // Planned in path order,''')
    s=edit(s,'''    for (const auto& [path, recordUses] : uses.byPath())
        paths.push_back(path);
    std::ranges::sort(paths);''','''    if (!selection.fast || !complete || selection.audit) {
        for (const auto& [path, recordUses] : uses.byPath())
            paths.push_back(path);
        std::ranges::sort(paths);
        if (complete) {
            for(std::size_t i=0;i<paths.size();++i){
                ++verifiedNames;
                if(paths.at(i).native()!=sortedIndex.path(i).native() ||
                   &uses.byPath().at(paths.at(i))!=&sortedIndex.value(i))++wrongNames;
            }
        }
    } else {
        for(std::size_t i=0;i<sortedIndex.size();++i)paths.push_back(sortedIndex.path(i));
    }
    const bool ordered=selection.fast && complete && !wrongNames;
    const auto orderCost=std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now()-orderStart).count();''')
    s=edit(s,'planned.reserve(paths.size());','if(!ordered)planned.reserve(paths.size());')
    s=edit(s,'''        if(groupsMode.fast) {
            if(!planned.insert(path).second)continue;''','''        if(ordered) {
            if(sortedIndex.taken(batchIndex)){++skipped;continue;}
        } else if(groupsMode.fast) {
            if(!planned.insert(path).second)continue;''')
    s=edit(s,'const auto& pathUses = uses.byPath().at(path);',
             '''const auto& pathUses = ordered ? sortedIndex.value(batchIndex) : uses.byPath().at(path);
        if(ordered)++directUses;''')
    s=edit(s,'''            if (!counterpart.empty() && uses.byPath().contains(counterpart) && !planned.contains(counterpart)
                && !isExcluded(counterpart)) {
                family->basePaths.push_back(counterpart);
                planned.insert(counterpart);''','''            const auto pos=ordered && !counterpart.empty() ?
                sortedIndex.available(counterpart,batchIndex) : sortedIndex.size();
            if (!counterpart.empty() && (ordered ? pos<sortedIndex.size() :
                    (uses.byPath().contains(counterpart) && !planned.contains(counterpart)))
                && !isExcluded(counterpart)) {
                family->basePaths.push_back(counterpart);
                if(ordered){sortedIndex.claim(pos);++claimed;}
                else planned.insert(counterpart);''')
    s=edit(s,'for (const auto& use : uses.byPath().at(family->basePaths.at(pathIndex))) {',
        '''const bool single=ordered && family->basePaths.size()==1;
            for (const auto& use : (single ? pathUses : uses.byPath().at(family->basePaths.at(pathIndex)))) {''')
    s=edit(s,'''                const auto named = Uses::normalizedModelPath(use.element.model->GetModel());
                for (std::size_t i = 0; i < family->basePaths.size(); i++)
                    if (family->basePaths.at(i) == named)
                        recordPath = i;''','''                const auto* sourceName=use.element.model->GetModel();
                if (single) ++singletons;
                // A single base path can only yield index zero. Keep calling the
                // live getter. Preserve the full path choice for every pair.
                if (!single || selection.audit) {
                    const auto named = Uses::normalizedModelPath(sourceName);
                    for (std::size_t i = 0; i < family->basePaths.size(); i++)
                        if (family->basePaths.at(i) == named)
                            recordPath = i;
                }''')
    point='    ::startup::groups::Output proof;'
    s=edit(s,point,'''    Logger::info("OrderP2 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",::GetCurrentProcessId(),
        int(selection.fast),int(selection.audit),int(complete),int(ordered),verifiedNames,wrongNames,
        claimed,skipped,directUses,singletons,paths.size(),orderCost,\n        sortedIndex.separators(),int(sortedIndex.resorted()));
'''+point)
    return {**files,**extra(),'Plan.cpp':s.encode('utf8')}
