#include "PCH.h"
#include "StartupCompilers.h"
#include <ShlObj.h>
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif

namespace {
    using namespace StartupD3D;
    constexpr char plugin[]="StartupD3DCache";
    constexpr REL::Version version{1,0,0,0};
    bool open{}, ended{};

    Path archivePath() {
        PWSTR raw=nullptr;
        auto hr=SHGetKnownFolderPath(FOLDERID_LocalAppData,0,nullptr,&raw);
        std::unique_ptr<wchar_t,decltype(&CoTaskMemFree)> local(raw,&CoTaskMemFree);
        require(SUCCEEDED(hr) && raw);
        Path folder(raw);
        require(folder.is_absolute() && std::filesystem::is_directory(folder));
        for (const auto& part:folder) {
            require(_wcsicmp(part.c_str(),L"Data") && _wcsicmp(part.c_str(),L"overwrite"));
        }
        auto plain=[](const Path& path,bool directory) {
            auto attr=GetFileAttributesW(path.c_str());
            require(attr!=INVALID_FILE_ATTRIBUTES && !(attr&FILE_ATTRIBUTE_REPARSE_POINT) &&
                    bool(attr&FILE_ATTRIBUTE_DIRECTORY)==directory);
        };
        for (auto p=folder;p.has_relative_path();p=p.parent_path()) plain(p,true);
        for (const auto* sub:{L"SkyrimStartup",L"D3DCache"}) {
            folder/=sub;
            std::filesystem::create_directory(folder);
            plain(folder,true);
        }
        auto file=folder/L"startup-v1.bin";
        if (std::filesystem::exists(file)) plain(file,false);
        return file;
    }

    void handle(std::uint32_t type) {
        if (ended) return;
        using Bus=SKSE::MessagingInterface;
        try {
            if (type==Bus::kPostLoad || type==Bus::kPostPostLoad) {
                if (!open) {
                    StartupCompilers::begin(archivePath());
                    open=true;
                }
                auto added=StartupCompilers::scan();
                SKSE::log::info("D3DSTART1 {} {} {} {}",GetCurrentProcessId(),type,
                                added,StartupCompilers::compilerCount());
            } else if (type==Bus::kInputLoaded || type==Bus::kDataLoaded) {
                ended=true;
                if (!open) return;
                auto s=StartupCompilers::finish(type==Bus::kDataLoaded);
                if (type==Bus::kInputLoaded && (s.outstanding || StartupCompilers::isArmed())) {
                    ended=false;
                    SKSE::log::info("D3DDRAIN1 {}",s.outstanding);
                    return;
                }
                SKSE::log::info("D3DEND1 pid={} compile={} compile2={} hits={} native={} sampled={} "
                    "bypass={} failed={} checked={} compared={} rejected={} changed={} full={} includes={} "
                    "totalUs={} originalUs={} checkUs={} accepted={} loaded={} written={} diskBytes={} "
                    "ioErrors={} outstanding={}",GetCurrentProcessId(),s.calls1,s.calls2,s.hits,s.native,
                    s.sampled,s.bypass,s.failed,s.checked,s.compared,s.rejected,s.changed,s.full,s.includes,
                    s.totalUs,s.originalUs,s.checkUs,s.accepted,s.loaded,s.written,s.diskBytes,s.ioErrors,s.outstanding);
            }
        } catch (...) {
            SKSE::log::warn("D3D cache unavailable or partially disabled");
        }
    }
    void event(SKSE::MessagingInterface::Message* m) {
        if (m) handle(m->type);
    }
}
#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::D3DCache {
    void onPostLoad(Message* m) { event(m); }
    void onPostPostLoad(Message* m) {
        if (settings().allows(Module::D3DCache)) event(m);
        else handle(SKSE::MessagingInterface::kInputLoaded); // Late legacy DLL, drain the first scan.
    }
    void onInputLoaded(Message* m) { event(m); }
    void onDataLoaded(Message* m) { event(m); }
}
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(plugin);
    data.PluginVersion(version);
    data.UsesAddressLibrary();
    data.UsesNoStructs();
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor()) return false;
    *info={SKSE::PluginInfo::kVersion,plugin,version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor()) return false;
    SKSE::Init(skse,{.logName=plugin});
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(event);
}
#endif
