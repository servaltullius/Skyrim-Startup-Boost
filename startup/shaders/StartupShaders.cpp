// Local startup cache for the utility shaders of a specific Community Shaders build.
// Only the main thread, after PostPostLoad and before InputLoaded.
#include "PCH.h"
#include <SKSE/IAT.h>
#include "BlobStore.h"
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <chrono>
#include <atomic>
#include <format>
#include <optional>

namespace {
    using namespace StartupShaders;
    using Blob=Microsoft::WRL::ComPtr<ID3DBlob>;
    using Clock=std::chrono::steady_clock;
    using Path=std::filesystem::path;
    constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
    constexpr char name[]="SkyrimStartupShaders";
    constexpr REL::Version version{0,1,0,0};
    constexpr char supported[]="DD62E5F6E18E1749B684D1D6BABF79B047E5616E80B7E70470E57AC47FCF24C2";
    using Compile=decltype(&D3DCompileFromFile);
    struct Info {
        uint32_t calls{}, bypass{}, hits{}, compiled{}, added{}, failed{}, differing{}, compare{}, otherDeps{};
        int64_t totalUs{}, originalUs{};
        Stream outputs;
    };
    struct Session {
        DWORD owner{};
        std::uintptr_t slot{};
        bool audit{};
        Path file;
        Key compiler{};
        Cache archive;
        Info stats;
    };
    Session state;
    std::atomic<bool> enabled{};
    Compile original=nullptr;

    inline auto micros(Clock::time_point t) {
        return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-t).count();
    }
    std::string hex(const Key& bytes) {
        std::string text;
        for (auto b:bytes) text+=std::format("{:02X}",b);
        return text;
    }

    // Record the exact includes selected by the mod's own resolver. No path list
    // from disk is followed. A different branch in preprocessing disqualifies a miss.
    struct Dependencies final : ID3DInclude {
        ID3DInclude* source;
        Stream trace;
        bool good=true;
        explicit Dependencies(ID3DInclude* p):source(p) {}
        HRESULT STDMETHODCALLTYPE Open(D3D_INCLUDE_TYPE type,LPCSTR file,LPCVOID parent,
                                       LPCVOID* data,UINT* len) override {
            auto result=source->Open(type,file,parent,data,len);
            if (result!=S_OK || !data || !len || !*data) good=false;
            if (good) try {
                trace.u32(static_cast<uint32_t>(type));
                trace.string(file);
                trace.field(*data,*len);
            } catch (...) { good=false; }
            return result;
        }
        HRESULT STDMETHODCALLTYPE Close(LPCVOID data) override {
            auto result=source->Close(data);
            if (result!=S_OK) good=false;
            return result;
        }
    };

    Bytes bytes(ID3DBlob* blob) {
        if (!blob) return {};
        auto p=static_cast<const Byte*>(blob->GetBufferPointer());
        auto size=blob->GetBufferSize();
        require(size<=maxBlob && p);
        return {p,p+size};
    }
    Blob makeBlob(const Bytes& src) {
        Blob b;
        if (!src.empty()) {
            require(SUCCEEDED(D3DCreateBlob(src.size(),b.GetAddressOf())) && b);
            std::memcpy(b->GetBufferPointer(),src.data(),src.size());
        }
        return b;
    }
    void track(Info& stats,const Key& k,const Record& record) {
        stats.outputs.append(k.data(),k.size());
        auto sum=hash(record.code);
        stats.outputs.append(sum.data(),sum.size());
    }

    struct Job {
        LPCWSTR file;
        const D3D_SHADER_MACRO* defines;
        ID3DInclude* includes;
        LPCSTR entry;
        LPCSTR model;
        UINT f1, f2;
        ID3DBlob** result;
        ID3DBlob** errors;
        HRESULT compile(ID3DInclude* callback) const {
            return original(file,defines,callback,entry,model,f1,f2,result,errors);
        }
        Key fingerprint(Dependencies& deps,Key& raw) const {
            Blob input, preprocessed, warnings;
            require(SUCCEEDED(D3DReadFileToBlob(file,input.GetAddressOf())) && input);
            auto source=bytes(input.Get());
            raw=hash(source);
            const auto label=Path(file).string();
            require(SUCCEEDED(D3DPreprocess(source.data(),source.size(),label.c_str(),defines,&deps,
                                           preprocessed.GetAddressOf(),warnings.GetAddressOf())) &&
                    preprocessed && deps.good);
            Stream s;
            s.string(supported);
            s.append(state.compiler.data(),32);
            s.field(file,wcslen(file)*sizeof(wchar_t));
            s.string(entry);
            s.string(model);
            s.u32(f1); s.u32(f2);
            s.u32(errors!=nullptr);
            s.u32(defines!=nullptr);
            if (defines) for (auto d=defines;d->Name;++d) {
                s.string(d->Name);
                s.string(d->Definition);
            }
            s.u32(UINT32_MAX);
            s.append(raw.data(),32);
            s.field(deps.trace.b.data(),deps.trace.b.size());
            s.field(preprocessed->GetBufferPointer(),preprocessed->GetBufferSize());
            return s.finish();
        }
        HRESULT process(Info& stats) const {
            ++stats.calls;
            if (!file || !entry || !model || !result || !includes ||
                includes==D3D_COMPILE_STANDARD_FILE_INCLUDE || (f1 & D3DCOMPILE_DEBUG)) {
                ++stats.bypass;
                return compile(includes);
            }
            Dependencies deps(includes), actual(includes);
            Key key{}, raw{};
            const Record* known=nullptr;
            try {
                key=fingerprint(deps,raw);
                auto it=state.archive.find(key);
                if (it!=state.archive.end()) known=&it->second;
                if (known && !state.audit) {
                    auto out=makeBlob(known->code);
                    auto warn=makeBlob(known->warnings);
                    track(stats,key,*known);
                    if (errors) *errors=warn.Detach();
                    *result=out.Detach();
                    ++stats.hits;
                    return S_OK;
                }
            } catch (...) {
                ++stats.bypass;
                return compile(includes);
            }

            auto begin=Clock::now();
            auto hr=compile(&actual);
            stats.originalUs+=micros(begin);
            ++stats.compiled;
            if (hr!=S_OK || !*result) {
                ++stats.failed;
                return hr;
            }
            // From this point onward, failure to cache must leave the original
            // return value and COM references completely untouched.
            try {
                Record rec{bytes(*result),errors ? bytes(*errors) : Bytes{}};
                Blob end;
                require(valid(rec.code));
                if (!actual.good || actual.trace.b!=deps.trace.b ||
                    FAILED(D3DReadFileToBlob(file,end.GetAddressOf())) ||
                    !end || hash(bytes(end.Get()))!=raw) {
                    ++stats.otherDeps;
                    return hr;
                }
                track(stats,key,rec);
                if (known) {
                    ++stats.compare;
                    stats.differing+=rec!=*known;
                } else if (state.archive.size()<maxCount && !state.audit) {
                    state.archive.emplace(key,std::move(rec));
                    ++stats.added;
                }
            } catch (...) { ++stats.failed; }
            return hr;
        }
    };
    HRESULT WINAPI utility(LPCWSTR file,const D3D_SHADER_MACRO* defines,ID3DInclude* includes,
                           LPCSTR entry,LPCSTR model,UINT f1,UINT f2,ID3DBlob** result,ID3DBlob** errors) {
        Job job{file,defines,includes,entry,model,f1,f2,result,errors};
        if (!enabled.load() || GetCurrentThreadId()!=state.owner) return job.compile(includes);
        const auto begin=Clock::now();
        const auto hr=job.process(state.stats);
        state.stats.totalUs+=micros(begin);
        return hr;
    }

    Path dll(HMODULE module) {
        std::wstring value(32768,L'\0');
        auto n=GetModuleFileNameW(module,value.data(),static_cast<DWORD>(value.size()));
        require(module && n>0 && n<value.size());
        value.resize(n);
        return Path(value);
    }
    void start() {
        const auto cs=GetModuleHandleW(L"CommunityShaders.dll");
        const auto compiler=GetModuleHandleW(L"D3DCompiler_47.dll");
        SKSE::log::info("CS probe modules {} {}",bool(cs),bool(compiler));
        require(cs && compiler);
        auto revision=hex(hash(read(dll(cs))));
        SKSE::log::info("CS build {}",revision);
        require(revision==supported);
        auto& s=state;
        s.slot=SKSE::GetIATAddr(reinterpret_cast<REX::W32::HMODULE>(cs),"D3DCompiler_47.dll","D3DCompileFromFile");
        // Compare to the actual export. The local linker thunk may have a distinct address.
        auto native=reinterpret_cast<Compile>(GetProcAddress(compiler,"D3DCompileFromFile"));
        SKSE::log::info("CS compiler export {} direct {}",bool(native),
                        s.slot && *reinterpret_cast<Compile*>(s.slot)==native);
        require(s.slot && native && *reinterpret_cast<Compile*>(s.slot)==native);
        original=native;
        s.compiler=hash(read(dll(compiler)));
        s.owner=GetCurrentThreadId();
        std::wstring folder(32768,L'\0');
        auto n=GetEnvironmentVariableW(L"LOCALAPPDATA",folder.data(),static_cast<DWORD>(folder.size()));
        require(n && n<folder.size());
        folder.resize(n);
        s.file=Path(folder)/L"SkyrimStartupShaders-v1.bin";
        require(s.file.is_absolute());
        s.audit=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimStartupShaders.audit");
        if (std::filesystem::exists(s.file)) {
            try { s.archive=decode(read(s.file)); }
            catch (...) { SKSE::log::warn("Ignoring invalid startup cache"); }
        }
        SKSE::log::info("CSSTART1 {} {} {}",GetCurrentProcessId(),s.audit,s.archive.size());
        REL::safe_write(s.slot,reinterpret_cast<std::uintptr_t>(&utility));
        enabled.store(true);
    }
    void finish() {
        if (!enabled.exchange(false)) return;
        auto& s=state;
        if (*reinterpret_cast<Compile*>(s.slot)==&utility)
            REL::safe_write(s.slot,reinterpret_cast<std::uintptr_t>(original));
        auto& t=s.stats;
        bool saved=false;
        if (t.added && !s.audit) try { saved=commit(s.file,s.archive); } catch (...) {}
        const auto total=t.outputs.b.empty()?std::string("empty"):hex(t.outputs.finish());
        SKSE::log::info("CSEND1 {} {} {} {} {} {} {} {} {} {} {} {} {}",
            t.calls,t.bypass,t.hits,t.compiled,t.added,t.failed,t.compare,t.differing,t.otherDeps,
            t.totalUs,t.originalUs,saved,total);
        s.archive.clear();
        t.outputs.b.clear();
    }
    void onMessage(SKSE::MessagingInterface::Message* m) {
        if (!m) return;
        using Bus=SKSE::MessagingInterface;
        try {
            if (m->type==Bus::kPostPostLoad && !state.owner) start();
            else if (m->type==Bus::kInputLoaded || m->type==Bus::kDataLoaded) finish();
        } catch (...) { SKSE::log::warn("Unsupported shader configuration or cache unavailable"); }
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(version);
    v.CompatibleVersions({runtime});
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(onMessage);
}
