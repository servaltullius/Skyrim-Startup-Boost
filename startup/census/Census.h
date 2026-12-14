#pragma once
#include "Profiles.h"

namespace startup::census {
inline std::atomic<Recorder*> live{};
inline thread_local Name* current{};
inline Name safeName(LPCWSTR p,std::size_t n=0,bool dir=false) noexcept {
    if(!p)return {};
    __try {
        if(!n)n=wcsnlen_s(p,32768);
        return describe({p,n},dir);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return {};
    }
}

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
    Name group{};
public:
    explicit Measure(Kind type) noexcept:kind(type) {
        auto* session=live.load(std::memory_order_acquire);
        if (!session || current) return;
        current=&group;
        rec=session;
        phase=static_cast<unsigned char>(rec->phase.load(std::memory_order_relaxed));
        begin=clockNs();
    }
    void name(LPCWSTR p,std::size_t n=0,bool dir=false) noexcept {
        if(rec) group=safeName(p,n,dir);
    }
    template<class T>
    void native(T* attributes,bool dir=false) noexcept {
        if(!rec || !attributes)return;
        __try {
            auto* obj=attributes->ObjectName;
            if (obj && obj->Length && obj->Length%sizeof(wchar_t)==0)
                name(obj->Buffer,obj->Length/sizeof(wchar_t),dir);
        } __except(EXCEPTION_EXECUTE_HANDLER) {}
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
                row.group=group;
            }
        }
        rec->writers.fetch_sub(1);
        current=nullptr;
        SetLastError(last);
    }
};
} // namespace startup::census
