#pragma once
#include <Windows.h>
#include <chrono>
#include <cstring>
#include <string_view>

namespace startup::suite::GlobalLocations {
    using Clock=std::chrono::steady_clock;
    struct Node { Node* next; void* location; };

    // Lives on the stack of one 69914 invocation. Only a native miss on its
    // first loose node can be used, and only by the immediate next node.
    struct Visit {
        Node* node{};
        Node* next{};
        void* object{};
        const char* prefix{};
        char text[MAX_PATH]{}, name[MAX_PATH]{}, path[MAX_PATH]{};
        unsigned queries{}, result{};
        DWORD error{};
        bool success{}, directory{};
        Clock::time_point end{};

        static bool copy(char (&out)[MAX_PATH],const char* p) noexcept {
            const auto n=p?strnlen(p,MAX_PATH):0;
            if (!n || n==MAX_PATH) return false;
            std::memcpy(out,p,n+1);
            return true;
        }
        bool missing() const noexcept {
            return result==1 && queries==1 && !success &&
                (error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND);
        }
        bool eligible(const Visit& second,size_t ordinal,Clock::time_point now) const noexcept {
            return ordinal==2 && missing() && node!=second.node && next==second.node &&
                object!=second.object && prefix && prefix==second.prefix &&
                text[0] && !std::strcmp(text,second.text) && name[0] && !std::strcmp(name,second.name) &&
                path[0] && path[1]==':' && path[2]=='\\' && !std::strpbrk(path,"*?") &&
                now>=end && now-end<=std::chrono::milliseconds(1);
        }
        bool agrees(const Visit& second) const noexcept {
            return second.missing() && error==second.error && !std::strcmp(path,second.path);
        }
    };
}
