"""Restrict all physical mappings to the subtree watched by the reader."""
from vfs import base,HERE,ROOT
import vfs,sys
WORK=ROOT/'.local/watched47'


def make():
    vfs.pair.WORK=base.WORK=WORK
    vfs.pair.make()
    install(WORK/'src/usvfs_dll')


def install(dst,index=117):
    vfs.install(dst,'usvfsStartupViewV2',index)
    p=dst/'View.h'
    (dst/'Inputs.h').write_bytes((HERE/'Inputs.h').read_bytes())
    s=base.edit(p.read_text('utf8'),'#include <mutex>','#include <mutex>\n#include "Inputs.h"')
    s=base.edit(s,'if(dest.empty() && !node->isDirectory())return 12;',
        '''if(!dest.empty() && !meshesTarget(dest.substr(base.size())))return 15;
        if(dest.empty() && !node->isDirectory())return 12;''')
    p.write_text(s.replace('usvfsStartupViewV1','usvfsStartupViewV2'),encoding='utf8')


if __name__=='__main__':
    vfs.WORK=WORK
    vfs.NAME='usvfsStartupViewV2'
    if sys.argv[1:]==['--verify']:vfs.verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid args')
