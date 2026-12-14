"""Build a cell reader that rechecks all active file bytes and rotates costly samples."""
from pathlib import Path
import hashlib,sys,re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.compiler.rebuild import PRIVATE,digest,need
from startup.compiler.replace_units import rebuild
from startup.traversal.prepare import edit

IN=PRIVATE/'study22/build-modex/src'
SRC=ROOT/'startup/records'
C=IN/'data/Data.cpp'
M=IN/'Main.cpp'
PREV={C:'A1E7CD226E9217CAF2F5BE01E3026FC2C6F882AC1DE84339779AFE0D9827BFC4',
      M:'44010F65652FBB7CE217B25C2D3605C503A6CBFE60C2D623B366273CEB548016',
      SRC/'CellSession.h':'4B5D2389882AADAD287AA4F69835E1B26ECE6F0750ADE659B792885B1AEC84F2',
      SRC/'BackgroundIndex.h':'8A4C8D77184E27837C522164516C00DEE6123FBD7A2C4227288120A3060860B2',
      SRC/'CellIndex.h':'32C5486E9AD6BB2718CF4A5AB668997EEEC48AE107D3807A5FD4149C3CB85217',
      SRC/'RecordReader.h':'D37B96382F4CBAE98D058293D951748A54E98E55007FC3FAFFE256CC540A1C7A'}
PINS=('247B12A39A0ABE7EF7615767498DC5CFB7757CB5729ACA26342C661441F950C9',
      'F202762D3B14FB37B6A2072CEB666FFC6B329D5BBD654B77248D16478E50B2AB',
      'E807540DF3EF388854F64DB759284B9AD4AA411C2FD37E47794254F3605DCECC')


def sources():
    for p,v in PREV.items():
        need(digest(p)==v,p.name+' changed')
    fixture={name:(HERE/name).read_bytes() for name in ['Proof.h','Assurance.inl']}
    build=hashlib.sha256()
    for part in [*PINS,*PREV.values(),digest(Path(__file__)),*(digest(HERE/name)for name in fixture)]:
        build.update(bytes.fromhex(part))
    h=(SRC/'BackgroundIndex.h').read_text('utf8')
    h=edit(h,'#include "CellIndex.h"','#include "CellIndex.h"\n#include "Proof.h"')
    h=edit(h,'    Identity identity;','    Identity identity;\n    receipt::Digest contents{};')
    h=edit(h,'    std::uint64_t scanned{},','    std::uint64_t hashUs{};\n    std::uint64_t scanned{},')
    h=edit(h,'            decltype(entry.cells.scratch){}.swap(entry.cells.scratch);','''            const auto tick=Timer::now();
            entry.contents=receipt::hash(buffer.get(),size);
            set->hashUs+=std::chrono::duration_cast<std::chrono::microseconds>(Timer::now()-tick).count();
            decltype(entry.cells.scratch){}.swap(entry.cells.scratch);''')
    fixture['BackgroundIndex.h']=h.encode()
    s=(SRC/'CellSession.h').read_text('utf8')
    s=edit(s,'struct Batch {','#define RECEIPT_BUILD "'+build.hexdigest()+'"\n#include "Assurance.inl"\n#undef RECEIPT_BUILD\n\nstruct Batch {\n    Assurance proof;')
    s=edit(s,'    void report(const Map& result) const {','    void report(const Map& result) {')
    s=edit(s,'            offsetZero, header, other, objects, compressed, output, indexUs, mapUs, originalUs, elapsed);',
           '''            offsetZero, header, other, objects, compressed, output, indexUs, mapUs, originalUs, elapsed);
        proof.seal(opened,errors,states[0],compared,matches,matchedFiles,sequence.value,final.value);''')
    fixture['CellSession.h']=s.encode()
    m=M.read_text('utf8')
    # The default CommonLib logger truncates this file inside Init as well.
    # Read the last completed proof first, keeping both logging setups intact.
    loc='SKSE::Init(a_skse);'
    m=edit(m,loc,'''try {
        if (const auto* declaration=SKSE::PluginDeclaration::GetSingleton()) {
            if (auto logs=SKSE::log::log_directory())
                ::startup::receipt::capture(*logs/std::format("{}.log",declaration->GetName()));
        }
    } catch (...) { /* previous run unavailable */ }
    '''+loc)
    fixture[M.name]=m.encode()
    c=C.read_text('utf8')
    c=edit(c,'#include "Data.h"','#include "data/Data.h"')
    c=edit(c,'        std::unordered_map<RE::FormID, CellRecord> cellMap;',
            '''        batch.proof.open(*dataHandler,batch.source.get(),batch.fast,REL::Module::get().version().pack());
        std::unordered_map<RE::FormID, CellRecord> cellMap;''')
    c=edit(c,'const bool use = eligible && batch.fast && batch.errors == 0 && batch.opened % 64 != 1;',
            'const bool use = batch.proof.use(*a_file,batch.index,batch.opened,eligible,batch.fast,batch.errors);')
    c=edit(c,'            batch.originalUs += batch.us(point);','''            const auto referenceTime=batch.us(point);
            batch.originalUs += referenceTime;
            batch.proof.inspected(batch.opened,referenceTime);''')
    fixture[C.name]=c.encode()
    return fixture


if __name__=='__main__':
    if len(sys.argv)!=2 or not re.fullmatch(r'[a-zA-Z0-9_-]+',sys.argv[1]):raise ValueError('new local build folder')
    rebuild(PRIVATE/sys.argv[1],key='mx',inputs=(C,M),sources=sources,pins=PINS)
