"""Reuse the original cache's equivalence tests with the opportunistic path selected."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.singleread.prepare import WORK,generated,replace,same


def source():
    original=(ROOT/'tests/FormPages.cpp').read_text('utf8')
    original=original.replace('../startup/formpages/','')
    original=replace(original,'auto& cache = *table;','auto& cache = *table;\n    cache.startup(true);')
    original=replace(original,'auto& c=*table;','auto& c=*table;\n    c.startup(true);')
    original=replace(original,'old->prime(5,&objects[1]);','store->startup(true);\n    old->prime(5,&objects[1]);')
    original=replace(original,'live->prime(0,&objects[1]);','live->startup(true);\n    live->prime(0,&objects[1]);')
    original=replace(original,'std::uint64_t measure(Mode mode) {','std::uint64_t measure(Mode mode,bool single) {')
    original=replace(original,'    Key r=15377;','    table->startup(single);\n    Key r=15377;')
    start=original.index('    std::printf("synthetic mode')
    end=original.index('    return total;',start)
    original=original[:start]+r'''    NEED(s.reads==4*count && s.hits==s.reads && s.singleHits==s.single);
    if(single) NEED(s.single>0);
    else NEED(!s.single);
    table->startup(false);
    for(unsigned i=0;i<count;++i) NEED(table->find(id(next(r)&(count-1))));
    auto after=table->snapshot();
    NEED(after.single==s.single && after.reads==s.reads+count && after.hits==after.reads);
    std::printf("synthetic %d %.6f %.6f %llu %llu\n",
        int(single),std::chrono::duration<double>(middle-begin).count(),
        std::chrono::duration<double>(end-middle).count(),s.single,total);
'''+original[end:]
    start=original.index('    auto reference=measure(Mode::reference);')
    original=original[:start]+'''    auto reference=measure(Mode::accelerated,false);
    for(bool single:{true,true,false,false,true}) NEED(measure(Mode::accelerated,single)==reference);
    handoff();
}
'''
    return replace(original,'int main() {', (ROOT/'startup/singleread/Handoff.inl').read_text('utf8')+'\nint main() {')


if __name__=='__main__':
    for n,s in generated().items():
        same((WORK/'src/formpages'/n).read_text('utf8')==s,'changed headers')
    with (WORK/'SingleRead.cpp').open('x',encoding='utf8') as f:f.write(source())
