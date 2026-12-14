// SPDX-License-Identifier: GPL-3.0-or-later
// Included after SourceDirectory has been defined. Parallelize only requests
// that would read multiple different physical directories in one call.
namespace startup::bulk {
struct Batch {
    struct Item {
        SourceDirectory* original{};
        std::unique_ptr<SourceDirectory> copy;
        bool background{};
    };
    std::array<Item,maximum> items;
    std::atomic<std::size_t> next{};
    const DirectoryRecordLayout& layout;
    const std::size_t count;

    Batch(const DirectoryRecordLayout& value,std::size_t n):layout(value),count(n){}
    void consume(bool background) noexcept {
        // Internal native I/O only. Never publish a partial, failed or truncated directory.
        const InternalIoScope scope;
        if(!InternalIoScope::isActive()) return;
        std::vector<std::byte> buf;
        for(;;) {
            auto i=next.fetch_add(1,std::memory_order_relaxed);
            if(i>=count) break;
            auto& x=items[i];
            try {
                x.background=background;
                x.copy=x.original->readForBatch(layout,buf);
            } catch (...) { x.copy.reset(); }
        }
    }
    static void CALLBACK work(PTP_CALLBACK_INSTANCE,void* context,PTP_WORK) noexcept {
        static_cast<Batch*>(context)->consume(true);
    }
    bool run() noexcept {
        // The caller also drains the queue. No dependence on callbacks that
        // have not started, even when a system threadpool is busy.
        const auto job=CreateThreadpoolWork(work,this,nullptr);
        if (!job) return false;
        const auto n=count<12?1:count<32?2:3;
        for(int i=0;i<n;++i) SubmitThreadpoolWork(job);
        consume(false);
        WaitForThreadpoolWorkCallbacks(job,TRUE);
        CloseThreadpoolWork(job);
        return true;
    }
};
template<class List,class Sources>
inline void parallel(const DirectoryQuery& query,const DirectoryRecordLayout& layout,
                    const DirectoryOutput& output,const List& entries,
                    std::size_t start,Sources& sources) {
    if (!enabled() || query.isSingleEntry() || output.isSatisfied() ||
        sources.size()<minimum || query.length<1024) return;
    Plan plan;
    plan.select(entries,start,sources.size(),query.length,output.size(),
                layout.alignment,layout.fileNameOffset,[&](std::size_t i) noexcept {
                    return sources[i].suitable();
                });
    if(plan.count<minimum) return;
    Claim exclusive;
    if(!exclusive.locked) return;
    const auto state=phase.load(std::memory_order_acquire);
    if (!state) return;
    const auto tid=GetCurrentThreadId();
    auto length=cursor.load(std::memory_order_relaxed);
    std::size_t ix=0;
    for(;ix<length && ix<bins.size();++ix)
        if (bins[ix].thread==tid && bins[ix].phase==state) break;
    if (ix>=bins.size()) return;
    if(ix==length) ++cursor;
    auto& r=bins[ix];
    r.phase=state;
    r.mode=mode.load();
    r.thread=tid;
    ++r.scans;
    r.sources+=plan.count;
    const auto begin=stamp();
    if(!r.start) r.start=begin-origin;
    if(!r.mode) return;
    Batch batch(layout,plan.count);
    for(std::size_t i=0;i<plan.count;++i)
        batch.items[i].original=&sources[plan.sources[i]];
    if (!batch.run()) {
        r.unavailable+=plan.count;
        return;
    }
    for(std::size_t i=0;i<plan.count;++i) {
        auto& x=batch.items[i];
        r.background+=x.background;
        if(!x.copy) { ++r.rejected; continue; }
        r.entries+=x.copy->batchSize();
        if (r.mode==1) {
            // Observe only. The reference read provides every byte to the game.
            ++r.compared;
            if(!x.original->auditBatch(*x.copy,layout)) ++r.mismatch;
        } else {
            x.original->adopt(*x.copy);
        }
        ++r.matched;
    }
    r.ns+=stamp()-begin;
}
} // namespace startup::bulk
