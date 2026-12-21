#include "PCH.h"
#include "../suite/Compatibility.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "MenuRoute.h"
#include "../oar/NameScanGate.h"
#include "MenuSite.h"
#include "MenuSources.h"
#include <intrin.h>
#include <thread>
#include <mutex>
#include <memory>

namespace startup::suite::MenuFaces {
    namespace {
        // MSVC hidden return storage and an indirect, 16-byte aligned span.
        using Parse=Buffer*(*)(Buffer*,const Input*,const std::string*,const Mapping*);
        using Drop=void(*)(Buffer*);
        Parse native{};
        Drop destroy{};
        Site site;
        OarNameScan::Gate gate;
        std::mutex lifetime;
        bool closed{},active{},audit{},routed{};
        MappedCall mapped;
        std::uintptr_t module{};
        struct Request {
            std::size_t source;
            Mapping mapping;
            Buffer result{};
            bool owned{};
        };
        struct Work {
            Source sources[4]{
                {"fonts_en.swf",23671336,"9ef185bdc0a12ee9e2fef35a02aab58218be9be6f5afbe5aab544db6db89467c","Futura Book BT",
                 "f22bdba0a486c2f777eb98580bc7d259f4ceeb5d830a7dc184b45d9dc530e15f"},
                {"fonts_futura.swf",3553813,"5f9faf480de5391d7e2d71d231c32c9339ec01583514e25ffbec5e210f5594ed","Futura Book BT",
                 "56431f8c1a2ff4dfb140479ad451008a83555f3baf9677648d6cc969475be479"},
                {"fonts_cn.swf",15025441,"4ad7a6f26fb6c96f300e2701e8e11eab82dd1f4271b8db092053ffdd80b824af","DFMing-B5 Otf W9",
                 "a44c15b4083cb2de572684b185cc55302b7ec2c901271c284cc0d6b5dfbd7644"},
                {"fonts_ja.swf",4224972,"6b4fd510ba48bd22682c52b8a89774a523f1f81d87d9999e59a01c61dffaec39","1_Skyrim_JP_EveryFont_0805",
                 "2566e4cc900ff954618f18bb9b84bc3fb098789230f69d9b58c680196ce16f08"}
            };
            Request requests[7]{
                {0,{sources[0].face}},{1,{sources[1].face}},{0,{"Futura Condensed"}},
                {2,{sources[2].face}},{2,{"Futura Condensed"}},{3,{sources[3].face}},{3,{"Futura Condensed"}}
            };
            std::atomic_bool ready{};
            unsigned visits{},eligible{},used{},checked{},different{},bits{},repacked{};
            bool verified[4]{};
            std::size_t glyphs{};
            std::uint64_t sequence{14695981039346656037ull};
            HANDLE worker{};
            static DWORD WINAPI prepare(void* ptr) noexcept {
                auto& self=*static_cast<Work*>(ptr);
                try {
                    loadLoose(self.sources[0]);
                    loadLoose(self.sources[1]);
                    loadArchive(std::span(self.sources).subspan(2));
                    for (auto& r:self.requests) {
                        auto& s=self.sources[r.source];
                        if (s.bytes.empty()) continue;
                        Input input{s.bytes.data(),s.bytes.size()};
                        native(&r.result,&input,&s.library,&r.mapping);
                        r.owned=true;
                        if (glyphCount(r.result)==SIZE_MAX) return 1;
                    }
                    self.ready.store(true,std::memory_order_release);
                    return 0;
                } catch (...) {
                    return 1;
                }
            }
            Buffer* take(Buffer* out,const Input* input,const std::string* file,const Mapping* mapping) {
                ++visits;
                if (different || !ready.load(std::memory_order_acquire)) return native(out,input,file,mapping);
                for (auto& r:requests) {
                    const auto& s=sources[r.source];
                    if (!r.owned || !matches(s.bytes,*input,s.library,*file,*mapping,r.mapping.name)) continue;
                    ++eligible;
                    if (s.recompressed) repacked|=1u<<r.source;
                    const auto index=static_cast<unsigned>(&r-requests);
                    bits|=1u<<index;
                    sequence=(sequence^(index+1))*1099511628211ull;
                    glyphs+=glyphCount(r.result);
                    // Keep the first (negative) lookup as a live control.
                    if (audit || !index || (s.recompressed && !verified[r.source])) {
                        auto value=native(out,input,file,mapping);
                        ++checked;
                        if (!identical(*out,r.result)) ++different;
                        else verified[r.source]=true;
                        destroy(&r.result);
                        r.owned=false;
                        return value;
                    }
                    // Transfer the original plugin's vector as a whole. The
                    // owning thread will run the usual native destructor.
                    *out=r.result;
                    r.result={};
                    r.owned=false;
                    ++used;
                    return out;
                }
                return native(out,input,file,mapping);
            }
            void release() {
                for (auto& r:requests) if (r.owned) {
                    destroy(&r.result);
                    r.owned=false;
                }
            }
        };
        Work* work{};
        Buffer* parse(Buffer* out,const Input* input,const std::string* file,const Mapping* mapping) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=site.caller || !out || !input || !file ||
                !mapping || !gate.begin(GetCurrentThreadId())) return native(out,input,file,mapping);
            struct Leave { ~Leave() { gate.commit(0); } } leave;
            return work->take(out,input,file,mapping);
        }

        // The same CommonLib route as Wheeler, confined to the verified mapped-face call.
        // No other caller of the parser is redirected. Only undo our own call.
        bool route(bool install) {
            return module && module==reinterpret_cast<std::uintptr_t>(GetModuleHandleW(L"SKSEMenuFramework.dll")) &&
                   mapped.update(module,site.caller,site.parse,reinterpret_cast<std::uintptr_t>(&parse),
                                 install,bridge::reserve);
        }
    }
    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || active) return;
        if (!REL::Module::IsAE()) {
            compat::faces.report("runtime");
            return;
        }
        const auto plugin=GetModuleHandleW(L"SKSEMenuFramework.dll");
        module=reinterpret_cast<std::uintptr_t>(plugin);
        site=Reader{{PluginImage::mapped(plugin)}}.find();
        if (!site) {
            compat::faces.report("unsupported");
            SKSE::log::info("MENU_FACES skipped=unsupported");
            return;
        }
        auto candidate=std::make_unique<Work>();
        void* targets[]{reinterpret_cast<void*>(site.parse)};
        native=reinterpret_cast<Parse>(site.parse);
        routed=route(true);
        if (!routed) {
            SKSE::log::warn("MENU_FACE_STORAGE unavailable capacity={} used={}",
                            mapped.storage.capacity(),mapped.storage.allocated_size());
            if (!modules::directCall(site.caller-5,site.parse)) {
                compat::faces.report("changed");
                return;
            }
            HookAttempt trace{"init"};
            auto status=SuiteMinHook::initialize();
            if (status==MH_OK) {
                trace.stage="create";
                native=nullptr;
                status=MH_CreateHook(targets[0],reinterpret_cast<void*>(&parse),reinterpret_cast<void**>(&native));
            }
            if (status==MH_OK) {
                trace.stage="trampoline";
                status=native?SuiteMinHook::enableTargets(targets,&trace):MH_ERROR_UNSUPPORTED_FUNCTION;
            }
            if (status!=MH_OK) {
                compat::faces.report("hook");
                SKSE::log::warn("MENU_FACES skipped=hook stage={} status={} rollback={} snapshotError={}",
                                trace.stage,int(status),int(trace.rollback),trace.snapshotError);
                return;
            }
        }
        destroy=reinterpret_cast<Drop>(site.destroy);
        audit=settings().audit(Module::MenuFaces);
        active=true;
        work=candidate.release();
        const auto owner=GetCurrentThreadId();
        work->worker=CreateThread(nullptr,0,Work::prepare,work,0,nullptr);
        if (work->worker) gate.start(owner,audit);
        SKSE::log::info("MENU_FACES installed={} audit={} tid={}",int(work->worker!=nullptr),audit,owner);
    }
    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        if (!active) return;
        const auto end=gate.finish();
        void* targets[]{reinterpret_cast<void*>(site.parse)};
        const auto disabled=routed ? (!end.busy && !end.other && route(false)?MH_OK:MH_ERROR_MEMORY_PROTECT)
                                  : SuiteMinHook::disableTargets(targets);
        SKSE::log::info("MENU_FACE_ROUTE local={} restored={} relay={}",
                        int(routed && !mapped.relay),int(disabled==MH_OK),int(routed && mapped.relay));
        // Never free storage in use or remove a trampoline under a caller.
        const auto waitBegin=GetTickCount64();
        const bool joined=work->worker && WaitForSingleObject(work->worker,INFINITE)==WAIT_OBJECT_0;
        const auto waited=GetTickCount64()-waitBegin;
        if (work->worker) CloseHandle(work->worker);
        if (end.busy || !joined) {
            compat::faces.report("busy",0,0,0,true);
            SKSE::log::error("MENU_FACE_RESULT busy={} joined={} disable={}",end.busy,joined,int(disabled));
            return;
        }
        std::unique_ptr<Work> done(work);
        work=nullptr;
        done->release();
        SKSE::log::info("MENU_FACE_SOURCES repacked={} waitMs={}",done->repacked,waited);
        compat::faces.finish(audit,done->checked,done->used,done->different,end.other || disabled!=MH_OK);
        SKSE::log::info("MENU_FACE_RESULT ready={} visits={} eligible={} used={} checked={} different={} glyphs={} mask={} sequence={:016x} other={} disable={}",
            int(done->ready.load()),done->visits,done->eligible,done->used,done->checked,done->different,done->glyphs,
            done->bits,done->sequence,int(end.other),int(disabled));
    }
}
