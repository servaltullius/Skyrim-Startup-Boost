#pragma once
#include "NameScanSession.h"
#include <atomic>

namespace startup::suite::OarNameScan {
    // One owner on the data-loading thread. If the hook must go in before
    // that thread is known, the first caller owns the gate, and a call from
    // any other thread then collides as usual. The owner's completion and
    // cancellation share a single atomic order. A rejected nested or foreign
    // call never touches the list or session. A concurrent close never reads
    // a session that is still in use.
    class Gate {
        static constexpr unsigned working=1, collision=2, closed=4;
        std::atomic_uint state{closed};
        std::atomic_uint32_t owner{};
        bool owns(std::uint32_t id) noexcept {
            auto known=owner.load(std::memory_order_relaxed);
            return known==id || (known==firstCaller &&
                owner.compare_exchange_strong(known,id,std::memory_order_relaxed));
        }
    public:
        static constexpr std::uint32_t firstCaller=0;  // Never a valid thread ID.
        struct End { bool busy,other; };
        Session session;

        void start(std::uint32_t id,bool audit) noexcept {
            owner.store(id,std::memory_order_relaxed);
            session.audit=audit;
            state.store(0,std::memory_order_release);
        }
        bool begin(std::uint32_t id) noexcept {
            auto flags=state.load(std::memory_order_acquire);
            if (flags & (closed|collision)) return false;
            if (owns(id) && !flags &&
                state.compare_exchange_strong(flags,working,std::memory_order_acq_rel)) return true;
            while (!(flags & (closed|collision))) {
                if (state.compare_exchange_weak(flags,flags|collision,std::memory_order_acq_rel)) break;
            }
            return false;
        }
        std::uint32_t commit(std::uint32_t skip) noexcept {
            const auto flags=state.fetch_and(~working,std::memory_order_acq_rel);
            return flags==working?skip:0;
        }
        std::uint32_t select(std::uint32_t id,const void* element,const void* array,
                             const char* path,std::size_t length,std::uint64_t index) noexcept {
            if (!begin(id)) return 0;
            const auto skip=session.select(element,array,path,length,index);
            return commit(skip);
        }
        End finish() noexcept {
            const auto flags=state.fetch_or(closed,std::memory_order_acq_rel);
            return {bool(flags&working),bool(flags&collision)};
        }
    };
}
