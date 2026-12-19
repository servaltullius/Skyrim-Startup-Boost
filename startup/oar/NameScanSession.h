#pragma once
#include "NameScan.h"

namespace startup::suite::OarNameScan {
    struct Array {
        const void* data;
        std::int32_t size;
        std::uint32_t flags;
    };
    static_assert(sizeof(Array)==16);

    // Owned by the data-loading thread. Compare the observed sequence of
    // native getter calls with the prediction. The last index includes
    // both a match at the very end and an unsuccessful full scan.
    struct Session {
        std::uint64_t loops{},visits{},checked{},skipped{},possible{},fallback{},different{};
        std::uint32_t expected{},last{},largest{};
        bool pending{},audit{};
        BlockSearch blocks{};
        std::uint64_t blockLoops{},blockSkipped{};

        void close() noexcept {
            if (pending && last!=expected) ++different;
            pending=false;
        }

        std::uint32_t select(const void* element,const void* array,const char* path,
                             std::size_t length,std::uint64_t index) noexcept {
            if (different) return 0;
            ++visits;
            if (index) {
                if (pending) {
                    if (index!=last+1 || index>expected) ++different;
                    else last=static_cast<std::uint32_t>(index);
                }
                return 0;
            }
            close();
            if (different) return 0;
            ++loops;
            Array live{};
            if (array) std::memcpy(&live,array,sizeof(live));
            if (!element || element!=live.data || live.size<2 || live.size>=UINT16_MAX ||
                static_cast<std::uint32_t>(live.size)>(live.flags&0x3fffffff)) {
                ++fallback;
                return 0;
            }
            const Query q{element,live.size,path,length};
            const auto result=unequalPrefix(q,blocks);
            if (!result.eligible) {
                ++fallback;
                return 0;
            }
            const auto n=static_cast<std::uint32_t>(live.size);
            if (largest<n) largest=n;
            expected=result.skip;
            if (blocks && length>=64) {
                ++blockLoops;
                blockSkipped+=expected;
            }
            possible+=expected;
            const bool sample=audit || loops<=16 || !(loops%256);
            if (sample) {
                ++checked;
                if (referenceEnd(q)!=result.skip) {
                    ++different;
                    return 0;
                }
            }
            pending=true;
            last=sample?0:expected;
            skipped+=last;
            return last;
        }
    };
}
