// Included after the original CryptoPP and Windows includes. All input from
// this scan is private to this process and may be discarded without waiting.
namespace startup::assets {
struct Handle {
    HANDLE value{INVALID_HANDLE_VALUE};
    explicit Handle(const char* path) : value(::CreateFileA(path,GENERIC_READ,
        FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL|FILE_FLAG_SEQUENTIAL_SCAN,nullptr)) {}
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle(){ if (value != INVALID_HANDLE_VALUE) ::CloseHandle(value); }
};
inline bool digest(const std::string& name, Info& info, std::vector<unsigned char>& scratch) {
    Handle h(name.c_str());
    BY_HANDLE_FILE_INFORMATION before{}, after{};
    if (h.value == INVALID_HANDLE_VALUE || ::GetFileType(h.value) != FILE_TYPE_DISK ||
        !::GetFileInformationByHandle(h.value,&before) || before.nFileSizeHigh ||
        !before.nFileSizeLow || before.nFileSizeLow > (32u<<20) ||
        (before.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY))) return false;
    const auto bytes=before.nFileSizeLow;
    scratch.resize(bytes);
    DWORD count{};
    if (!::ReadFile(h.value,scratch.data(),bytes,&count,nullptr) || count != bytes ||
        !::GetFileInformationByHandle(h.value,&after) ||
        before.nFileSizeLow != after.nFileSizeLow || after.nFileSizeHigh ||
        ::CompareFileTime(&before.ftLastWriteTime,&after.ftLastWriteTime)) return false;
    CryptoPP::byte out[CryptoPP::SHA256::DIGESTSIZE];
    CryptoPP::SHA256().CalculateDigest(out,scratch.data(),bytes);
    info.stamp=(std::uint64_t(before.ftLastWriteTime.dwHighDateTime)<<32)|before.ftLastWriteTime.dwLowDateTime;
    info.size=bytes;
    info.hash.assign(reinterpret_cast<const char*>(out),sizeof(out));
    return info.stamp != 0;
}
void start(const std::vector<fs::directory_entry>& roots) {
    auto& w = job();
    std::scoped_lock guard(w.mutex);
    if (w.started || w.stop.load()) return;
    w.started=true;
    try {
        std::thread([source=roots,worker=&w] {
            using Clock = std::chrono::steady_clock;
            try {
                const auto begin = Clock::now();
                const auto base = fs::current_path();
                auto bag=std::make_shared<Bag>();
                std::vector<unsigned char> scratch;
                std::uint64_t bytes{},failed{},trees{};
                for (const auto& root : source) {
                    if (root.is_symlink()) continue;
                    ++trees;
                    for (fs::recursive_directory_iterator it(root),end;it!=end;++it) {
                        if (worker->stop.load()) return;
                        if (bytes>=(6ULL<<30) || bag->size()>=100000) break;
                        const auto& entry = *it;
                        if (entry.is_symlink()) { it.disable_recursion_pending(); continue; }
                        if (entry.is_directory()) {
                            if (::Utils::ContainsStringIgnoreCase(entry.path().string(),".mohidden"sv))
                                it.disable_recursion_pending();
                            continue;
                        }
                        if (!entry.is_regular_file() || !::Utils::CompareStringsIgnoreCase(
                            entry.path().extension().string(), ".hkx"sv)) continue;
                        const auto name=entry.path().string();
                        if (name.size() >= 260 || ::Utils::ContainsStringIgnoreCase(name,".mohidden"sv) ||
                            name.empty() || name.find(':')!=std::string::npos || fs::path(name)!=entry.path()) continue;
                        Info info;
                        if (!digest(name,info,scratch)) { ++failed; continue; }
                        bytes+=info.size;
                        bag->try_emplace(name,std::move(info));
                    }
                }
                if (base!=fs::current_path()) return;
                auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-begin).count();
                std::scoped_lock publish(worker->mutex);
                if (worker->stop.load()) return;
                worker->bytes=bytes;
                worker->milliseconds=ms;
                worker->trees=trees;
                worker->fail=failed;
                worker->result=std::move(bag);
            } catch (...) {}
        }).detach();
    } catch (...) {}
}
} // namespace startup::assets
