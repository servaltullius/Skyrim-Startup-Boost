#pragma once
#include <Windows.h>
#include <cstdint>
#include <cstring>

namespace startup::suite::OarRefresh {
    template<class T>
    T field(const void* object,std::size_t offset) noexcept {
        T v;
        std::memcpy(&v,static_cast<const unsigned char*>(object)+offset,sizeof(v));
        return v;
    }

    // The two output flags and the exact order must already be correct
    // for the input observed NOW. Never reuse evidence across calls.
    struct Order {
        static constexpr unsigned maximum=1024;
        std::uintptr_t pointers[maximum];
        unsigned count, flags;
        bool stable(void* list,bool partition=false,bool captureShort=true,bool captureLong=true) noexcept {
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
        bool sample(std::uint64_t ordinal) const noexcept {
            return audit || ordinal<=4096 || ordinal%256==0;
        }
        void apply(void* fn,void* list,Action native) {
            ++visits;
            const bool smallCheck=sample(eligible-large+1),largeCheck=sample(large+1);
            if (different || !before.stable(list,partition,smallCheck,largeCheck)) return native(fn,list);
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
