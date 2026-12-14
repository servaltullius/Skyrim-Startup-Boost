#pragma once
#include "Protocol.h"

namespace startup::traffic {
inline std::atomic<Recorder*> live{};
inline thread_local bool nested{};

// Stop and start are invoked by one SKSE client on game events, in sequence.
// The session allocation is retained for the lifetime of this diagnostic process.
inline BOOL change(Recorder* source,std::size_t size) noexcept {
    if (size!=sizeof(Recorder)) return FALSE;
    if (!source) return live.exchange(nullptr)!=nullptr;
    if (source->version!=version) return FALSE;
    Recorder* empty=nullptr;
    return live.compare_exchange_strong(empty,source);
}

class Measure {
    Recorder* rec{};
    U begin{};
    unsigned char phase{};
    Kind kind;
public:
    explicit Measure(Kind type) noexcept:kind(type) {
        auto* session=live.load(std::memory_order_acquire);
        if (!session || nested) return;
        nested=true;
        rec=session;
        phase=static_cast<unsigned char>(rec->phase.load(std::memory_order_relaxed));
        begin=clockNs();
    }
    Measure(const Measure&)=delete;
    Measure& operator=(const Measure&)=delete;
    ~Measure() noexcept {
        if (!rec) return;
        auto last=GetLastError();
        const auto end=clockNs();
        rec->writers.fetch_add(1);
        if (live.load()==rec) {
            const auto i=rec->cursor.fetch_add(1,std::memory_order_relaxed);
            if (i<capacity) {
                auto& row=rec->data[i];
                row.thread=GetCurrentThreadId();
                row.beginUs=static_cast<I>((begin-rec->start)/1000);
                row.elapsedNs=static_cast<I>(end-begin<0xffffffffULL?end-begin:0xffffffffULL);
                row.kind=kind;
                row.phase=phase;
                row.count=0;
                // Sample the current call chain with the documented Windows API.
                // No walk of another thread, file-name collection or symbol lookup here.
                if ((i%stride)==17) {
                    auto& slot=rec->paths[i/stride];
                    slot.index=i;
                    row.count=CaptureStackBackTrace(1,depth,slot.stack.frames,nullptr);
                    rec->sample.fetch_add(1,std::memory_order_relaxed);
                }
            }
        }
        rec->writers.fetch_sub(1);
        nested=false;
        SetLastError(last);
    }
};
} // namespace startup::traffic
