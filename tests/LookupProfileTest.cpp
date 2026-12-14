#include "../startup/trace/LookupProfile.h"
#include <cassert>
#include <cstddef>
#include <thread>
#include <vector>
#include <string_view>
namespace LookupProfile {
extern "C" bool usvfsBeginLookupProfileV1() noexcept;
extern "C" void usvfsEndLookupProfileV1() noexcept;
extern "C" const View* usvfsLookupSnapshotV1() noexcept;
std::int64_t start() noexcept;
void finish(std::int64_t, const wchar_t*, std::size_t, bool) noexcept;
}

int main()
{
    using namespace LookupProfile;
    assert(!start() && !usvfsLookupSnapshotV1());
    assert(usvfsBeginLookupProfileV1());
    assert(!usvfsBeginLookupProfileV1());
    std::vector<std::thread> workers;
    constexpr std::wstring_view path = L"G:\\Sample\\Data\\Textures\\경로.dds";
    for (int worker = 0; worker < 8; ++worker) {
        workers.emplace_back([=](){
            for (int i = 0; i < 5000; ++i)
                finish(start(),path.data(),path.size(),i%2==0);
        });
    }
    for (auto& t : workers) t.join();
    usvfsEndLookupProfileV1();
    assert(!start());
    const View* v = usvfsLookupSnapshotV1();
    assert(v && v->count==40000 && !v->dropped && v->chars==v->count*path.size());
    unsigned hits = 0;
    for (unsigned i=0;i<v->count;++i) {
        const Row& r=v->rows[i];
        assert(r.startNs && r.endNs>=r.startNs && r.tid);
        assert(std::wstring_view(v->text+r.pos,r.length)==path);
        hits+=r.found;
    }
    assert(hits==20000);
}
