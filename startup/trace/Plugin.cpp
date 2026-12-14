#include "PCH.h"
#include <chrono>
#include <deque>
#include <map>
#include <mutex>
#include <sstream>
#include <unordered_map>
#if defined(TRACE_BREAKDOWN)
#include <shared_mutex>
#include <RE/L/LooseFileStream.h>
#include <RE/C/CompressedArchiveStream.h>
#include <Windows.h>
#include "LookupProfile.h"
#endif

namespace
{
    constexpr char name[] = "SkyrimLoadTrace";
    constexpr REL::Version version{ 0, 1, 0, 0 };
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
    using Clock = std::chrono::steady_clock;
    using Ns = std::chrono::nanoseconds;
    using Stamp = std::int64_t;

    Clock::time_point origin;
    Stamp epoch;
    std::atomic_bool enabled{};
    std::atomic_uint failures{};
    std::uint32_t watched{};
    thread_local bool nested{};
    constexpr Stamp span = 10'000'000;  // 10 ms. Never split a single engine call.

    Stamp now() { return std::chrono::duration_cast<Ns>(Clock::now() - origin).count(); }
    Stamp unixNs()
    {
        return std::chrono::duration_cast<Ns>(std::chrono::system_clock::now().time_since_epoch()).count();
    }

#if defined(TRACE_BREAKDOWN)
#include "Breakdown.inl"
#endif

    struct Bin
    {
        std::uint32_t file;
        const char* tag;
        unsigned method;
        Stamp first, last{}, sum{}, peak{};
        std::uint32_t calls{};
    };

    struct Stream
    {
        std::mutex gate;
        std::uint32_t tid = REX::W32::GetCurrentThreadId();
        std::map<std::string, std::uint32_t, std::less<>> files;
        decltype(files)::iterator recent = files.end();
        std::deque<Bin> bins;
        std::unordered_map<std::uint64_t, Bin*> latest;
#if defined(TRACE_WORLD_IDS)
        struct World { RE::FormID id; Stamp start; Stamp end; };
        std::vector<World> worlds;
#endif

        // Intern the filename while TESFile is valid. A pointer may be reused.
        std::uint32_t source(RE::TESFile* file)
        {
            if (!file) return 0;
            const auto value = file->GetFilename();
            if (value.empty()) return 0;
            if (recent == files.end() || recent->first != value) {
                recent = files.find(value);
                if (recent == files.end()) {
                    recent = files.emplace(value, static_cast<std::uint32_t>(files.size() + 1)).first;
                }
            }
            return recent->second;
        }

        void add(std::uint32_t file, const char* tag, unsigned method, Stamp first, Stamp last)
        {
            std::uint32_t code;
            std::memcpy(&code, tag, sizeof(code));
            auto& bin = latest[(std::uint64_t{code} << 32) | (std::uint64_t{file} << 2) | method];
            if (!bin || last - bin->first > span) {
                bin = &bins.emplace_back(Bin{ file, tag, method, first });
            }
            bin->last = last;
            bin->sum += last - first;
            bin->peak = std::max(bin->peak, last - first);
            ++bin->calls;
        }
    };

    std::mutex registry;
    std::deque<Stream> streams;

    Stream* attach()
    {
        std::lock_guard lock(registry);
        return &streams.emplace_back();
    }

    // The original function is called exactly once even if allocation fails.
    // Only the outermost measured call on each thread owns a timer.
    struct Timer
    {
        Stream* stream{};
        std::unique_lock<std::mutex> lock;
        std::uint32_t file{};
        const char* tag;
        unsigned method;
        Stamp first{};

        Timer(const char* type, unsigned index, RE::TESFile* mod) noexcept : tag(type), method(index)
        {
            nested = true;
            try {
                static thread_local auto* local = attach();
                lock = std::unique_lock(local->gate);
                if (enabled.load()) {
                    file = local->source(mod);
                    stream = local;
                    first = now();
                }
            } catch (...) { ++failures; }
        }
        ~Timer()
        {
            try {
                if (stream) stream->add(file, tag, method, first, now());
            } catch (...) { ++failures; }
            nested = false;
        }
    };

    // CommonLibSSE-NG TESForm.h, AE 1.6.1170 only. The primary base chain
    // must start with TESForm. Never use this list for VR or secondary bases.
    template <class T>
    struct Form
    {
        static inline const char* tag;
        static inline bool (*load[3])(T*, RE::TESFile*);
        static inline void (*init)(T*);

        template <unsigned I>
        static bool read(T* self, RE::TESFile* file)
        {
#if defined(TRACE_CELLS)
            if (Breakdown::inCell) {
                Breakdown::Descendant detail(T::FORMTYPE, tag, false);
                return load[I](self, file);
            }
#endif
#if defined(TRACE_BREAKDOWN)
            if (Breakdown::current) {
                Breakdown::ChildScope child(T::FORMTYPE, tag, false, self);
                return load[I](self, file);
            }
            if (enabled.load(std::memory_order_relaxed)) Breakdown::beginRecord();
#endif
            if (!enabled.load(std::memory_order_relaxed) || nested) return load[I](self, file);
            Timer sample(tag, I, file);
            return load[I](self, file);
        }
        static void resolve(T* self)
        {
#if defined(TRACE_CELLS)
            if (Breakdown::inCell) {
                Breakdown::Descendant detail(T::FORMTYPE, tag, true);
                return init(self);
            }
#endif
#if defined(TRACE_BREAKDOWN)
            if (Breakdown::current) {
                Breakdown::ChildScope child(T::FORMTYPE, tag, true, self);
                return init(self);
            }
            if (enabled.load(std::memory_order_relaxed)) Breakdown::beginRecord();
#endif
            if (!enabled.load(std::memory_order_relaxed) || nested) return init(self);
            // InitItemImpl receives no TESFile. Do not infer an owner from FormID.
            Timer sample(tag, 3, nullptr);
#if defined(TRACE_WORLD_IDS)
            if constexpr (std::is_same_v<T, RE::TESWorldSpace>) {
                // Read the runtime identity before calling the engine. Never
                // retain the form or assume its defining plugin owns this cost.
                const auto id = self->GetFormID();
#if defined(TRACE_BREAKDOWN)
                Breakdown::world(self, init);
#else
                init(self);
#endif
                if (sample.stream) {
                    try {
                        sample.stream->worlds.push_back({id, sample.first, now()});
                    } catch (...) { ++failures; }
                }
                return;
            }
#endif
            init(self);
        }
    };

    template <class T>
    void watch(const char (&tag)[5])
    {
        static_assert(std::is_base_of_v<RE::TESForm, T>);
        using F = Form<T>;
        F::tag = tag;
        REL::Relocation<std::uintptr_t> table{ T::VTABLE[0] };
        using Read = bool (*)(T*, RE::TESFile*);
        F::load[0] = reinterpret_cast<Read>(table.write_vfunc(0x06, F::template read<0>));
        F::load[1] = reinterpret_cast<Read>(table.write_vfunc(0x07, F::template read<1>));
        F::load[2] = reinterpret_cast<Read>(table.write_vfunc(0x08, F::template read<2>));
        F::init = reinterpret_cast<decltype(F::init)>(table.write_vfunc(0x13, F::resolve));
        ++watched;
    }

    void start()
    {
        if (watched) return;
        // Class signatures, not raw record headers. BGSMovableStatic is excluded
        // because TESObjectSTAT is its third base.
        watch<RE::BGSKeyword>("KYWD");
        watch<RE::BGSLocationRefType>("LCRT");
        watch<RE::BGSAction>("AACT");
        watch<RE::BGSTextureSet>("TXST");
        watch<RE::BGSMenuIcon>("MICN");
        watch<RE::TESGlobal>("GLOB");
        watch<RE::TESClass>("CLAS");
        watch<RE::TESFaction>("FACT");
        watch<RE::BGSHeadPart>("HDPT");
        watch<RE::TESEyes>("EYES");
        watch<RE::TESRace>("RACE");
        watch<RE::TESSound>("SOUN");
        watch<RE::BGSAcousticSpace>("ASPC");
        watch<RE::EffectSetting>("MGEF");
        watch<RE::Script>("SCPT");
        watch<RE::TESLandTexture>("LTEX");
        watch<RE::EnchantmentItem>("ENCH");
        watch<RE::SpellItem>("SPEL");
        watch<RE::ScrollItem>("SCRL");
        watch<RE::TESObjectACTI>("ACTI");
        watch<RE::BGSTalkingActivator>("TACT");
        watch<RE::TESObjectARMO>("ARMO");
        watch<RE::TESObjectBOOK>("BOOK");
        watch<RE::TESObjectCONT>("CONT");
        watch<RE::TESObjectDOOR>("DOOR");
        watch<RE::IngredientItem>("INGR");
        watch<RE::TESObjectLIGH>("LIGH");
        watch<RE::TESObjectMISC>("MISC");
        watch<RE::BGSApparatus>("APPA");
        watch<RE::TESObjectSTAT>("STAT");
        watch<RE::BGSStaticCollection>("SCOL");
        watch<RE::TESGrass>("GRAS");
        watch<RE::TESObjectTREE>("TREE");
        watch<RE::TESFlora>("FLOR");
        watch<RE::TESFurniture>("FURN");
        watch<RE::TESObjectWEAP>("WEAP");
        watch<RE::TESAmmo>("AMMO");
        watch<RE::TESNPC>("NPC_");
        watch<RE::TESLevCharacter>("LVLN");
        watch<RE::TESKey>("KEYM");
        watch<RE::AlchemyItem>("ALCH");
        watch<RE::BGSIdleMarker>("IDLM");
        watch<RE::BGSNote>("NOTE");
        watch<RE::BGSConstructibleObject>("COBJ");
        watch<RE::BGSProjectile>("PROJ");
        watch<RE::BGSHazard>("HAZD");
        watch<RE::TESSoulGem>("SLGM");
        watch<RE::TESLevItem>("LVLI");
        watch<RE::TESWeather>("WTHR");
        watch<RE::TESClimate>("CLMT");
        watch<RE::BGSShaderParticleGeometryData>("SPGD");
        watch<RE::BGSReferenceEffect>("RFCT");
        watch<RE::TESRegion>("REGN");
        watch<RE::NavMeshInfoMap>("NAVI");
        watch<RE::TESObjectCELL>("CELL");
        watch<RE::TESObjectREFR>("REFR");
        watch<RE::Character>("ACHR");
        watch<RE::TESWorldSpace>("WRLD");
        watch<RE::TESObjectLAND>("LAND");
        watch<RE::NavMesh>("NAVM");
        watch<RE::TESTopic>("DIAL");
        watch<RE::TESTopicInfo>("INFO");
        watch<RE::TESQuest>("QUST");
        watch<RE::TESIdleForm>("IDLE");
        watch<RE::TESPackage>("PACK");
        watch<RE::TESCombatStyle>("CSTY");
        watch<RE::TESLoadScreen>("LSCR");
        watch<RE::TESLevSpell>("LVSP");
        watch<RE::TESObjectANIO>("ANIO");
        watch<RE::TESWaterForm>("WATR");
        watch<RE::TESEffectShader>("EFSH");
        watch<RE::BGSExplosion>("EXPL");
        watch<RE::BGSDebris>("DEBR");
        watch<RE::TESImageSpace>("IMGS");
        watch<RE::TESImageSpaceModifier>("IMAD");
        watch<RE::BGSListForm>("FLST");
        watch<RE::BGSPerk>("PERK");
        watch<RE::BGSBodyPartData>("BPTD");
        watch<RE::BGSAddonNode>("ADDN");
        watch<RE::ActorValueInfo>("AVIF");
        watch<RE::BGSCameraShot>("CAMS");
        watch<RE::BGSCameraPath>("CPTH");
        watch<RE::BGSVoiceType>("VTYP");
        watch<RE::BGSMaterialType>("MATT");
        watch<RE::BGSImpactData>("IPCT");
        watch<RE::BGSImpactDataSet>("IPDS");
        watch<RE::TESObjectARMA>("ARMA");
        watch<RE::BGSEncounterZone>("ECZN");
        watch<RE::BGSLocation>("LCTN");
        watch<RE::BGSMessage>("MESG");
        watch<RE::BGSRagdoll>("RGDL");
        watch<RE::BGSDefaultObjectManager>("DOBJ");
        watch<RE::BGSLightingTemplate>("LGTM");
        watch<RE::BGSMusicType>("MUSC");
        watch<RE::BGSFootstep>("FSTP");
        watch<RE::BGSFootstepSet>("FSTS");
        watch<RE::BGSStoryManagerBranchNode>("SMBN");
        watch<RE::BGSStoryManagerQuestNode>("SMQN");
        watch<RE::BGSStoryManagerEventNode>("SMEN");
        watch<RE::BGSDialogueBranch>("DLBR");
        watch<RE::BGSMusicTrackFormWrapper>("MUST");
        watch<RE::TESWordOfPower>("WOOP");
        watch<RE::TESShout>("SHOU");
        watch<RE::BGSEquipSlot>("EQUP");
        watch<RE::BGSRelationship>("RELA");
        watch<RE::BGSScene>("SCEN");
        watch<RE::BGSAssociationType>("ASTP");
        watch<RE::BGSOutfit>("OTFT");
        watch<RE::BGSArtObject>("ARTO");
        watch<RE::BGSMaterialObject>("MATO");
        watch<RE::BGSMovementType>("MOVT");
        watch<RE::BGSSoundDescriptorForm>("SNDR");
        watch<RE::BGSDualCastData>("DUAL");
        watch<RE::BGSSoundCategory>("SNCT");
        watch<RE::BGSSoundOutput>("SOPM");
        watch<RE::BGSCollisionLayer>("COLL");
        watch<RE::BGSColorForm>("CLFM");
        watch<RE::BGSReverbParameters>("REVB");
        watch<RE::BGSLensFlare>("LENS");
        watch<RE::BGSVolumetricLighting>("VOLI");
#if defined(TRACE_BREAKDOWN)
        Breakdown::install();
#endif
        epoch = unixNs();
        origin = Clock::now();
#if defined(TRACE_BREAKDOWN)
        Breakdown::begin();
#endif
        enabled.store(true);
        SKSE::log::info("InputLoaded, tracing {} form classes", watched);
    }

    void finish()
    {
        if (!enabled.exchange(false)) return;
        const auto end = now();
        const auto stop = unixNs();
#if defined(TRACE_BREAKDOWN)
        Breakdown::dump();
#endif
        std::ostringstream out;
        std::size_t rows = 0;
        {
            std::lock_guard guard(registry);
            for (auto& stream : streams) {
                std::unique_lock lock(stream.gate, std::try_to_lock);
                if (!lock) {
                    ++failures;
                    continue;
                }
                out << "T\t" << stream.tid << '\n';
#if defined(TRACE_WORLD_IDS)
                for (const auto& w : stream.worlds) {
                    out << "W\t" << w.id << '\t' << w.start << '\t' << w.end << '\n';
                }
#endif
                for (const auto& [file, id] : stream.files) {
                    // Preserve non-ASCII filenames without assuming a code page.
                    out << "F\t" << id << '\t';
                    constexpr char hex[] = "0123456789abcdef";
                    for (unsigned char c : file) out << hex[c >> 4] << hex[c & 15];
                    out << '\n';
                }
                for (const auto& b : stream.bins) {
                    out << "B\t" << b.file << '\t' << b.tag << '\t' << b.method << '\t'
                        << b.first << '\t' << b.last << '\t' << b.calls << '\t'
                        << b.sum << '\t' << b.peak << '\n';
                    ++rows;
                }
            }
        }
        SKSE::log::info("TRACE1\t{}\t{}\t{}\t{}\t{}\t{}\n{}END\t{}",
            epoch, end, stop, watched, span, failures.load(), std::move(out).str(), rows);
        SKSE::log::info("DataLoaded, wrote {} bins in {} us", rows, (now() - end) / 1000);
    }

    void onMessage(SKSE::MessagingInterface::Message* message)
    {
        if (message->type == SKSE::MessagingInterface::kInputLoaded) start();
        if (message->type == SKSE::MessagingInterface::kDataLoaded) finish();
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(name);
    data.PluginVersion(version);
    data.CompatibleVersions({ runtime });
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion() != runtime) return false;
    *info = { SKSE::PluginInfo::kVersion, name, version.pack() };
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion() != runtime) return false;
    SKSE::Init(skse, { .logName = name });
    const auto messages = SKSE::GetMessagingInterface();
    return messages && messages->RegisterListener(onMessage);
}
