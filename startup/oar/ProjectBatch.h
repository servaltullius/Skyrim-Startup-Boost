#pragma once
#include <cstddef>

namespace startup::suite::OarProjects {
    // One state per project in ONE creation scope. The next default project
    // may visit the previous one again. Never carry a proof across that boundary.
    struct ProjectBatch {
        const void* head{};
        std::size_t size{}, visits{};
        bool ready{}, failed{};

        bool enter(const void* root, std::size_t count, bool audit) noexcept {
            if (!visits) { head=root; size=count; }
            ++visits;
            if (!root || !count || root!=head || size!=count) failed=true;
            return !failed && ready && !audit && visits%128!=0;
        }
        void observe(std::size_t visited, std::size_t stationary, bool changed) noexcept {
            if (visited!=size || changed || (ready && stationary!=size)) failed=true;
            // The existing per-list Order needs three native passes, then
            // checks every input and output before classifying a repetition.
            ready=!failed && visits>=4 && stationary==size;
        }
    };
}
