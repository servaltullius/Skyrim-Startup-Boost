"""Check which pre-existing metadata digests differ by just one write.
Generate a temporary probe under the private build folder. Emit only per-run
aggregates, never paths, file data or a directory listing.
"""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.traversal.pair import make,WORK,edit

def main():
    prior={}
    for p in (ROOT/'.local').glob('*Trial/*/SkyrimLoadTrace.log'):
        lines=[x for x in p.read_text(encoding='utf8',errors='replace').splitlines() if x.startswith('SCAN\t')]
        if len(lines)!=6:continue
        g=lines[3].split()
        if g[-2]=='6366383441288697600' and int(g[11])==6873:
            prior.setdefault(int(g[-1]),[]).append(p.parent.parent.name+'/'+p.parent.name)
    trial=ROOT/'.local/reviewScanTrial'
    candidate=json.loads((trial/'ime-after-save.json').read_text())
    when=candidate['write']-504911232000000000
    length=candidate['length']
    print(len(prior),'prior digests')
    if not 2<=len(prior)<=100 or candidate['attributes']!='Archive':raise ValueError('different scope')
    make()
    dest=WORK/'src/usvfs_dll/ScanStats.inl'
    s=dest.read_text(encoding='utf8')
    code='''struct Stamp {
    U write, bytes, attrs;
};
struct Probe {
    std::array<Stamp,8192> records;
    std::size_t used{},target{},found{};
    U previous{};
    void add(const FILE_DIRECTORY_INFORMATION& d,U current){
        if(used==records.size()) return;
        Stamp a{static_cast<U>(d.LastWriteTime.QuadPart),static_cast<U>(d.EndOfFile.QuadPart),d.FileAttributes};
        if(a.write==TIME_TARGETull && a.bytes==BYTE_TARGETull && a.attrs==FILE_ATTRIBUTE_ARCHIVE){
            ++found;
            target=used;
            previous=current;
        }
        records[used++]=a;
    }
    void finish() noexcept {
        if(found!=1 || used==records.size()) return;
        try {
            if(auto log=spdlog::get("usvfs")) {
                constexpr U observations[]={OBSERVATIONS};
                constexpr U inv=INVERSEull;
                for (U original:observations){
                    U h=original;
                    for(auto j=used;j>target+1;){
                        const auto& a=records[--j];
                        h=(h*inv)^a.attrs;
                        h=(h*inv)^a.bytes;
                        h=(h*inv)^a.write;
                    }
                    h=(h*inv)^records[target].attrs;
                    log->info("STARTUPPROOF1 {} {} {} {} {}",GetCurrentProcessId(),used,
                              original,previous,h*inv);
                }
            }
        } catch (...) {}
    }
};
Probe probe;
'''
    code=code.replace('TIME_TARGET',str(when)).replace('BYTE_TARGET',str(length))
    code=code.replace('INVERSE',str(pow(1099511628211,-1,1<<64)))
    code=code.replace('OBSERVATIONS',','.join(str(n)+'ull' for n in sorted(prior)))
    s=edit(s,'void capture(Group& g,',code+'void capture(Group& g,')
    marker='            mix(g.v[metadataHash],static_cast<U>(d.LastWriteTime.QuadPart));'
    s=edit(s,marker,'            if(&g==&result.group[3]) probe.add(d,g.v[metadataHash]);\n'+marker)
    s=edit(s,'    StartupCost::finish();','    StartupCost::finish();\n    probe.finish();')
    dest.write_text(s,encoding='utf8')

if __name__=='__main__':
    main()
