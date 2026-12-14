#pragma once
#include <algorithm>
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace startup::loose {
// Per-call tree. Jobs write only their assigned directory. A serial walk of
// child slots replays the same depth-first sequence in native enumeration order.
struct Directory;
struct Slot {
    std::string file;
    std::unique_ptr<Directory> child;
};
struct Directory {
    std::string path;
    std::vector<Slot> slots;
    explicit Directory(std::string s):path(std::move(s)){}
    Directory* subdir(std::string s) {
        slots.push_back({{},std::make_unique<Directory>(std::move(s))});
        return slots.back().child.get();
    }
    void file(std::string s) { slots.push_back({std::move(s),{}}); }
    template<class Visit> void walk(Visit& emit) const {
        for(const auto& pos:slots) {
            if(pos.child) pos.child->walk(emit);
            else emit(pos.file.c_str());
        }
    }
};
struct Fingerprint {
    std::uint64_t hash=14695981039346656037ull;
    std::uint64_t names{},bytes{};
    void append(const char* s) noexcept {
        ++names;
        for(;*s;++s){
            hash=(hash^static_cast<unsigned char>(*s))*1099511628211ull;
            ++bytes;
        }
        hash*=1099511628211ull; // zero terminates each path
    }
};

inline bool root(std::string_view p) {
    if (p.empty() || p.size()>=255 || p.back()!='\\') return false;
    std::size_t at=0;
    for(std::size_t i=0;i<p.size();++i) {
        const auto c=static_cast<unsigned char>(p[i]);
        if(c<32 || c>126 || c=='*' || c=='?' || c==':' || c=='/' || c=='"' ||
           c=='|' || c=='<' || c=='>') return false;
        if(c=='\\'){
            if(at==i || p[i-1]=='.' || p[i-1]==' ') return false;
            at=i+1;
        }
    }
    return true;
}
} // namespace startup::loose
