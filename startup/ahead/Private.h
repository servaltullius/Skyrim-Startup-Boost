#pragma once
#include <atomic>
#include <filesystem>
#include <stdexcept>

namespace startup::ahead {
struct Limit {
    std::atomic<std::uint64_t> bytes{};
    std::atomic<unsigned> count{},entries{};
    std::atomic<bool> stop{};
};
struct Reader {
    Limit& limit;
    std::vector<unsigned char> scratch;
    inline static thread_local Reader* current=nullptr;
    explicit Reader(Limit& l):limit(l){current=this;}
    ~Reader(){current=nullptr;}
    Reader(const Reader&)=delete;
    Reader& operator=(const Reader&)=delete;
    std::string calculate(std::string_view path);
};
inline void examine(const std::filesystem::directory_entry& e) {
    auto& limit=Reader::current->limit;
    if(limit.stop.load() || limit.entries.fetch_add(1)>=400000 ||
       e.path().native().size()>256 || e.is_symlink())throw std::runtime_error("entry");
    const auto attr=::GetFileAttributesW(e.path().c_str());
    if(attr==INVALID_FILE_ATTRIBUTES || (attr&FILE_ATTRIBUTE_REPARSE_POINT))throw std::runtime_error("link");
}
void finish() noexcept;
struct Closing { ~Closing(){finish();} };
}
