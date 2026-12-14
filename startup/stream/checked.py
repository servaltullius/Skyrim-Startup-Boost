"""Revalidate live file types and reject incomplete requests before use."""
from indexed import SRC,OUT,make as base,once,write
import argparse


def make():
    files=base()
    s=files.pop(SRC/'ParsingIndexed.cpp')
    s=once(s,'#include "../../../startup/stream/Iterator.h"','#include "../../../startup/stream/Status.h"')
    if s.count('::startup::stream::Index')!=5:raise ValueError('type')
    s=s.replace('::startup::stream::Index','::startup::stream::Checked')
    s=once(s,'    long long gatherTime{};', '''    long long gatherTime{};
    ::startup::stream::Status status;''')
    s=once(s,r'*b->listings,fs::path(L"data\\meshes"));',
           r'*b->listings,fs::path(L"data\\meshes"),b->status);')
    s=once(s,'            index.reset();','''            logger::info("OARS5 pid={} inspected={} missing={} reparse={} changed={} error={} longest={}",
                ::GetCurrentProcessId(),status.inspected.load(),status.missing.load(),status.reparse.load(),
                status.changed.load(),status.error.load(),status.longest.load());
            index.reset();''')
    files[SRC/'ParsingChecked.cpp']=s
    graph=files.pop(OUT/'Indexed.ninja').replace('ParsingIndexed.cpp','ParsingChecked.cpp')
    for ext in ('dll','lib','pdb'):
        graph=graph.replace('OpenAnimationReplacerIndexed.'+ext,'OpenAnimationReplacerChecked.'+ext)
    files[OUT/'Checked.ninja']=graph
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(make(),parser.parse_args().verify)
