"""Generate a diagnostic-only Ninja graph. Leave the measured binary and its sources alone."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT/'.local/oar/src'
OUT = ROOT/'.local/oarOut'


def replace_once(text, original, changed):
    if text.count(original)!=1:
        raise ValueError('Unexpected OAR source: '+original[:40])
    return text.replace(original,changed)


def make():
    graph=(OUT/'build.ninja').read_text(encoding='utf-8')
    file=(SRC/'ReplacerMods.cpp').read_text(encoding='utf-8')
    file=replace_once(file,'#include "ReplacerMods.h"','''#include "ReplacerMods.h"
thread_local uint64_t checkedNames = 0, wrongNames = 0;''')
    file=replace_once(file,'''		if (const auto i = startupNames->find(stringData->animationNames, a_path))
			return *i;''','''		const auto indexed = startupNames->find(stringData->animationNames, a_path);
		std::optional<uint16_t> original;
		for (uint16_t i = 0; i < stringData->animationNames.size(); ++i) {
			if (stringData->animationNames[i].data() == a_path) {
				original = i;
				break;
			}
		}
		++checkedNames;
		wrongNames += indexed != original;
		if (original) return *original;''')
    core=(SRC/'OpenAnimationReplacer.cpp').read_text(encoding='utf-8')
    core=replace_once(core,'\tLocker parseLocker(_animationCreationLock);','''	Locker parseLocker(_animationCreationLock);
	extern thread_local uint64_t checkedNames, wrongNames;
	checkedNames = wrongNames = 0;
	uint64_t checkedLists = 0, checkedRows = 0, checkedPasses = 0, wrongOrder = 0, wrongFlags = 0;
	uint64_t inputState = 14695981039346656037ull;''')
    core=replace_once(core,'\t\t\t\tsubMod->AddReplacementAnimation(','''				for (unsigned char ch : subMod->GetPath()) inputState = (inputState ^ ch) * 1099511628211ull;
				inputState = (inputState ^ i) * 1099511628211ull;
				subMod->AddReplacementAnimation(''')
    core=replace_once(core,'''			replacements->TestInterruptible();
			replacements->TestReplaceOnEcho();
			replacements->SortByPriority(count);''','''			// Replay every original sort on a shadow list. Pointer identity checks ties as well.
			std::vector<ReplacementAnimation*> order;
			bool interrupt = false, echo = false;
			replacements->ForEachReplacementAnimation([&](auto* item) {
				order.push_back(item);
				interrupt |= item->GetInterruptible();
				echo |= item->GetReplaceOnEcho();
			});
			for (size_t n = 0; n < count; ++n) {
				std::ranges::sort(order, [](const auto& a, const auto& b) {
					return a->GetPriority() > b->GetPriority();
				});
			}
			replacements->TestInterruptible();
			replacements->TestReplaceOnEcho();
			replacements->SortByPriority(count);
			size_t pos = 0;
			replacements->ForEachReplacementAnimation([&](auto* item) {
				if (pos >= order.size() || order[pos] != item) ++wrongOrder;
				++pos;
			});
			if (order.size() != pos) ++wrongOrder;
			if (interrupt != replacements->IsOriginalInterruptible() ||
				echo != replacements->ShouldOriginalReplaceOnEcho()) ++wrongFlags;
			checkedPasses += count;
			++checkedLists;
			checkedRows += pos;''')
    core=replace_once(core,'\t\tlogger::info("OARB1 ','''		logger::info("OARA1 {} {} {} {} {} {} {} {} {}", a_stringData->name.data(),
			checkedNames, wrongNames, checkedLists, checkedRows, checkedPasses, wrongOrder, wrongFlags, inputState);
		logger::info("OARB1 ''')
    for name, generated in [('ReplacerMods',file),('OpenAnimationReplacer',core)]:
        (SRC/(name+'Audit.cpp')).write_text(generated,encoding='utf-8',newline='\n')
        graph=graph.replace(name+'.cpp',name+'Audit.cpp')
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacer.'+ext,'OpenAnimationReplacerAudit.'+ext)
    (OUT/'audit.ninja').write_text(graph,encoding='utf-8',newline='\n')


if __name__=='__main__':
    make()
