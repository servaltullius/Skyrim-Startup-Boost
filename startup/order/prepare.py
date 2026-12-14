"""Generate the private, audit-only variant of the unchanged startup index."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.rules.prepare import plan, change, OUT


def create():
    for name,body in plan().items():
        if name.name=='Filtered.ninja':
            name=OUT/'Order.ninja'
            body=body.replace('Queries','Order').replace('.queries.obj','.order.obj')
        else:
            name=OUT/'Order'/name.relative_to(OUT/'Queries')
            if name.name=='StartupIndex.h':
                if sha256(body.encode()).hexdigest()!='b441b88e798429cbeb044b723cbdabe9064664f66a55308aa9f7f78805e910a8':
                    raise ValueError('Index source changed')
                body=change(body,'    template<class T>\n    void run(',''' }
#include "../../../../startup/order/Counterfactual.h"
namespace Startup {
    template<class T>
    void run(''')
                a='        Ids matched, reference;'
                body=change(body,a,a+'''
        PairAudit observed;
        if constexpr (std::is_same_v<T,RE::TESObjectARMO>) observed.select(rules);''')
                a='            Item::Data data(form);'
                body=change(body,a,a+'''
            std::optional<Item::Data> before;
            if constexpr (std::is_same_v<T,RE::TESObjectARMO>) before.emplace(data);''')
                a='            for (auto i : matched) {'
                body=change(body,a,'''            if constexpr (std::is_same_v<T,RE::TESObjectARMO>)
                observed.compare(*before,rules,matched,form->GetFormID());
'''+a)
                a='        auto ms = std::chrono::duration_cast'
                body=change(body,a,'''        if constexpr (std::is_same_v<T,RE::TESObjectARMO>) observed.report();
'''+a)
        if name.exists():
            if name.read_text(encoding='utf8')!=body: raise ValueError(name)
        else:
            name.parent.mkdir(parents=True,exist_ok=True)
            with name.open('x',encoding='utf8',newline='\n') as f:f.write(body)


if __name__=='__main__':
    create()
