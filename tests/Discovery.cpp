// Run from an empty private test directory. Never use the game folder.
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <future>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace fs = std::filesystem;
namespace StartupBatch { bool reference() { return false; } }
namespace logger {
    template<class... Args> void info(Args&&...) {}
    template<class... Args> void warn(Args&&...) {}
}
namespace Utils {
    bool IsDirectory(const fs::directory_entry& e) { return fs::is_directory(e.path()); }
    bool CompareStringsIgnoreCase(std::string_view a, std::string_view b)
    {
        return std::ranges::equal(a,b,[](unsigned char l,unsigned char r) {
            return std::tolower(l)==std::tolower(r);
        });
    }
}
namespace Parsing {
    using namespace std::literals;
    bool IsPathValid(const fs::path& p) {
        auto s = p.string();
        for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        return s.find(".mohidden")==std::string::npos;
    }
#include "../startup/perf/StartupDiscovery.inl"
}

int main()
{
    using namespace Parsing;
    if (!fs::is_empty(fs::current_path())) return 2;
    const fs::path root = "data\\meshes\\";
    fs::create_directories(root/"actors/character/animations/OpenAnimationReplacer/nested/DynamicAnimationReplacer");
    fs::create_directories(root/"custom/oddProject/dYnAmIcAnImAtIoNrEpLaCeR");
    fs::create_directories(root/"old.MOHIDDEN/OpenAnimationReplacer");
    fs::create_directories(root/"other/OpenAnimationReplacer.ext");
    std::ofstream(root/"OpenAnimationReplacer")<<"file";
    fs::directory_entry start(root);
    auto expected = Discovery::scan(start);
    assert(expected.roots.size()==3 && expected.files==1);
    for (const auto& p : expected.roots) {
        assert(p.path().string().find("nested")==std::string::npos);
        assert(p.path().string().find("MOHIDDEN")==std::string::npos);
    }
    BeginDiscovery();
    BeginDiscovery();
    auto actual = Discovery::consume(start);
    assert(actual && actual->roots==expected.roots);
    assert(!Discovery::consume(start));
    auto inject=[&](auto value) {
        Discovery::pending().task=std::async(std::launch::deferred,[value]{ return value; });
        assert(!Discovery::consume(start));
    };
    auto stale = expected;
    stale.base /= "differentDirectory";
    inject(stale);
    inject(Discovery::Snapshot{expected.base});
    expected.roots.emplace_back(root/"missing");
    inject(expected);
    Discovery::pending().task=std::async(std::launch::deferred,[]()->Discovery::Snapshot {
        throw std::runtime_error("test failure");
    });
    assert(!Discovery::consume(start));
}
