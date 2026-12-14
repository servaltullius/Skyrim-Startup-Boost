"""Prepare an optional, per-launch directory inventory before the first SKSE event."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.shareddirs import prepare as base
from startup.traversal.prepare import edit

WORK=ROOT/'.local/earlyViews128'
PINS={
    'Collect.inl':'FCCC76C180F47947FD534A064D586DB9347E0EAFC9A322ABEA327314766898C0',
    'Index.h':'829BEF1797BA9AD677168588EA757414DC7A1362216FCC3AD69FB1C11617182B',
    'mo2_252_accel.cpp':'4DEF526CD381B12AA7C38D8EDD2AAFB4E1B0553D8FCF0C7C3DB127FD05AA1269',
    'Report.inl':'F9C281B982994AC2092052ABC5B1FE3987648D7D676FE9CC1A84A3178A6AC91E',
    'Start.inl':'1B2E77EFE145B1F8FFFDE9B8B94014BB528F849F2105663E278092137FC7F45A'}


def index(s):
    return edit(s,'    unsigned mode{};', '''    unsigned mode{},extra{};
    U deadline{};
    std::atomic_bool prepared{};''')


def collect(s):
    s=edit(s,'path& data){','path& data,bool early,bool extra){')
    s=edit(s,'items.reserve(260000);','items.reserve(early?32000:260000);')
    return edit(s,'        for(auto branch:',r'''        if(extra){
            const auto pluginRoot=ctx->redirectionTable()->findNodeView(root+"\\SKSE");
            if(pluginRoot.get() && pluginRoot->isDirectory())
                gather(pluginRoot.get().get(),items,0);
        }
        if(early)return items;
        for(auto branch:''')


def start(s):
    s=edit(s,'#include "Collect.inl"','#include "Collect.inl"\n#include "Early.inl"')
    s=edit(s,'auto paths=request(data);','auto paths=request(data,deadline!=0,extra!=0);')
    s=edit(s,'    if(!enabled.load(std::memory_order_acquire))return false;', '''    if(!enabled.load(std::memory_order_acquire)){
        if(!initialAllowed.load(std::memory_order_acquire))return false;
        try{
            auto session=initial().load();
            if(!session || !session->prepared.load(std::memory_order_acquire))return false;
            if(now()>=session->deadline){
                session->cancelled=true;
                initialAllowed.store(false,std::memory_order_release);
                return false;
            }
            return session->find(local,layout,work);
        }catch(...){return false;}
    }''')
    return edit(s,'            ++counts.different;', '''            ++counts.different;
            if(extra)unusable=true;''')


def report(s):
    return edit(s,'            session->mode=mode;', '''            const auto extension=finishInitial();
            session->extra=mode && extension==mode ? extension : 0;
            session->mode=mode;''')


def acceleration(s):
    s=edit(s,'namespace usvfs::mo2accel\n{', '''namespace startup::catalog {
void startInitial(const wchar_t* data,unsigned mode) noexcept;
}
namespace usvfs::mo2accel
{''')
    return edit(s,'    startSkyrimSkseDllPrefetch(ctx, exePath);',r'''    startSkyrimSkseDllPrefetch(ctx, exePath);
    const auto savedError=::GetLastError();
    try {
      if(ctx && !isMasterAccelDisabled()){
        const auto data=(exePath.parent_path()/L"Data").wstring();
        const auto prefix=ush::string_cast<std::string>(data,ush::CodePage::UTF8)+"\\SKSE\\Plugins\\";
        const auto file=[&](const char* name){
          const auto view=ctx->redirectionTable()->findNodeView(prefix+name);
          if(!view.get())return 0;
          if(view->isDirectory() || view->hasFlag(usvfs::shared::FLAG_DUMMY) ||
             view->data().linkTarget.empty())return -1;
          return 1;
        };
        const int audit=file("SkyrimStartupEarly.audit"),fast=file("SkyrimStartupEarly.fast");
        if(file("SkyrimStartupBulk.dll")==1 &&
           ((audit==1 && !fast && file("SkyrimStartupBulk.audit")==1 && !file("SkyrimStartupBulk.fast")) ||
            (fast==1 && !audit && file("SkyrimStartupBulk.fast")==1 && !file("SkyrimStartupBulk.audit"))))
          ::startup::catalog::startInitial(data.c_str(),audit?1:2);
      }
    }catch(...){}
    ::SetLastError(savedError);''')


def build():
    base.WORK=WORK
    base.build()
    folder=WORK/'src/usvfs_dll'
    for name,patch in [('Index.h',index),('Collect.inl',collect),('Start.inl',start),
                       ('Report.inl',report),('mo2_252_accel.cpp',acceleration)]:
        f=folder/name
        if hashlib.sha256(f.read_bytes()).hexdigest().upper()!=PINS[name]:
            raise ValueError('unexpected source '+f.name)
        f.write_text(patch(f.read_text('utf8')),encoding='utf8')
    with (folder/'Early.inl').open('xb') as f:f.write((HERE/'Early.inl').read_bytes())


def verify():
    base.WORK=WORK
    base.verify()


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
