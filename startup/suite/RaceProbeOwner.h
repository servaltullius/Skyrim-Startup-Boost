#pragma once
#include <utility>

namespace startup::suite::RaceModelProbe {
    // One complete expression per calling thread. Never share a reference
    // between contexts, and detach the marker before releasing the smart
    // pointer: the resource's destructor may itself open another resource.
    template<class Binary>
    struct Owner {
        Binary* stream{};
        bool checking{};

        struct Check {
            Owner& state;
            explicit Check(Owner& owner) noexcept : state(owner) { state.checking=true; }
            Check(const Check&)=delete;
            ~Check() { state.checking=false; }
        };
        bool busy() const noexcept { return checking || stream; }
        bool release(Binary* value) {
            if (!stream || stream!=value) return false;
            std::exchange(stream,nullptr)->stream.reset();
            return true;
        }
    };
}
