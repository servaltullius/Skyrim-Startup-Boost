#pragma once
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace startup::suite::OarProjects {
    // One instance per call to CreateReplacementAnimations. No pointers into
    // a growing Havok array, no path normalization, first exact match wins.
    class Names {
        std::unordered_map<std::string,std::uint16_t> first;
        std::size_t indexed{};
    public:
        template<class Read>
        bool extend(std::size_t count, Read read) {
            if (count < indexed || count > UINT16_MAX) return false;
            if (!indexed) first.reserve(count);
            for (; indexed < count; ++indexed) {
                const auto name=read(indexed);
                if (!name) return false;
                first.try_emplace(name,static_cast<std::uint16_t>(indexed));
            }
            return true;
        }
        std::optional<std::uint16_t> find(std::string_view s) const {
            const auto it=first.find(std::string(s));
            if(it==first.end()) return {};
            return it->second;
        }
    };

    struct Entry {
        const void* animation;
        std::int32_t priority;
        bool interrupt,echo;
        bool operator==(const Entry&) const = default;
    };

    // Compare the exact order, including ties. A cycle with period > 1
    // never qualifies. Changes in the inputs or in either output flag
    // invalidate the observation before any work is skipped.
    struct Order {
        std::vector<Entry> after;
        unsigned stable{};
        unsigned flags{};
#ifdef STARTUP_COMBO_TRIAL
        bool repeated{};
#endif
        template<class Get>
        bool same(std::size_t n,unsigned state,Get get) const {
            if(after.size()!=n || state!=flags) return false;
            for(std::size_t i=0;i<n;++i) if(after[i]!=get(i)) return false;
            return true;
        }
        template<class Get>
        void remember(std::size_t n,unsigned state,Get get,bool repeat) {
            if(repeat && same(n,state,get)) {
                if (stable<2) ++stable;
            } else {
                stable=0;
                after.resize(n);
                for(std::size_t i=0;i<n;++i) after[i]=get(i);
                flags=state;
            }
        }
        bool ready() const { return stable>=2; }
    };

#ifdef STARTUP_COMBO_TRIAL
    struct EndCheck {
        std::size_t lists{}, rows{}, ties{}, orderDiff{}, flagDiff{}, invalid{};
        bool include(const Order& history) {
            if (!history.repeated) return false;
            if (history.ready() && !history.after.empty()) return true;
            ++invalid;
            return false;
        }
        bool failed() const { return !lists || invalid || orderDiff || flagDiff; }
        template<class Snapshot, class Refresh>
        void verify(Snapshot snapshot, Refresh refresh) {
            Order before, after;
            if (!snapshot(before)) { ++invalid; return; }
            refresh();
            if (!snapshot(after)) { ++invalid; return; }
            ++lists;
            rows+=before.after.size();
            for (std::size_t i=1;i<before.after.size();++i)
                ties+=before.after[i-1].priority==before.after[i].priority;
            orderDiff+=before.after!=after.after;
            flagDiff+=before.flags!=after.flags;
        }
    };
#endif
}
