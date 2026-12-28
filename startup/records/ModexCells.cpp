#include "PCH.h"
#include "../suite/Compatibility.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../oar/NameScanGate.h"
#include "CellInput.h"
#include "CellInstall.h"
#include "ModexSite.h"
#include <intrin.h>

namespace startup::suite::ModexCells {
    namespace {
        using namespace startup::records;
        using Cache=int(*)(void*,RE::TESFile*,void*);
        using Seek=bool(*)(RE::TESFile*,bool);
        using Insert=void*(*)(void*,void*,U32*,void*);
        using Runtime=U32(*)(RE::TESFile*,U32);

        std::mutex lifetime;
        Site site;
        Cache originalCache{};
        Seek originalSeek{};
        Insert originalInsert{};
        void* targets[3]{};
        bool installed{},closed{},started{},audit{};
        OarNameScan::Gate gate;
        std::unique_ptr<Collection> source;
        bool waiting{};  // The index is still being built. The first call takes it.
        Fingerprint sequence;
        unsigned visits{},eligible{},used{},checked{},recordsSeen{},named{},different{};

        // Use Modex's own constructor and delete for both elements. Its
        // try_emplace moves them on success, leaves them owned on duplicate.
        // Each input is <=511 bytes, below the aligned allocation threshold.
        struct Text {
            char bytes[16]{};
            std::size_t length{},capacity{};
            char* heap() const noexcept {
                char* p{};
                std::memcpy(&p,bytes,sizeof(p));
                return p;
            }
            std::string_view view() const noexcept {
                return {capacity>15?heap():bytes,length};
            }
        };
        struct Pair { Text edid,plugin; };
        static_assert(sizeof(Pair)==64 && offsetof(Text,capacity)==24);
        struct Owned {
            Pair row;
            void set(Text& s,std::string_view v) {
                reinterpret_cast<void(*)(Text*,const char*,std::size_t)>(site.assign)(&s,v.data(),v.size());
            }
            ~Owned() {
                for (auto s:{&row.plugin,&row.edid})
                    if (s->capacity>15)
                        reinterpret_cast<void(*)(void*,std::size_t)>(site.release)(s->heap(),s->capacity+1);
            }
        };
        struct Frame {
            RE::TESFile* file;
            void* map;
            CellIndex index{};
            std::size_t position{};
            int expected{};
            bool sought{},compare{},fast{},mismatch{};
            void observe(U32 raw,U32 id,std::string_view name,std::string_view plugin) noexcept {
                sequence.feed(raw);
                sequence.feed(id);
                sequence.feed(name);
                sequence.feed(plugin);
                ++recordsSeen;
                if (compare) {
                    if (position>=index.list.size()) mismatch=true;
                    else {
                        const auto& cell=index.list[position];
                        if (cell.rawID!=raw || reinterpret_cast<Runtime>(site.runtime)(file,cell.rawID)!=id ||
                            cell.edid!=name || plugin!=file->GetFilename()) mismatch=true;
                    }
                }
                ++position;
            }
            bool prepare() noexcept {
                if (position || different || !source) return false;
                HANDLE opened{};
#ifdef STARTUP_NEXUS_TRIAL
                if (file->file && file->file->file) opened=Nexus::openedFile(file->file->file);
#endif
                try {
                    if (indexFile(*file,index,source.get(),opened)!=Status::ok) return false;
                    for (const auto& cell:index.list) {
                        if (cell.found && cell.edid.empty()) return false;
                        expected+=cell.found;
                    }
                } catch (...) { return false; }
                ++eligible;
                compare=audit || eligible%64==1;
                return !compare;
            }
            void emit() {
                const auto plugin=file->GetFilename();
                for (const auto& cell:index.list) {
                    auto id=reinterpret_cast<Runtime>(site.runtime)(file,cell.rawID);
                    Owned data;
                    data.set(data.row.edid,cell.edid);
                    data.set(data.row.plugin,plugin);
                    observe(cell.rawID,id,data.row.edid.view(),data.row.plugin.view());
                    alignas(16) unsigned char result[32]{};
                    originalInsert(map,result,&id,&data.row);
                }
                fast=true;
            }
        };
        thread_local Frame* current{};

        int onCache(void* self,RE::TESFile* file,void* map) {
            const auto caller=reinterpret_cast<std::uintptr_t>(_ReturnAddress());
            if (!file || !map || (caller!=site.first && caller!=site.second) ||
                !gate.begin(GetCurrentThreadId())) return originalCache(self,file,map);
            if (std::exchange(waiting,false)) source=take();
            Frame frame{file,map};
            current=&frame;
            struct Leave { ~Leave() { current=nullptr; gate.commit(0); } } leave;
            ++visits;
            sequence.feed(0xf11e);
            sequence.feed(file->GetFilename());
            // Always let the plugin do its normal OpenTES, validation and CloseTES.
            const int count=originalCache(self,file,map);
            if (frame.compare) {
                ++checked;
                if (count!=frame.expected || frame.mismatch || frame.position!=frame.index.list.size())
                    ++different;
            }
            if (frame.fast) {
                ++used;
                if (count!=0 || frame.position!=frame.index.list.size()) ++different;
            }
            const int value=frame.fast?frame.expected:count;
            if (value>0) named+=static_cast<unsigned>(value);
            sequence.feed(static_cast<U32>(value));
            return value;
        }
        bool onSeek(RE::TESFile* file,bool skip) {
            auto* f=current;
            if (f && f->file==file && !f->sought &&
                reinterpret_cast<std::uintptr_t>(_ReturnAddress())==site.seekReturn) {
                f->sought=true;
                if (skip && f->prepare()) {
                    f->emit();
                    return false;
                }
            }
            return originalSeek(file,skip);
        }
        void* onInsert(void* map,void* result,U32* key,void* pair) {
            auto* f=current;
            if (f && map==f->map && reinterpret_cast<std::uintptr_t>(_ReturnAddress())==site.insertReturn) {
                Pair row;
                std::memcpy(&row,pair,sizeof(row));
                f->observe(f->file->currentform.formID,*key,row.edid.view(),row.plugin.view());
            }
            return originalInsert(map,result,key,pair);
        }
        Site inspect() {
            return Reader{{PluginImage::mapped(GetModuleHandleW(L"Modex.dll"))}}.find();
        }
        // Nothing will ask for the index any more. Stop it if it still runs.
        void drop() {
            if (std::exchange(waiting,false)) take();
            source.reset();
        }
    }

#ifdef STARTUP_RUNTIME_170104
    // Modex reads UI data before InputLoaded. A structural match here only
    // suppresses the fallback. It never authorizes a TESFile operation.
    void probeText() {
        std::scoped_lock lock(lifetime);
        if (closed || started) return;
        const auto image=GetModuleHandleW(L"Modex.dll");
        if (!image) return;
        const auto found=Reader{{PluginImage::mapped(image)}}.find(false);
        if (!found || found.seekReturn!=found.cache+0x4d1)
            text::start(Module::ModexCells);
    }
#endif

    void begin() {
        std::scoped_lock lock(lifetime);
        if (closed || started) return;
        if (!inspect()) {
#ifdef STARTUP_RUNTIME_170104
            text::start(Module::ModexCells);
#endif
            compat::cells.report("unsupported");
            return;
        }
        started=true;
        records::begin();
    }

    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || installed || !started) return;
        waiting=connectsEarly();
        if (!waiting) source=take();
        site=inspect();
        if (!site || (!source && !waiting)) {
            drop();
#ifdef STARTUP_RUNTIME_170104
            text::start(Module::ModexCells);
#endif
            compat::cells.report("unsupported_or_unready");
            SKSE::log::info("MODEX_CELLS skipped=unsupported_or_unready");
            return;
        }
        targets[0]=reinterpret_cast<void*>(site.cache);
        targets[1]=reinterpret_cast<void*>(site.seek);
        targets[2]=reinterpret_cast<void*>(site.insert);
        void* callbacks[]{reinterpret_cast<void*>(&onCache),reinterpret_cast<void*>(&onSeek),reinterpret_cast<void*>(&onInsert)};
        void** originals[]{reinterpret_cast<void**>(&originalCache),reinterpret_cast<void**>(&originalSeek),
                           reinterpret_cast<void**>(&originalInsert)};
        const auto initial=SuiteMinHook::initialize();
        bool unsafe=false;
        auto report=[&](int pass,const HookAttempt& trace,MH_STATUS status) noexcept {
            unsafe=std::string_view(trace.stage)=="prior-rollback" ||
                   (std::string_view(trace.stage)=="apply" && trace.rollback!=MH_OK);
            try {
                SKSE::log::warn("MODEX_CONNECT pass={} stage={} status={} rollback={} snapshot={}",
                    pass,trace.stage,int(status),int(trace.rollback),trace.snapshotError);
            } catch (...) {}
        };
        if (initial!=MH_OK) report(1,HookAttempt{"init"},initial);
        if (initial!=MH_OK || !installCells([&](unsigned i) {
                const auto status=MH_CreateHook(targets[i],callbacks[i],originals[i]);
                return status==MH_OK && !*originals[i] ? MH_ERROR_UNSUPPORTED_FUNCTION : status;
            },[] { return inspect()==site; },[](HookAttempt& trace) {
                return SuiteMinHook::enableTargets(targets,&trace);
            },report)) {
            drop();
            compat::cells.report("hook",0,0,0,unsafe);
#ifdef STARTUP_RUNTIME_170104
            if (!unsafe) text::start(Module::ModexCells);
#endif
            SKSE::log::warn("MODEX_CELLS skipped=hook");
            return;
        }
        installed=true;
        audit=settings().audit(Module::ModexCells);
        const auto owner=dataThread();
        gate.start(owner,audit);
        SKSE::log::info("MODEX_CELLS installed=1 audit={} tid={} indexed={} ms={}",
                        audit,owner,source?source->files.size():0,source?source->ms:0);
    }

    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        if (!installed) {
            if (started) take();
            return;
        }
        const auto end=gate.finish();
        const auto disabled=SuiteMinHook::disableTargets(targets);
        if (end.busy) {
            compat::cells.report("busy",0,0,0,true);
            SKSE::log::error("MODEX_CELL_RESULT busy=1 disable={}",int(disabled));
            return;
        }
        const bool failed=end.other || disabled!=MH_OK;
        if (source || waiting) compat::cells.finish(audit,checked,used,different,failed);
        else compat::cells.report("unready",0,0,0,failed);
        drop();
        SKSE::log::info("MODEX_CELL_RESULT visits={} eligible={} used={} checked={} records={} named={} different={} other={} disable={} sequence={:016x}",
            visits,eligible,used,checked,recordsSeen,named,different,int(end.other),int(disabled),sequence.value);
    }
}
