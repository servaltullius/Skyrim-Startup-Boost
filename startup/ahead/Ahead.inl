#include "Private.h"
#include "Guard.h"
#include <memory>
#include <condition_variable>
#include <unordered_map>

namespace Parsing {
std::vector<ReplacementAnimationFile> ParseOriginalAnimations(const std::filesystem::directory_entry&,bool);
}
namespace startup::ahead {
using Files=std::vector<ReplacementAnimationFile>;
using Clock=std::chrono::steady_clock;
using Entry=fs::directory_entry;
inline long long ms(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-start).count();
}
inline bool equal(const Files& left,const Files& right) {
    if(left.size()!=right.size())return false;
    for(std::size_t i=0;i<left.size();++i){
        const auto& a=left[i];
        const auto& b=right[i];
        if(a.fullPath!=b.fullPath || a.hash!=b.hash || bool(a.variants)!=bool(b.variants))return false;
        if(a.variants){
            if(a.variants->size()!=b.variants->size())return false;
            for(std::size_t j=0;j<a.variants->size();++j){
                const auto& x=(*a.variants)[j];
                const auto& y=(*b.variants)[j];
                if(x.fullPath!=y.fullPath || x.hash!=y.hash)return false;
            }
        }
    }
    return true;
}
struct Request {
    Entry entry;
    bool legacy{};
    std::optional<Files> files;
};
struct Batch {
    Guard guard;
    Limit limit;
    const bool audit,hash;
    std::atomic_bool stale{};
    std::atomic<unsigned> queries{},hits{},checks{},different{},used{},records{},compared{},flags{};
    unsigned failed{},total{};
    long long armTime{},duration{},verifyTime{};
    std::unordered_map<std::wstring,Files> values[2];
    explicit Batch(bool auditOnly):audit(auditOnly),hash(Settings::bFilterOutDuplicateAnimations){}
    bool valid() {
        if(stale.load())return false;
        unsigned reason=guard.changed();
        if(hash!=Settings::bFilterOutDuplicateAnimations)reason|=32;
        if(reason){flags|=reason;stale=true;return false;}
        return true;
    }
    void parse(const std::vector<Entry>& roots){
        const auto start=Clock::now();
        guard.first=guard.arm();
        armTime=ms(start);
        if(!audit && guard.first!=0)return;
        std::vector<Request> requests;
        {
            Reader read(limit);
            for(const auto& root:roots){
                examine(root);
                const bool legacy=Utils::CompareStringsIgnoreCase(root.path().stem().string(),"dynamicanimationreplacer"sv);
                for(const auto& mod:fs::directory_iterator(root)){
                    examine(mod);
                    if(!mod.is_directory() || !Parsing::IsPathValid(mod.path()))continue;
                    for(const auto& sub:fs::directory_iterator(mod)){
                        examine(sub);
                        if(!sub.is_directory() || !Parsing::IsPathValid(sub.path()))continue;
                        if(requests.size()>=30000)throw std::runtime_error("requests");
                        requests.push_back({sub,legacy,std::nullopt});
                    }
                }
            }
        }
        total=static_cast<unsigned>(requests.size());
        std::atomic<std::size_t> next{};
        auto run=[&](){
            Reader read(limit);
            while(!limit.stop.load()){
                auto pos=next.fetch_add(1);
                if(pos>=requests.size())break;
                auto& request=requests[pos];
                try{
                    request.files=Parsing::ParseOriginalAnimations(request.entry,request.legacy);
                }catch(...){request.files.reset();}
            }
        };
        auto work=std::async(std::launch::async,run);
        auto work2=std::async(std::launch::async,run);
        run();
        work.get();
        work2.get();
        if(limit.stop.load())return;
        for(auto& r:requests){
            if(!r.files) {++failed;continue;}
            auto& table=values[r.legacy?1:0];
            if(!table.try_emplace(r.entry.path().native(),std::move(*r.files)).second)
                throw std::runtime_error("duplicate");
        }
        duration=ms(start);
    }
};
struct Context {
    std::mutex mutex;
    std::atomic<std::shared_ptr<Batch>> active;
    std::shared_ptr<Batch> pending;
    std::condition_variable done;
    bool finished{},ready{},started{},release{};
    int error{};
};
inline Context& context(){
    static auto* data=new Context;
    return *data;
}
void begin(const std::vector<Entry>& roots) noexcept {
    try{
        const bool audit=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.auditAhead");
        const bool fast=fs::is_regular_file(L"Data\\SKSE\\Plugins\\OARStartup.fastAhead");
        if(!audit && !fast)return;
        auto& ctx=context();
        std::scoped_lock lock(ctx.mutex);
        if(ctx.finished || ctx.started)return;
        ctx.started=true;
        auto task=std::make_shared<Batch>(audit);
        ctx.pending=task;
        std::thread([source=roots,task,&ctx](){
            int fail{};
            try{task->parse(source);}catch(...){fail=1;}
            std::unique_lock done(ctx.mutex);
            if(ctx.finished)return;
            ctx.error=fail;
            ctx.ready=true;
            // Closing the issuer thread cancels FindFirstChangeNotification
            // requests, even while the handle still belongs to this process.
            ctx.done.wait_for(done,std::chrono::minutes(3),[&]{return ctx.release;});
            task->stale=true;
        }).detach();
    }catch(...){}
}
void consume() noexcept {
    auto& ctx=context();
    std::scoped_lock lock(ctx.mutex);
    ctx.finished=true;
    auto batch=std::move(ctx.pending);
    if(!batch)return;
    try {
        if(!ctx.ready || ctx.error){
            batch->limit.stop=true;
            logger::info("OARA0 ready={} error={} hashes={} bytes={}",int(ctx.ready),ctx.error,
                         batch->limit.count.load(),batch->limit.bytes.load());
            return;
        }
        const auto start=Clock::now();
        batch->guard.second=batch->guard.verify();
        batch->verifyTime=ms(start);
        batch->valid();
        if(batch->guard.first || batch->guard.second)batch->stale=true;
        ctx.active.store(std::move(batch));
    }catch(...){}
}
Files select(const Entry& e,bool legacy) {
    auto live=[&](){return Parsing::ParseOriginalAnimations(e,legacy);};
    auto b=context().active.load();
    if(!b)return live();
    ++b->queries;
    const auto& table=b->values[legacy?1:0];
    const auto pos=table.find(e.path().native());
    if(pos==table.end())return live();
    const auto& files=pos->second;
    const auto n=++b->hits;
    b->records+=static_cast<unsigned>(files.size());
    if(b->audit || (n%64)==1){
        auto reference=live();
        ++b->checks;
        b->compared+=static_cast<unsigned>(reference.size());
        if(!equal(files,reference)){ ++b->different;b->stale=true; }
        return reference;
    }
    if(!b->valid())return live();
    ++b->used;
    return files;
}
void finish() noexcept {
    try{
        auto& ctx=context();
        std::scoped_lock lock(ctx.mutex);
        ctx.finished=true;
        ctx.release=true;
        ctx.done.notify_all();
        if(auto pending=std::move(ctx.pending))pending->limit.stop=true;
        if(auto b=ctx.active.exchange(nullptr)) {
            b->flags|=b->guard.changed();
            logger::info("OARA1 audit={} first={} second={} nodes={} nodes2={} flags={} arm={} task={} verify={} total={} failed={} entries={} hashes={} bytes={} queries={} hits={} checks={} different={} used={} records={} compared={} gameerror={} gamechanges={} moderror={} modchanges={}",
                int(b->audit),b->guard.first,b->guard.second,b->guard.nodes,b->guard.nodes2,b->flags.load(),
                b->armTime,b->duration,b->verifyTime,b->total,b->failed,b->limit.entries.load(),b->limit.count.load(),
                b->limit.bytes.load(),b->queries.load(),b->hits.load(),b->checks.load(),b->different.load(),
                b->used.load(),b->records.load(),b->compared.load(),b->guard.gameChanges.error,b->guard.gameChanges.changes,
                b->guard.modsChanges.error,b->guard.modsChanges.changes);
        }
    }catch(...){}
}
} // namespace startup::ahead
