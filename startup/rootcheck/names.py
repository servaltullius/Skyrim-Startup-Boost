"""Measure raw lookup exclusions without keeping paths or skipping calls."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from startup.rootcheck import prepare as raw
from startup.traversal.prepare import edit

ROOT=raw.ROOT
WORK=ROOT/'.local/names79'
NAMES='unknown extended tooLong otherTree baseCase otherTop dataCase directChild depth innerSlash inputShape badName trailing unknownShape'.split()


def prepare():
    raw.WORK=WORK
    raw.install(physical=True)
    folder=WORK/'src/usvfs_dll'
    (folder/'Classifier.h').write_bytes((raw.HERE/'Classifier.h').read_bytes())
    src=folder/'RootEvidence.h'
    s=edit(src.read_text('utf8'),'#include "Path.h"','#include "Classifier.h"')
    s=edit(s,'struct Stats {','struct Stats {\n    Histogram rejects{};')
    s=edit(s,'++counts.foreign;return','++counts.foreign; ++counts.rejects[static_cast<unsigned>(classify(base,input,normalized))];return')
    s=edit(s,'if(mode==Mode::off)return;','if(mode!=Mode::audit)return;')
    src.write_text(s,encoding='utf8')
    report=folder/'Report.inl'
    ext='\n    log->info("STARTUPNAMES1 {}'+' {}'*len(NAMES)+'",pid,'+','.join(f'r.rejects[{i}]' for i in range(len(NAMES)))+');'
    report.write_text(edit(report.read_text('utf8'),'r.pending,r.foreign);','r.pending,r.foreign);'+ext),encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        raw.integrated.WORK=WORK
        raw.integrated.verify()
    elif not sys.argv[1:]:prepare()
    else:raise ValueError('arguments')
