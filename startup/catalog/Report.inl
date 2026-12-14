// SPDX-License-Identifier: GPL-3.0-or-later
namespace startup::catalog {
bool Warm::report(){
    auto log=spdlog::get("usvfs");
    if(!log)return false;
    const auto pid=::GetCurrentProcessId();
    for(unsigned p=0;p<bins.size();++p){
        for(unsigned c=0;c<bins[p].size();++c){
            auto& b=bins[p][c];
            log->info("STARTUPCAT1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                pid,mode,p+1,c,b.requests.load(),b.found.load(),b.accepted.load(),
                b.checked.load(),b.different.load(),b.entries.load(),b.used.load(),
                b.cached.load(),b.changed.load(),b.liveUs.load(),b.copyUs.load());
        }
    }
    std::scoped_lock lockGuard(guard.mutex);
    log->info("STARTUPCATEND1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        pid,mode,int(done.load()),failed.load(),records.load(),lists.load(),readCount.load(),
        readNames.load(),misses.load(),oversize.load(),gatherUs.load(),totalUs.load(),
        guard.count,guard.watch.changes,guard.watch.error,int(unusable.load()));
    return true;
}
inline BOOL update(unsigned stage,unsigned mode) noexcept {
    if(stage>3 || mode>2)return FALSE;
    try{
        if(stage==1){
            if(running().load())return FALSE;
            auto session=std::make_shared<Warm>();
            session->mode=mode;
            session->phase=stage;
            if(mode){
                auto base=std::filesystem::current_path();
                session->data=base/L"Data";
                if(!session->guard.arm(base.parent_path())){session->failed=2;session->unusable=true;}
                else std::thread([session]{session->start();}).detach();
            }
            running().store(session);
            enabled.store(true,std::memory_order_release);
            return TRUE;
        }
        auto session=running().load();
        if(!session || session->mode!=mode)return FALSE;
        session->phase=stage;
        if(stage)return TRUE;
        enabled.store(false,std::memory_order_release);
        running().store({});
        session->cancelled=true;
        return session->report()?TRUE:FALSE;
    }catch(...){return FALSE;}
}
} // namespace startup::catalog
extern "C" BOOL WINAPI usvfsStartupBulkV1(unsigned stage,unsigned mode) noexcept {
    return startup::catalog::update(stage,mode);
}
