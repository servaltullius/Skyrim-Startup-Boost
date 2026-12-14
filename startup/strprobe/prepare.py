"""Measure string-pool fallbacks without selecting or changing the lookup result."""
from pathlib import Path
import sys,argparse
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.sharedstrings import prepare as shared
from startup.traversal.prepare import edit
from startup.sharedstrings.build_profile import rebuild


def base(s,header):
    shared_code=shared.patch(s)
    embed=(shared.HERE/'ExactIndex.h').read_text('utf8').replace('#pragma once','')
    return edit(shared_code,'#include "ExactIndex.h"',embed+'\n#include "'+header+'"')


def patch(s):
    s=base(s,'Measure.h')
    name='        namespace ss = ::startup::sharedstrings;'
    s=edit(s,name,name+'\n        namespace spm = ::startup::strprobe;')
    first='            o_InsertAtHead(out, text, bucket, length, size, wide);'
    s=edit(s,first,first+'\n            if (!wide) ++spm::inserts;')
    for kind,args,label in [('CI','SpEntry** out, const char* text, std::uint32_t bucket, std::uint32_t length','ciOther'),
                            ('CS','const char** outStrPtr, const char* text','csOther')]:
        anchor='        void Hook_Lookup'+kind+'('+args+')\n        {'
        s=edit(s,anchor,anchor+'\n            spm::Scope measure(spm::'+label+');')
    for key,body in [
        ('if (!ascii || actualLen != length) {','measure.kind = ascii ? spm::ciLength : spm::ciHigh;'),
        ('++st.ciHits;', 'measure.kind = spm::ciHit;'),
        ('++st.ciMisses;', 'measure.kind = spm::ciMiss;'),
        ('!outStrPtr || !text || !text[0]) {',
         'measure.kind = !g_allowCsBuild.load(std::memory_order_acquire) ? spm::csEarly : spm::csNull;'),
        ('if (!ascii || bCS == bCI) {','measure.kind = spm::bypass(ascii,bCS==bCI);'),
        ('++stCI.csHits;', 'measure.kind = spm::csFirst;'),
        ('++stCS.csHits;', 'measure.kind = spm::csSecond;'),
        ('++stCS.csMisses;', 'measure.kind = spm::csMiss;')]:
        s=edit(s,key,key+'\n                '+body)
    name='            Log("[SharedString1] at %s'
    return edit(s,name,'''            LARGE_INTEGER freq{};
            QueryPerformanceFrequency(&freq);
            for (unsigned i=0; i<spm::count; ++i) {
                const auto& row=spm::metrics[i];
                Log("[PoolWork1] %s %lu %u %llu %llu %llu %llu %llu %lld", when,
                    GetCurrentProcessId(), i, row.calls.load(), row.inserted.load(),
                    row.samples.load(), row.ticks.load(), row.longest.load(), freq.QuadPart);
            }
'''+name)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--build',action='store_true')
    args=ap.parse_args()
    p=args.folder.resolve()
    header=HERE/'Measure.h'
    if args.build:
        rebuild(p/'optimized',p/'source',header=header,transform=patch)
    else:
        shared.prepare(ROOT/'.local/audit8/FasterSaveAndStartupLoading',p/'source',transform=patch,header=header)
