#pragma once
#include "CompileCache.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteMinHook.h"
#else
#include <MinHook.h>
#endif
#include <psapi.h>
#include <memory>
#include <array>
#include <string_view>

namespace StartupD3D {
    // Public compiler entry points also cover the compiler's own FromFile
    // route. No game addresses or caller DLL identities participate.
    class StartupCompilers {
        struct Entry {
            Compiler api;
            HMODULE module{};
            void* first{};
            void* second{};
        };
        static constexpr size_t capacity=8;
        inline static std::array<Entry,capacity> entries{};
        inline static std::array<void*,2*capacity> targets{};
        inline static size_t targetCount{};
        inline static std::atomic<std::shared_ptr<Session>> current;
        inline static std::shared_ptr<Session> draining;
        inline static thread_local bool within{};
        inline static size_t count{};
        inline static bool started{};
        inline static bool armed{};
        inline static bool stopped{};

        static MH_STATUS setTargets(size_t start, bool enable) noexcept {
#ifdef STARTUP_SUITE_MODULE
            const std::span<void* const> batch{targets.data()+start,targetCount-start};
            using Hooks=startup::suite::SuiteMinHook;
            return enable ? Hooks::enableTargets(batch) : Hooks::disableTargets(batch);
#else
            // Only the standalone compiler cache owns this MinHook queue.
            const auto queue=enable ? MH_QueueEnableHook : MH_QueueDisableHook;
            for (size_t i=start;i<targetCount;++i) {
                if (!targets[i]) return MH_ERROR_NOT_EXECUTABLE;
                const auto status=queue(targets[i]);
                if (status!=MH_OK) return status;
            }
            return MH_ApplyQueued();
#endif
        }

        static HRESULT dispatch(const Request& r) {
            if (within) return r.native();
            auto session=current.load(std::memory_order_acquire);
            if (!session) return r.native();
            struct CallScope {
                CallScope(){ within=true; }
                ~CallScope(){ within=false; }
            } scope;
            return session->invoke(r);
        }

        template<size_t I>
        static HRESULT WINAPI compile(LPCVOID src,SIZE_T size,LPCSTR name,const D3D_SHADER_MACRO* macros,
                                      ID3DInclude* includes,LPCSTR entry,LPCSTR target,UINT f1,UINT f2,
                                      ID3DBlob** out,ID3DBlob** messages) {
            return dispatch({entries[I].api,false,src,size,name,macros,includes,entry,target,f1,f2,
                             0,nullptr,0,out,messages});
        }
        template<size_t I>
        static HRESULT WINAPI compile2(LPCVOID src,SIZE_T size,LPCSTR name,const D3D_SHADER_MACRO* macros,
                                       ID3DInclude* includes,LPCSTR entry,LPCSTR target,UINT f1,UINT f2,
                                       UINT sf,LPCVOID other,SIZE_T n,ID3DBlob** out,ID3DBlob** messages) {
            return dispatch({entries[I].api,true,src,size,name,macros,includes,entry,target,f1,f2,
                             sf,other,n,out,messages});
        }

        template<size_t... I>
        static bool add(HMODULE module, const Path& image, std::index_sequence<I...>) {
            constexpr std::array<decltype(&D3DCompile),capacity> primary{&compile<I>...};
            constexpr std::array<decltype(&D3DCompile2),capacity> extended{&compile2<I>...};
            if (count>=capacity) return false;
            for (size_t i=0;i<count;++i) if (entries[i].module==module) return false;
            auto& e=entries[count];
            auto& api=e.api;
            auto symbol=[&](const char* name) {
                auto p=GetProcAddress(module,name);
                HMODULE owner{};
                if (p && GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                        GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,reinterpret_cast<LPCWSTR>(p),&owner) &&
                        owner==module) return p;
                return FARPROC{};
            };
            api.preprocess=reinterpret_cast<decltype(api.preprocess)>(symbol("D3DPreprocess"));
            api.create=reinterpret_cast<decltype(api.create)>(symbol("D3DCreateBlob"));
            e.first=reinterpret_cast<void*>(symbol("D3DCompile"));
            e.second=reinterpret_cast<void*>(symbol("D3DCompile2"));
            if (!api.create || !api.preprocess || (!e.first && !e.second)) return false;
            api.image=hash(read(image));
            // Keep obtained addresses valid for delayed returns on compiler workers.
            HMODULE held{};
            if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                                    reinterpret_cast<LPCWSTR>(module),&held) || held!=module) return false;
            e.module=held;
            auto bind=[](void* p, auto fn, auto& orig) {
                if (!p) return false;
                void* prior{};
                if (MH_CreateHook(p,reinterpret_cast<void*>(fn),&prior)!=MH_OK) return false;
                orig=reinterpret_cast<std::remove_reference_t<decltype(orig)>>(prior);
                targets[targetCount++]=p;
                return true;
            };
            bool first=bind(e.first,primary[count],api.compile);
            bool second=bind(e.second,extended[count],api.compile2);
            ++count;
            return first || second;
        }

    public:
        static size_t scan() {
            if (stopped || !started) return 0;
            std::vector<HMODULE> mods(2048);
            DWORD bytes{};
            for (;;) {
                require(K32EnumProcessModules(GetCurrentProcess(),mods.data(),
                                               static_cast<DWORD>(mods.size()*sizeof(HMODULE)),&bytes));
                auto n=bytes/sizeof(HMODULE);
                require(n<=32768);
                if (n<=mods.size()) { mods.resize(n); break; }
                mods.resize(n+64);
            }
            size_t added{};
            const auto start=targetCount;
            for (auto m:mods) {
                wchar_t name[128]{};
                if (!K32GetModuleBaseNameW(GetCurrentProcess(),m,name,128) ||
                    _wcsnicmp(name,L"d3dcompiler",11)!=0) continue;
                try {
                    std::wstring path(32768,0);
                    auto n=GetModuleFileNameW(m,path.data(),static_cast<DWORD>(path.size()));
                    require(n && n<path.size());
                    path.resize(n);
                    if (add(m,path,std::make_index_sequence<capacity>{})) ++added;
                } catch (...) { /* Leave an unavailable compiler on its native path. */ }
            }
            if (added) {
                armed=true;
                require(setTargets(start,true)==MH_OK);
            }
            return added;
        }
        static void begin(const Path& archive) {
            require(!started && !stopped);
            auto session=std::make_shared<Session>(archive);
#ifdef STARTUP_SUITE_MODULE
            require(startup::suite::SuiteMinHook::initialize()==MH_OK);
#else
            require(MH_Initialize()==MH_OK);
#endif
            current.store(session,std::memory_order_release);
            started=true;
        }
        static constexpr bool retainSession(bool outstanding, bool stillArmed, bool finalAttempt) noexcept {
            return outstanding || (stillArmed && !finalAttempt);
        }
        static Stats finish(bool finalAttempt = true) {
            if (!stopped) {
                stopped=true;
                draining=current.exchange({});
            }
            Stats result{};
            if (draining) result=draining->finish();
            // Only addresses successfully bound above. Never free in-flight trampolines.
            if (armed && setTargets(0,false)!=MH_OK) ++result.ioErrors;
            else armed=false;
            // Dispatch no longer acquires the session after current.exchange.
            // A failed last disable needs the trampoline, not an idle cache.
            if (!retainSession(result.outstanding, armed, finalAttempt)) draining.reset();
            return result;
        }
        static bool isArmed() noexcept { return armed; }
        static size_t compilerCount() { return count; }
    };
}
