#pragma once
#include <charconv>
#include <cstdint>
#include <cstddef>
#include <string>
#include <string_view>
#include <optional>
#include <unordered_map>

// A short-lived cache for an immutable plugin list. A record is never cached:
// use the engine's current form table even on a hit. No EditorID or negative cache.
namespace startup::names {
    using ID = std::uint32_t;
    struct Request {
        std::string_view plugin;
        ID local;
    };

    inline std::optional<Request> parse(std::string_view key) noexcept {
        if (key.size()>272 || key.find('\0')!=key.npos) return {};
        const auto bar=key.find('|');
        if (bar==key.npos || bar==0 || bar>259) return {};
        auto name=key.substr(0,bar);
        if (name.front()==' ' || name.back()==' ') return {};
        auto number=key.substr(bar+1);
        if (number.starts_with("0x") || number.starts_with("0X")) number.remove_prefix(2);
        if (number.empty() || number.size()>8) return {};
        ID local{};
        const auto end=number.data()+number.size();
        const auto r=std::from_chars(number.data(),end,local,16);
        if (r.ec!=std::errc{} || r.ptr!=end) return {};
        return Request{name,local};
    }

    struct Slot {
        ID index;
        bool light;
        constexpr ID encode(ID local) const noexcept {
            if (light) return index<4096 ? 0xfe000000u|(index<<12)|(local&0xfffu) : 0;
            return index<254 ? (index<<24)|(local&0xffffffu) : 0;
        }
        bool operator==(const Slot&) const = default;
    };
    struct Counts {
        std::uint64_t calls{}, learned{}, reuse{}, checked{}, fast{}, fallback{}, stale{}, mismatch{}, failed{};
    };

    // Backend contract: the original lookup and current table lookup return a nullable
    // record pointer. learn() must bind the ID to today's active slot, and live() must
    // revalidate it. No mod names, FormIDs, or plugin counts are fixed here.
    template<class Backend>
    class Index {
        using Record = typename Backend::Record;
        using Binding = typename Backend::Binding;
        struct Entry { Binding binding; std::uint64_t reuse{}; };
        std::unordered_map<std::string,Entry> entries;
        std::size_t limit;
        bool audit;
        bool stopped{};
    public:
        Counts counts{};
        explicit Index(bool verifyAll, std::size_t maxEntries=16384) : limit(maxEntries), audit(verifyAll) {}
        void release() noexcept { entries.clear(); stopped=true; }
        bool disabled() const noexcept { return stopped; }
        Record resolve(Backend& backend, const std::string& key) {
            ++counts.calls;
            if (!stopped && key.size()<=272) {
                auto it=entries.find(key);
                if (it!=entries.end()) {
                    auto& e=it->second;
                    if (!backend.live(e.binding)) {
                        ++counts.stale;
                        stopped=true;
                    } else {
                        Record current=backend.lookup(e.binding);
                        ++counts.reuse;
                        ++e.reuse;
                        if (audit || e.reuse<=8 || e.reuse%256==0 || !current) {
                            ++counts.checked;
                            Record reference=backend.original(key);
                            if (reference!=current) {
                                ++counts.mismatch;
                                stopped=true;
                            }
                            return reference;
                        }
                        ++counts.fast;
                        return current;
                    }
                }
            }
            ++counts.fallback;
            Record actual=backend.original(key);
            if (!actual || stopped || entries.size()>=limit) return actual;
            const auto request=parse(key);
            if (!request) return actual;
            try {
                auto b=backend.learn(*request,actual);
                if (b && backend.live(*b) && backend.lookup(*b)==actual) {
                    entries.emplace(key,Entry{*b});
                    ++counts.learned;
                }
            } catch (...) {
                // The first answer is already available. Never call it a second time.
                ++counts.failed;
                stopped=true;
            }
            return actual;
        }
    };
}
