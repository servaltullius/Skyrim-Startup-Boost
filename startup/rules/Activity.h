#pragma once
#include "Queries.h"
#include <filesystem>

namespace startup::rules {
struct Counts {
    std::uint64_t calls{}, checked{}, errors{}, used{};
    bool audit(bool fast) {
        ++calls;
        return !fast || errors || calls%64 == 1;
    }
};
struct Work {
    bool fast{};
    Counts keywords{}, deps{}, expressions{};
    ByLength<RE::BGSKeyword*> lengths;
    Reach<> visits;
    Work() {
        std::error_code ec;
        fast=std::filesystem::is_regular_file("Data/SKSE/Plugins/KID-Startup.queries",ec) && !ec;
    }
    void report() const {
        const auto row=[&](const char* name, const Counts& c) {
            logger::info("RQ1 {} fast={} calls={} checked={} used={} errors={}",
                         name,fast?1:0,c.calls,c.checked,c.used,c.errors);
        };
        row("keyword",keywords);
        row("dependency",deps);
        row("regex",expressions);
        logger::info("RQ2 capacity={} tried={} rebuild={} visits={} memo={}",
                     lengths.all,lengths.tried,lengths.rebuilt,visits.nodes,visits.hits);
    }
    bool enabled() const {
        return fast && !keywords.errors && !deps.errors && !expressions.errors;
    }
};
inline thread_local Work* active{};
struct Lifetime {
    Work* saved{};
    Work work;
    Lifetime() { saved=active; active=&work; }
    ~Lifetime() { active=saved; }
    Lifetime(const Lifetime&)=delete;
    Lifetime& operator=(const Lifetime&)=delete;
};
} // namespace startup::rules
