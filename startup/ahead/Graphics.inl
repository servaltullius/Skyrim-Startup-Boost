// Within Parsing::Discovery. Only file discovery and digests are allowed here.
// Original menu, GAME data access, factories and registration stay on SKSE events.
struct Graphics {
    Clock::time_point start{};
    bool started{};
    std::atomic_bool returned{};
};
inline Graphics& graphics(){
    static auto* p=new Graphics;
    return *p;
}
void launch() noexcept {
    namespace A=::startup::ahead;
    try {
        if(!fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.graphics") ||
           StartupBatch::reference())return;
        const bool audit=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.auditAhead");
        const bool fast=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.fastAhead");
        if(audit==fast)return;
        auto& work=pending();
        auto& ctx=A::context();
        auto& mode=graphics();
        std::scoped_lock lock(work.mutex,ctx.mutex);
        if(work.started || ctx.started || ctx.finished || mode.started)return;
        auto batch=std::make_shared<A::Batch>(audit);
        std::promise<Snapshot> out;
        auto task=out.get_future();
        mode.start=Clock::now();
        std::thread runner([batch,&ctx,&mode,result=std::move(out)]() mutable {
            Snapshot s{};
            int error=0;
            try{
                const auto start=Clock::now();
                batch->guard.first=batch->guard.arm();
                batch->armTime=elapsed(start);
                if(batch->guard.first!=0)throw std::runtime_error("guard");
                s=scan(fs::directory_entry("data\\meshes\\"),false,true);
                if(s.roots.empty() || !batch->valid())throw std::runtime_error("invalid discovery");
                batch->parse(s.roots,true);
                if(!batch->valid() || batch->limit.stop.load())throw std::runtime_error("invalid batch");
            }catch(...){error=1;}
            try{
                std::unique_lock done(ctx.mutex);
                if(!ctx.finished){
                    ctx.error=error;
                    ctx.ready=true;
                }else error=2;
                mode.returned.store(true,std::memory_order_release);
                logger::info("OARG1 pid={} error={} arm={} dirs={} files={} roots={} scan={} batch={} elapsed={}",
                    ::GetCurrentProcessId(),error,batch->guard.first,s.dirs,s.files,s.roots.size(),s.ms,
                    batch->duration,elapsed(mode.start));
                if(error){result.set_value({});return;}
                result.set_value(std::move(s));
                // Keep the owner of the asynchronous file notifications alive.
                ctx.done.wait_for(done,std::chrono::minutes(3),[&]{return ctx.release;});
                batch->stale=true;
            }catch(...){}
        });
        work.task=std::move(task);
        work.started=true;
        ctx.started=true;
        ctx.pending=batch;
        mode.started=true;
        runner.detach();
    }catch(...){}
}
inline bool validate(const Snapshot& candidate,const fs::directory_entry& start){
    auto& mode=graphics();
    if(!mode.started)return true;
    auto batch=::startup::ahead::context().active.load();
    if(!batch || batch->guard.first || batch->guard.second || !batch->valid())return false;
    bool equal=true;
    if(batch->audit){
        const auto ordinary=scan(start,false,false);
        equal=ordinary.base==candidate.base && ordinary.files==candidate.files &&
              ordinary.dirs==candidate.dirs && ordinary.roots.size()==candidate.roots.size();
        if(equal){
            for(std::size_t i=0;i<ordinary.roots.size();++i)
                if(ordinary.roots[i].path().native()!=candidate.roots[i].path().native()){equal=false;break;}
        }
    }
    logger::info("OARG3 pid={} audit={} equal={} roots={} elapsed={}",::GetCurrentProcessId(),
          int(batch->audit),int(equal),candidate.roots.size(),elapsed(mode.start));
    if(!equal || !batch->valid()){
        batch->stale=true;
        ::startup::ahead::context().active.store(nullptr);
        return false;
    }
    return true;
}
