// SPDX-License-Identifier: MIT
// Link into ONE MSVC module with a static release CRT. Do not expose these
// functions through a .def file. No storage headers or changes to object ABI.
#if !defined(_MSC_VER) || !defined(_WIN64) || defined(_DEBUG) || defined(_DLL)
#error "This private experiment needs the static x64 release CRT."
#endif
#include "Scope.h"
#include <cstdlib>
#include <malloc.h>
#include <new>
#include <corecrt_malloc.h>

namespace startup::reuse {
struct Bucket {
    void* slots[perSize];
    unsigned depth;
};
struct BinList {
    Bucket bins[maximum+1];
    Totals stats;
    std::size_t bytes{};
    Run run{};
    bool blocked{};

    void* take(std::size_t n) noexcept {
        ++stats.requests;
        if(!n || n>maximum || blocked) return nullptr;
        ++stats.eligible;
        auto& b=bins[n];
        if(!b.depth) return nullptr;
        --b.depth;
        bytes-=n;
        ++stats.possible;
        if(run!=Run::reuse) return nullptr;
        ++stats.reused;
        return b.slots[b.depth];
    }
    bool put(void* p,std::size_t n) noexcept {
        if(!p || !n || n>maximum || blocked) return false;
        ++stats.offered;
        auto& b=bins[n];
        if(b.depth==perSize || bytes+n>limit)return false;
        // Check all sizes during measurement. A sampled failure disables
        // both insertion and reuse until the scope has been drained.
        if(run==Run::measure || stats.checked<1024 || !(stats.offered&2047)) {
            ++stats.checked;
            const auto capacity=::_msize(p);
            if(capacity<n || capacity==static_cast<std::size_t>(-1)){
                ++stats.rejected;
                blocked=true;
                return false;
            }
        }
        bytes+=n;
        if(stats.peak<bytes)stats.peak=bytes;
        ++stats.caught;
        if(run==Run::reuse)b.slots[b.depth]=p;
        ++b.depth;
        return run==Run::reuse;
    }
    void drain() noexcept {
        for(std::size_t n=1;n<=maximum;++n){
            auto& b=bins[n];
            while(b.depth){
                --b.depth;
                ++stats.drained;
                if(run==Run::reuse) {
                    std::free(b.slots[b.depth]);
                    ++stats.released;
                }
            }
        }
        bytes=0;
    }
};
static thread_local BinList* current{};
Scope::Scope(Run mode) noexcept {
    if(current || (mode!=Run::measure&&mode!=Run::reuse))return;
    auto* mem=std::malloc(sizeof(BinList));
    if(!mem)return;
    owned_=::new (mem) BinList{};
    owned_->run=mode;
    owned_->stats.active=true;
    current=owned_;
}
Totals Scope::stop() noexcept {
    if(!owned_ || current!=owned_)return {};
    current=nullptr;
    owned_->drain();
    Totals out=owned_->stats;
    owned_->~BinList();
    std::free(owned_);
    owned_=nullptr;
    return out;
}
Scope::~Scope() noexcept { (void)stop(); }
} // namespace startup::reuse

// Over-aligned operators continue to use the CRT's aligned allocation.
// All returned blocks came from malloc and can still be freed normally after
// a scope ends, including by another thread. Unsized delete never caches.
void* __cdecl operator new(std::size_t n) {
    auto* const pool=startup::reuse::current;
    if(pool)if(void* p=pool->take(n))return p;
    for(;;){
        if(void* p=std::malloc(n))return p;
        if(pool && !pool->blocked && pool->bytes){
            pool->blocked=true;
            pool->drain();
            continue;
        }
        if(!::_callnewh(n)){
            if(n==static_cast<std::size_t>(-1))throw std::bad_array_new_length();
            throw std::bad_alloc();
        }
    }
}
void __cdecl operator delete(void* p) noexcept {
    if(auto* pool=startup::reuse::current)++pool->stats.unsized;
    std::free(p);
}
void __cdecl operator delete(void* p,std::size_t n) noexcept {
    if(auto* pool=startup::reuse::current)if(pool->put(p,n))return;
    std::free(p);
}
void* __cdecl operator new[](std::size_t n){return ::operator new(n);}
void __cdecl operator delete[](void* p) noexcept {::operator delete(p);}
void __cdecl operator delete[](void* p,std::size_t n) noexcept {::operator delete(p,n);}
