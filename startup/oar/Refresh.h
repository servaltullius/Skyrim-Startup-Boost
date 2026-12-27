#pragma once
#include <Windows.h>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>
#include <iterator>

namespace startup::suite::OarRefresh {
    template<class T>
    T field(const void* object,std::size_t offset) noexcept {
        T v;
        std::memcpy(&v,static_cast<const unsigned char*>(object)+offset,sizeof(v));
        return v;
    }

    // For every submod the mod walks all lists of its projects, each time
    // in the same order. Fetch what the list a few steps ahead will need.
    // The addresses are from the last walk and may be stale, so nothing
    // reads through them and no check depends on them.
    class Trail {
    public:
        struct Step {
            const void* list{};
            const void* first{};
            const void* mods[6]{};  // Where the first animations hold their mod.
            void record(std::uintptr_t begin,unsigned count) noexcept {
                first=reinterpret_cast<const void*>(begin);
                for (unsigned i=0;i<std::size(mods);++i)
                    mods[i]=i<count?field<const char*>(first,i*8)+0x108:static_cast<const char*>(first);
            }
        };
        static constexpr unsigned maximum=8192;

        // The step of this list, or null if there is no room for it.
        Step* visit(const void* list) noexcept {
            if (at>=count || steps[at].list!=list) at=find(list);
            if (at==maximum) return nullptr;
            const auto step=&steps[at++];
            if (at+reach<=count) {
                const auto& next=steps[at+reach-1];
                fetch(next.list);
                fetch(static_cast<const char*>(next.list)+0x40);
                fetch(next.first);
                for (const auto p:next.mods) fetch(p);
            }
            return step;
        }
    private:
        static constexpr unsigned reach=4;
        alignas(64) Step steps[maximum];
        std::uint16_t slots[2*maximum]{};  // One more than the index of the step.
        unsigned count{},at{};

        static void fetch(const void* p) noexcept { _mm_prefetch(static_cast<const char*>(p),_MM_HINT_T0); }
        unsigned find(const void* list) noexcept {
            constexpr unsigned mask=2*maximum-1;
            auto i=static_cast<unsigned>((reinterpret_cast<std::uintptr_t>(list)>>4)*0x9E3779B97F4A7C15ull>>50)&mask;
            for (;slots[i];i=(i+1)&mask) if (steps[slots[i]-1].list==list) return slots[i]-1;
            if (count==maximum) return maximum;
            steps[count].list=list;
            slots[i]=static_cast<std::uint16_t>(++count);
            return count-1;
        }
    };

    // The two output flags and the exact order must already be correct
    // for the input observed NOW. Never reuse evidence across calls.
    struct Order {
        static constexpr unsigned maximum=1024;
        std::uintptr_t pointers[maximum];
        unsigned count, flags;
        bool stable(void* list,bool partition=false,bool captureShort=true,bool captureLong=true,Trail::Step* step=nullptr) noexcept {
            auto lock=static_cast<PSRWLOCK>(list);
            if (!list || !TryAcquireSRWLockExclusive(lock)) return false;
            struct Release { PSRWLOCK p; ~Release(){ ReleaseSRWLockExclusive(p); } } release{lock};
            const auto first=field<std::uintptr_t>(list,0x28);
            const auto end=field<std::uintptr_t>(list,0x30);
            if (!first || end<=first || end-first>(partition?sizeof(pointers):32*8) ||
                ((first|end)&7)) return false;
            count=static_cast<unsigned>((end-first)/8);
            auto prior=INT32_MAX;
            unsigned interruptible{},echo{};
            for (unsigned i=0;i<count;++i) {
                const auto anim=field<const void*>(reinterpret_cast<const void*>(first),i*8);
                if (!anim) return false;
                const auto mod=field<const void*>(anim,0x108);
                if (!mod) return false;
                const auto priority=field<std::int32_t>(mod,0xd8);
                if (priority>prior) return false;
                prior=priority;
                interruptible|=field<unsigned char>(mod,0x162);
                echo|=field<unsigned char>(mod,0x170);
            }
            flags=interruptible|(echo<<1);
            if (interruptible>1 || echo>1 || interruptible!=field<unsigned char>(list,0x41) ||
                echo!=field<unsigned char>(list,0x42)) return false;
            if (step && step->first!=reinterpret_cast<const void*>(first)) step->record(first,count);
            // Only a native comparison consumes the snapshot. Copy under
            // the same lock, after checking every live priority and flag.
            if (count>32?captureLong:captureShort)
                std::memcpy(pointers,reinterpret_cast<const void*>(first),end-first);
            return true;
        }
        bool matches(const Order& after) const noexcept {
            return count==after.count && flags==after.flags && !std::memcmp(pointers,after.pointers,count*8);
        }
    };

    using Action=void(*)(void*,void*);
    struct Trial {
        std::uint64_t visits{},eligible{},checked{},different{};
        std::uint64_t large{},largeChecked{};
        bool audit{},partition{};
        // Scratch space is only used by the non-reentrant loader owner.
        Order before,after;
        Trail trail;
        bool sample(std::uint64_t ordinal) const noexcept {
            return audit || ordinal<=4096 || ordinal%256==0;
        }
        void apply(void* fn,void* list,Action native) {
            ++visits;
            const bool smallCheck=sample(eligible-large+1),largeCheck=sample(large+1);
            const auto step=trail.visit(list);
            if (different || !before.stable(list,partition,smallCheck,largeCheck,step)) return native(fn,list);
            ++eligible;
            const bool extended=before.count>32;
            if (extended) ++large;
            if (!(extended?largeCheck:smallCheck)) return;
            ++checked;
            if (extended) ++largeChecked;
            native(fn,list);
            if (!after.stable(list,partition) || !before.matches(after)) ++different;
        }
    };
}
