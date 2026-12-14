"""Keep a notification owner alive until handoff. Do not ignore signaled handles."""
from pathlib import Path
import hashlib
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.earlyviews import prepare as parent
from startup.traversal.prepare import edit

WORK=ROOT/'.local/earlyViews128b'
GUARD='D388957378B7459E487F69B77DA2E5A3C64ED87EACC1511A0A42FE3F005FB08D'


def watch(s):
    s=edit(s,'    unsigned count{};','    unsigned count{};\n    unsigned noSource{},parentChanged{},invalidParent{},invalidWatch{};')
    return edit(s,'''        if(modName.empty() || ::WaitForSingleObject(parent,0)!=WAIT_TIMEOUT ||
           !watch.poll([this](std::wstring_view s) noexcept { return busy(s); }))return false;''','''        if(modName.empty()){++noSource;return false;}
        auto status=::WaitForSingleObject(parent,0);
        if(status!=WAIT_TIMEOUT){
            if(status==WAIT_OBJECT_0)++parentChanged;
            else ++invalidParent;
            return false;
        }
        if(!watch.poll([this](std::wstring_view s) noexcept { return busy(s); })){
            ++invalidWatch;
            return false;
        }''')


def index(s):
    s=edit(s,'#include <shared_mutex>','#include <shared_mutex>\n#include <condition_variable>')
    return edit(s,'    U deadline{};','''    U deadline{};
    std::condition_variable finish;
    std::mutex untilHandoff;''')


def source(s):
    s=edit(s,'                session->start();','''                session->start();
                // Keep the owner of outstanding change requests alive. Only
                // this worker waits. We still decline all stale notifications.
                std::unique_lock hold(session->untilHandoff);
                const auto stamp=now();
                if(stamp<session->deadline)
                    session->finish.wait_for(hold,std::chrono::microseconds(session->deadline-stamp),
                        [&]{return session->cancelled.load();});
                session->cancelled=true;''')
    s=edit(s,'    if(session)session->cancelled=true;', '''    if(session){
        {std::lock_guard stop(session->untilHandoff);session->cancelled=true;}
        session->finish.notify_one();
    }''')
    return edit(s,'            error=w.guard.watch.error;', '''            error=w.guard.watch.error;
            log->info("STARTUPEARLYCHECK1 {} {} {} {} {}",pid,
                w.guard.noSource,w.guard.parentChanged,w.guard.invalidParent,w.guard.invalidWatch);''')


def build():
    parent.WORK=WORK
    parent.build()
    folder=WORK/'src/usvfs_dll'
    for name,patch in [('Index.h',index),('Early.inl',source),('Guard.h',watch)]:
        f=folder/name
        if name=='Guard.h' and hashlib.sha256(f.read_bytes()).hexdigest().upper()!=GUARD:
            raise ValueError('unknown watch code')
        f.write_text(patch(f.read_text('utf8')),encoding='utf8')


def verify():
    parent.WORK=WORK
    parent.verify()


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
