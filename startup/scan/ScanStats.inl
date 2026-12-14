#include "../ScanStats.h"
#include <chrono>
namespace ScanStats {
namespace {
std::atomic<DWORD> owner{};
View result{};
Group* focus{};
bool used{};
inline bool measuring() noexcept
{
    const auto t=owner.load(std::memory_order_relaxed);
    return t && t==GetCurrentThreadId();
}
inline U now() noexcept
{
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
class Scope {
    Group* group;
    Index key;
    U start;
public:
    Scope(Group* g,Index k):group(g),key(k),start(g?now():0){}
    ~Scope(){if(group) group->v[key]+=now()-start;}
};
inline Group* selected(){return measuring()?focus:nullptr;}
struct Current {
    Group* previous{};
    bool active{};
    explicit Current(Group* g) : active(measuring())
    {
        if (active) previous=std::exchange(focus,g);
    }
    ~Current(){if(active) focus=previous;}
};
void mix(U& h, U n){h=(h^n)*1099511628211ull;}
void name(U& hash,std::wstring_view text)
{
    mix(hash,text.size());
    for(auto c:text) mix(hash,c);
}
int classify(const UnicodeString& path)
{
    std::wstring_view v(static_cast<LPCWSTR>(path),path.size());
    constexpr std::wstring_view bases[]={L"meshes",L"textures",L"sound",L"interface",L"music"};
    for (auto p=v.find(L'\\');p!=v.npos;p=v.find(L'\\',p+1)) {
        if(v.size()-p<6 || _wcsnicmp(v.data()+p,L"\\data\\",6)!=0) continue;
        v.remove_prefix(p+6);
        const auto root=v.substr(0,v.find_first_of(L"\\/"));
        int i=0;
        for(auto s:bases){
            if(root.size()==s.size() && !_wcsnicmp(root.data(),s.data(),s.size()))return i;
            ++i;
        }
        return 5;
    }
    return -1;
}
void capture(Group& g, const DirectoryRecordLayout& layout, std::span<const std::byte> data)
{
    while(!data.empty()) {
        const DirectoryRecord record(layout,data);
        if(record.isTruncated()){++g.v[failures];break;}
        name(g.v[namesHash],record.fileNameView());
        ++g.v[returns];
        // Skip mutable access time, index and padding. For regular file listings
        // compare last write time, length and attributes. Ignore dot metadata.
        if(layout.informationClass!=FileNamesInformation && record.fileNameView()!=L"." &&
           record.fileNameView()!=L".." && data.size()>=sizeof(FILE_DIRECTORY_INFORMATION)-8) {
            FILE_DIRECTORY_INFORMATION d{};
            std::memcpy(&d,data.data(),offsetof(FILE_DIRECTORY_INFORMATION,FileName));
            mix(g.v[metadataHash],static_cast<U>(d.LastWriteTime.QuadPart));
            mix(g.v[metadataHash],static_cast<U>(d.EndOfFile.QuadPart));
            mix(g.v[metadataHash],d.FileAttributes);
        }
        const auto n=record.nextEntryOffset();
        if(!n) break;
        if(n%2 || n>=data.size()){++g.v[failures];break;}
        data=data.subspan(n);
    }
}
}
extern "C" __declspec(dllexport) bool usvfsBeginStartupScanV1() noexcept
{
    if(used) return false;
    used=true;
    result.tid=GetCurrentThreadId();
    result.mode=SCAN_MODE;
    for(auto& g:result.group) g.v[namesHash]=g.v[metadataHash]=14695981039346656037ull;
    owner.store(result.tid);
    return true;
}
extern "C" __declspec(dllexport) const View* usvfsEndStartupScanV1() noexcept
{
    if(!measuring()) return nullptr;
    owner.store(0);
    return &result;
}
}
