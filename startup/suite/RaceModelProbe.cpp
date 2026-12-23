#include "PCH.h"
#include "SuiteModules.h"
#include "SuiteMinHook.h"
#include "RaceProbeSite.h"
#include "RaceProbeOwner.h"
#include <atomic>
#include <intrin.h>
#include <memory>

namespace startup::suite::RaceModelProbe {
    namespace {
        using Binary = RE::BSResourceNiBinaryStream;
        using Stream = RE::BSTSmartPointer<RE::BSResource::Stream>;
        using Resolve = std::uint32_t (*)(const char*, Stream&, bool, RE::BSResource::Location*);
        static_assert(sizeof(Binary)==0x38 && sizeof(std::string)==32 && sizeof(Stream)==8);
        Binary* (*construct)(Binary*, const std::string&){};
        void (*destroy)(Binary*){};
        Resolve resolve{};
        Site site{};
        bool audit{};
        std::atomic_bool active{}, finished{};
        thread_local Owner<Binary> owner{};
        std::atomic_uint64_t calls{}, hits{}, released{}, missing{}, empty{}, other{}, different{}, invalid{};
        std::atomic_uint64_t decisions{}, paths{};

        void fail() noexcept {
            active.store(false);
            ++invalid;
        }
        // Commutative digests include repeated paths. No file names or form
        // identifiers leave the process. Audit does not alter good() results.
        void record(std::string_view path, bool result) noexcept {
            std::uint64_t hash=14695981039346656037ULL;
            for (unsigned char c : path) hash=(hash ^ c)*1099511628211ULL;
            paths.fetch_add(hash, std::memory_order_relaxed);
            if (result) decisions.fetch_add(hash, std::memory_order_relaxed);
        }
        // The game's own direct call confirms the Address Library entry.
        Resolve resolver() {
            const auto open=REL::Relocation<std::uintptr_t>{REL::ID(71014)}.address();
            const auto target=REL::Relocation<std::uintptr_t>{REL::ID(69839)}.address();
            return callsResolver(reinterpret_cast<const std::uint8_t*>(open),target) ?
                reinterpret_cast<Resolve>(target) : nullptr;
        }
        Binary* onConstruct(Binary* out, const std::string& name) {
            if (!active.load() || reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=site.afterCtor)
                return construct(out,name);
            if (owner.busy()) {
                fail();
                return construct(out,name);
            }
            Owner<Binary>::Check check(owner);
            ++calls;
            if (name.size()>name.capacity() || name.capacity()<15 || name.size()>4096 ||
                !name.starts_with("meshes\\") || name.find('\0')!=std::string::npos) {
                ++other;
                return construct(out,name);
            }
            if (name.size()==7) {
                ++empty;
                return construct(out,name);
            }
            Stream resource;
            const auto error=resolve(name.c_str(),resource,false,nullptr);
            const bool found=error==0 && resource;
            if (!found) ++missing;
            if (audit || !found || !active.load()) {
                resource.reset();
                auto* original=construct(out,name);
                const bool good=original && original->good();
                if (good!=found) {
                    ++different;
                    fail();
                }
                record(name,good);
                return original;
            }

            // A real default-constructed CommonLib stream owns the reference.
            // Do not call DoOpen: the only observer is the verified good().
            std::construct_at(out);
            out->stream=std::move(resource);
            owner.stream=out;
            ++hits;
            record(name,true);
            return out;
        }
        void onDestroy(Binary* stream) {
            // Cleanup must survive the menu boundary and any fail-closed
            // transition. Never ask the game's dtor to close an unopened file.
            if (owner.release(stream)) {
                if (!site.closes(reinterpret_cast<std::uintptr_t>(_ReturnAddress()))) fail();
                ++released;
            }
            destroy(stream);
        }
    }

    void start() {
        if (!REL::Module::IsAE()) {
            SKSE::log::info("RDF_PROBE skipped=runtime");
            return;
        }
        const auto mod=GetModuleHandleW(L"RaceSwapper.dll");
        if (!mod || !GetModuleHandleW(L"PGLite.dll")) {
            SKSE::log::info("RDF_PROBE skipped=absent");
            return;
        }
        site=Image{PluginImage::mapped(mod)}.find();
        if (!site) {
            SKSE::log::info("RDF_PROBE skipped=no_unique_expression");
            return;
        }
        audit=settings().audit(Module::RaceModelProbe);
        resolve=resolver();
        void* targets[]{reinterpret_cast<void*>(site.dtor),reinterpret_cast<void*>(site.ctor)};
        if (!resolve || SuiteMinHook::initialize()!=MH_OK ||
            MH_CreateHook(targets[0],reinterpret_cast<void*>(&onDestroy),reinterpret_cast<void**>(&destroy))!=MH_OK ||
            MH_CreateHook(targets[1],reinterpret_cast<void*>(&onConstruct),reinterpret_cast<void**>(&construct))!=MH_OK ||
            SuiteMinHook::enableTargets(targets)!=MH_OK) {
            SKSE::log::warn("RDF_PROBE skipped=hook");
            return;
        }
        active.store(true);
        SKSE::log::info("RDF_PROBE installed=1 audit={}",audit);
    }

    void finish() {
        // Leave the two *private* entry points forwarding after startup so
        // a concurrent destructor can always release an outstanding reference.
        active.store(false);
        if (!site || finished.exchange(true)) return;
        SKSE::log::info("RDF_RESULT calls={} hits={} released={} missing={} empty={} other={} different={} invalid={} paths={:016x} decisions={:016x}",
            calls.load(),hits.load(),released.load(),missing.load(),empty.load(),other.load(),
            different.load(),invalid.load(),paths.load(),decisions.load());
    }
}
