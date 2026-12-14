"""Materialize two local translation units without editing either existing build."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal.prepare import edit
from startup.compiler.rebuild import PRIVATE,digest,need

INPUTS={PRIVATE/'pg59/PGLite/src/Uses.cpp':'6B9973A60BFB164F4C472B09646D0031948F2691373819FF1D34787490B7B5E2',
        PRIVATE/'pgpool80/Plan.cpp':'86D912717968D2E74C37F693FD2246593D99EC2465AEE031CF8C41E80A4BC010'}


def uses(s):
    s=edit(s,'#include "Uses.hpp"','#include "Uses.hpp"\n#include "Settings.h"')
    s=edit(s,'    m_byPath.clear();','''    m_byPath.clear();
    const auto run=::startup::groups::current<1>();
    ::startup::groups::Stats totals;''')
    s=edit(s,'m_byPath[counterpart].push_back(use);','::startup::groups::append(m_byPath[counterpart],use,run.fast,totals);')
    s=edit(s,'m_byPath[path].push_back(use);','::startup::groups::append(m_byPath[path],std::move(use),run.fast,totals);')
    at='    Logger::info("Found {} record model uses of {} meshes", numUses, m_byPath.size());'
    return edit(s,at,'''    Logger::info("StartupGroup1 {} {} {} {} {} {} {} {} {}", ::GetCurrentProcessId(), int(run.fast),
        int(run.check),totals.inserts,totals.growth,totals.oldElements,totals.extraSlots,totals.moves,
        totals.extraSlots * sizeof(RecordUse));
'''+at)


def plan(s):
    s=edit(s,'#include "Plan.hpp"','#include "Plan.hpp"\n#include "Settings.h"\n#include "GroupsAudit.h"')
    s=edit(s,'    const auto& allowed = params.processing.allowedModelRecordTypes;',
           '''    const auto groupsMode=::startup::groups::current<2>();
    ::startup::groups::Stats groupsTally;
    const auto& allowed = params.processing.allowedModelRecordTypes;''')
    s=edit(s,'    std::unordered_set<std::filesystem::path> planned;',
           '''    std::unordered_set<std::filesystem::path> planned;
    if(groupsMode.fast && paths.size()<=1000000) {
        try {
            m_families.reserve(paths.size());
            planned.reserve(paths.size());
        } catch(const std::bad_alloc&) {}
    }''')
    s=edit(s,'''        if (planned.contains(path))
            continue;

        planned.insert(path);''','''        if(groupsMode.fast) {
            if(!planned.insert(path).second)continue;
        } else {
            if(planned.contains(path))continue;
            planned.insert(path);
        }''')
    s=edit(s,'std::unordered_set<const RE::TESModel*> seenElements;',
             '::startup::groups::Seen<const RE::TESModel*> seenElements(groupsMode.fast);')
    s=edit(s,'!seenElements.insert(use.element.model).second','!seenElements.add(use.element.model,groupsTally)')
    s=edit(s,'                const auto context = contextOf(use);','                auto context = contextOf(use);')
    s=edit(s,'''                    Family::Member newMember;
                    newMember.context = context;
                    newMember.attributes = use.attributes;
                    newMember.formKey = use.formKey;
                    family->members.push_back(std::move(newMember));''','''                    if(groupsMode.fast) {
                        auto& dst=family->members.emplace_back();
                        dst.context=std::move(context);
                        dst.attributes=use.attributes;
                        dst.formKey=use.formKey;
                    } else {
                        Family::Member newMember;
                        newMember.context = context;
                        newMember.attributes = use.attributes;
                        newMember.formKey = use.formKey;
                        family->members.push_back(std::move(newMember));
                    }''')
    at='    const auto applyEnd = BatchClock::now();'
    return edit(s,at,at+'''
    ::startup::groups::Output proof;
    if(groupsMode.check)proof.inspect(paths,uses.byPath(),m_families);
    Logger::info("StartupGroup2 {} {} {} {} {} {} {} {} {} {} {} {} {}",::GetCurrentProcessId(),
        int(groupsMode.fast),int(groupsMode.check),groupsTally.shortChecks,groupsTally.spills,
        proof.records,proof.slots,proof.links,proof.members,proof.value,proof.second,
        m_families.size(),m_variantCount);''')


def files():
    out={name:(HERE/name).read_bytes() for name in ('Groups.h','Settings.h','GroupsAudit.h')}
    for path,expected in INPUTS.items():
        need(digest(path)==expected,'input drift')
        transform={'Uses.cpp':uses,'Plan.cpp':plan}[path.name]
        out[path.name]=transform(path.read_text('utf8')).encode('utf8')
    return out
