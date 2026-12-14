// SPDX-License-Identifier: GPL-3.0-or-later
// This session only covers process startup through the Bulk client handover.
// It never waits for a background read to serve a directory request.
namespace startup::catalog {
inline std::atomic<std::shared_ptr<Warm>>& initial() {
    static auto* state=new std::atomic<std::shared_ptr<Warm>>;
    return *state;
}
inline std::atomic_bool initialAllowed{};

void startInitial(const wchar_t* data,unsigned mode) noexcept {
    if(!data || (mode!=1 && mode!=2) || enabled.load())return;
    try{
        auto session=std::make_shared<Warm>();
        session->data=data;
        if(!session->data.is_absolute() || session->data.native().size()>=MAX_PATH)return;
        session->mode=mode;
        session->phase=1;
        session->extra=mode;
        session->deadline=now()+15000000;
        std::shared_ptr<Warm> empty;
        if(!initial().compare_exchange_strong(empty,session))return;
        std::thread([session]() noexcept {
            try {
                if(session->cancelled.load())return;
                {
                    const InternalIoScope internal;
                    if(!InternalIoScope::isActive() ||
                       !session->guard.arm(session->data.parent_path().parent_path())){
                        session->failed=2;
                        session->unusable=true;
                        return;
                    }
                }
                if(session->cancelled.load())return;
                session->prepared.store(true,std::memory_order_release);
                session->start();
            } catch(...) {session->failed=1;session->unusable=true;}
        }).detach();
        initialAllowed.store(true,std::memory_order_release);
    } catch(...) { initialAllowed.store(false,std::memory_order_release); }
}

inline unsigned finishInitial() noexcept {
    initialAllowed.store(false,std::memory_order_release);
    const auto session=initial().exchange({});
    if(session)session->cancelled=true;
    try{
        const auto pid=::GetCurrentProcessId();
        const auto log=spdlog::get("usvfs");
        if(!log)return 0;
        if(!session){
            log->info("STARTUPEARLYEND1 {} 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",pid);
            return 0;
        }
        const auto& w=*session;
        for(unsigned c=0;c<w.bins[0].size();++c){
            auto& b=w.bins[0][c];
            log->info("STARTUPEARLY1 {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                pid,w.mode,c,b.requests.load(),b.found.load(),b.accepted.load(),
                b.checked.load(),b.different.load(),b.entries.load(),b.used.load(),
                b.cached.load(),b.changed.load(),b.liveUs.load(),b.copyUs.load());
        }
        U changed{},events{},error{};
        if(w.prepared.load(std::memory_order_acquire)){
            std::scoped_lock lock(session->guard.mutex);
            changed=w.guard.count;
            events=w.guard.watch.changes;
            error=w.guard.watch.error;
        }
        log->info("STARTUPEARLYEND1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            pid,w.mode,int(w.done.load()),w.failed.load(),w.records.load(),w.lists.load(),
            w.readCount.load(),w.readNames.load(),w.misses.load(),w.oversize.load(),
            w.gatherUs.load(),w.totalUs.load(),changed,events,error,int(w.unusable.load()));
        if(!w.failed.load() && !w.unusable.load() && !error && w.done.load() && now()<w.deadline)
            return w.mode;
    }catch(...){}
    return 0;
}
} // namespace startup::catalog
