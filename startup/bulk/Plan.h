// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <cstddef>
#include <limits>
#include <algorithm>

namespace startup::bulk {
// Predict a prefix that fits THIS caller's buffer, even with padding.
// Skip single-entry, deferred-source, truncated and unnamed entries.
// Do not use file sizes or timestamps to predict native metadata.
constexpr std::size_t maximum=192, minimum=6;
struct Plan {
    std::array<std::size_t,maximum> sources{};
    std::size_t count{},covered{};
    template<class Entries,class Ready>
    void select(const Entries& entries,std::size_t start, std::size_t sourceCount,
                std::size_t bytes,std::size_t used,std::size_t align,
                std::size_t header,Ready&& ready) noexcept {
        count=covered=0;
        if (!align || align>16 || (align&(align-1)) || !header ||
            used>=bytes || sourceCount<minimum || start>=entries.size()) return;
        for (std::size_t i=start;i<entries.size() && covered<maximum;++i) {
            auto& entry=entries[i];
            const auto n=entry.virtualName.size();
            if (entry.source>=sourceCount || !n || n>32767) break;
            const auto pad=(align-(used&(align-1)))&(align-1);
            if (pad>bytes-used || header>bytes-used-pad || 2*n>bytes-used-pad-header) break;
            used+=pad+header+2*n;
            ++covered;
            if (!ready(entry.source)) continue;
            if (std::find(sources.begin(),sources.begin()+count,entry.source)==sources.begin()+count)
                sources[count++]=entry.source;
        }
    }
};
} // namespace startup::bulk
