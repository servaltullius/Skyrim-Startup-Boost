// Local startup experiment. Compare the ordered inputs, outputs and return
// values of INISettingCollection reads, without writing any setting values.
#include "PCH.h"
#include <array>
#include <chrono>
#include <sstream>
#include <Windows.h>
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif
#ifdef INI_FAST
#include "IniMiss.h"
#ifdef STARTUP_TRAIN_INI
#include "IniTraining.h"
#endif
#endif
#ifdef STARTUP_SUITE
#include "../scan/ScanSession.h"
#endif

namespace {
    constexpr char name[] = "SkyrimLoadTrace";
#ifdef STARTUP_SUITE
#ifdef STARTUP_TRAIN_INI
    constexpr REL::Version version{0, 3, 0, 0};
#else
    constexpr REL::Version version{0, 2, 0, 0};
#endif
#else
    constexpr REL::Version version{0, 1, 3, 0};
#endif
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
    using Ini = RE::INISettingCollection;
    using Setting = RE::Setting;
    using Clock = std::chrono::steady_clock;
    using Time = Clock::time_point;
    using U64 = std::uint64_t;

    constexpr U64 seed = 14695981039346656037ull;
#ifdef STARTUP_SUITE_MODULE
    bool audit{};
#else
    constexpr bool audit=true;
#endif
    void mix(U64& h, std::string_view bytes)
    {
        for (unsigned char c : bytes) h = (h ^ c) * 1099511628211ull;
        h = (h ^ 255) * 1099511628211ull;
    }
    U64 digest(Setting& s)
    {
        U64 h = seed;
        using T = Setting::Type;
        switch (s.GetType()) {
        case T::kString:
            if (s.data.s) mix(h, s.data.s);
            break;
        case T::kBool: case T::kCharacter: case T::kUnsignedCharacter:
            mix(h, {reinterpret_cast<const char*>(&s.data),1});
            break;
        case T::kUnknown: break;
        default:
            mix(h, {reinterpret_cast<const char*>(&s.data),4});
        }
        return h;
    }

    struct Bucket {
        char path[261]{};
        unsigned count{}, yes{}, changed{}, skipped{}, scoped{}, numeric{}, numericYes{}, numericChanged{};
        U64 hash{seed};
        Time start{}, stop{};
    };
    std::array<Bucket, 256> batches{};
    unsigned used{}, total{}, allCount{};
    std::atomic<DWORD> owner{};
    bool nested{};
    Ini* within{};
    bool (*readOne)(Ini*, Setting*);
    void (*readAll)(Ini*);
    constexpr std::size_t readOneSlot = 4;
    constexpr std::size_t readAllSlot = 9;

#ifdef STARTUP_UNIVERSAL
    bool matchesSEIniTable(std::uintptr_t table)
    {
        const auto& module = REL::Module::get();
#ifdef STARTUP_RUNTIME_170104
        if (module.version() == SKSE::RUNTIME_SSE_1_7_104) {
            const auto image = module.base();
            if (table != image + 0x17EE3A0) return false;
            const auto* slots = reinterpret_cast<const std::uintptr_t*>(table);
            return slots[readOneSlot] == image + 0xFD0E10 && slots[readAllSlot] == image + 0x1924C0;
        }
#endif
        if (module.version() != SKSE::RUNTIME_SSE_1_5_97) return true;

        // The SE INISettingCollection vtable (ID 230108) has these native
        // entries at the same slots used by CommonLib on AE.
        const auto base = module.base();
        if (table != base + 0x15310C8) return false;
        const auto* entries = reinterpret_cast<const std::uintptr_t*>(table);
        return entries[readOneSlot] == base + 0xD38310 &&
               entries[readAllSlot] == base + 0x14F700;
    }
#endif

    std::string_view file(const Ini& ini)
    {
        return {ini.subKey, strnlen(ini.subKey, sizeof(ini.subKey))};
    }
#ifdef INI_FAST
    // One scoped, immutable read per supported virtual Data INI. No global
    // Windows API changes, no write path, no cache shared between launches.
#ifdef STARTUP_TRAIN_INI
    struct Training {
        std::array<IniMiss::Observation,4096> items{};
        unsigned mode{}, profiles{}, extraFiles{}, learned{}, candidates{}, checked{}, used{}, different{};
        void start() noexcept {
#ifdef STARTUP_SUITE_MODULE
            const auto& cfg=startup::suite::settings();
            audit=cfg.audit(startup::suite::Module::IniCache);
            mode=cfg.extended ? (audit ? 1 : 2) : 0;
#else
            auto mark=[](const wchar_t* p){
                auto x=GetFileAttributesW(p);
                return x!=INVALID_FILE_ATTRIBUTES && !(x&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
            };
            auto a=mark(L"Data\\SKSE\\Plugins\\SkyrimStartupIni.audit");
            auto b=mark(L"Data\\SKSE\\Plugins\\SkyrimStartupIni.fast");
            if(a!=b)mode=a?1:2;
#endif
        }
        void print() const{
            SKSE::log::info("IniLearn1 pid={} mode={} profile={} expanded={} learned={} candidates={} checked={} used={} different={}",
                GetCurrentProcessId(),mode,profiles,extraFiles,learned,candidates,checked,used,different);
        }
    } trial;
#endif
    struct Snapshot {
        HANDLE handle{INVALID_HANDLE_VALUE};
#ifdef STARTUP_TRAIN_INI
        bool learning{},newFile{};
        std::array<char,16384> bytes{};
#else
        std::array<char,4096> bytes{};
#endif
        std::array<char,260> path{};
        std::string_view text{};
        std::size_t position{};
        bool valid{};
        explicit Snapshot(Ini* ini)
        {
#ifdef STARTUP_TRAIN_INI
            if (!ini) return;
            learning=trial.mode && IniMiss::trainingFile(file(*ini));
            if (!learning && !IniMiss::eligible(file(*ini))) return;
#else
            if (!ini || !IniMiss::eligible(file(*ini))) return;
#endif
            const auto src=file(*ini);
            std::copy(src.begin(),src.end(),path.begin());
            handle=CreateFileA(path.data(),GENERIC_READ,FILE_SHARE_READ,nullptr,
                               OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
            LARGE_INTEGER length{};
            DWORD got{};
            if (handle==INVALID_HANDLE_VALUE || GetFileType(handle)!=FILE_TYPE_DISK ||
                !GetFileSizeEx(handle,&length) || length.QuadPart<0 ||
                length.QuadPart>static_cast<LONGLONG>(bytes.size()) ||
                !ReadFile(handle,bytes.data(),static_cast<DWORD>(length.QuadPart),&got,nullptr) ||
                got!=length.QuadPart) return;
            text={bytes.data(),got};
#ifdef STARTUP_TRAIN_INI
            newFile=got>4096 || !IniMiss::ascii(text);
            if (newFile && (!trial.mode || !IniMiss::simpleNames(text)))return;
            if (learning)++trial.profiles;
            else if(newFile)++trial.extraFiles;
#else
            if (!IniMiss::ascii(text)) return;
#endif
            std::transform(bytes.begin(),bytes.begin()+got,bytes.begin(),IniMiss::lower);
            valid=true;
        }
        ~Snapshot() { if (handle!=INVALID_HANDLE_VALUE) CloseHandle(handle); }
        Snapshot(const Snapshot&)=delete;
    };
    Snapshot* current{};
    std::array<IniMiss::Observation,4096> observed{};
    bool filter(Ini* ini, Setting* s, Bucket& batch)
    {
        if (within!=ini || !current || !current->valid || file(*ini)!=current->path.data() ||
            current->position>=observed.size()) return readOne(ini,s);
        auto& known=observed[current->position++];
        const std::string_view key=s->GetName();
        if (!IniMiss::absent(current->text,key)) return readOne(ini,s);
        const auto bits=[s] {
            std::uint32_t result{};
            std::memcpy(&result,&s->data,s->GetType()==Setting::Type::kBool ? 1 : 4);
            return result;
        };
        const auto before=bits();
#ifdef STARTUP_TRAIN_INI
        // Preserve the original decisions as an independent control. Only the
        // additional observations are candidates for the experiment.
        if (trial.mode) {
            auto& model=trial.items[current->position-1];
            if(!current->learning && !current->newFile && known.reuse(s,key,before)) {
                ++batch.skipped;
                return known.answer;
            }
            const bool predict=!current->learning && !trial.different && model.reuse(s,key,before);
            if(predict) {
                ++trial.candidates;
                if(trial.mode==2){
                    ++trial.used;
                    ++batch.skipped;
                    model.learn(s,key,before,before,model.answer,allCount);
                    if(!current->newFile)known.learn(s,key,before,before,model.answer,allCount);
                    return model.answer;
                }
            }
            const bool actual=readOne(ini,s);
            const auto after=bits();
            if(predict){
                ++trial.checked;
                if(actual!=model.answer || !model.same(s,s->GetName(),after))++trial.different;
            }
            if(current->learning) {
                if(before==after) {
                    model.learn(s,s->GetName(),before,after,actual,allCount);
                    ++trial.learned;
                }
            }else{
                model.learn(s,s->GetName(),before,after,actual,allCount);
                if(!current->newFile)known.learn(s,s->GetName(),before,after,actual,allCount);
            }
            return actual;
        }
#endif
        if (known.reuse(s,key,before)) {
            ++batch.skipped;
            return known.answer;
        }
        const bool answer=readOne(ini,s);
        known.learn(s,s->GetName(),before,bits(),answer,allCount);
        return answer;
    }
#endif
    void all(Ini* ini)
    {
        if (GetCurrentThreadId()!=owner.load(std::memory_order_relaxed)) return readAll(ini);
        ++allCount;
        const auto old = std::exchange(within, ini);
#ifdef INI_FAST
        Snapshot shot(ini);
        auto* previous=std::exchange(current,old ? nullptr : &shot);
#endif
        readAll(ini);
#ifdef INI_FAST
        current=previous;
#endif
        within = old;
    }
    bool one(Ini* ini, Setting* setting)
    {
        if (GetCurrentThreadId()!=owner.load(std::memory_order_relaxed) || nested || !ini || !setting)
            return readOne(ini,setting);
        const auto path=file(*ini);
        if (used==0 || path!=batches[used-1].path) {
            if (used==batches.size()) return readOne(ini,setting);
            auto& next=batches[used++];
            std::copy(path.begin(),path.end(),next.path);
            next.start=Clock::now();
        }
        auto& b=batches[used-1];
        nested=true;
        U64 before{};
        if (audit) {
            before=digest(*setting);
            mix(b.hash,setting->GetName());
        }
        const bool number=setting->GetType()!=Setting::Type::kUnknown &&
                          setting->GetType()!=Setting::Type::kString;
#ifdef INI_FAST
        const bool result=number ? filter(ini,setting,b) : readOne(ini,setting);
#else
        const bool result=readOne(ini,setting);
#endif
        if (audit) {
            const U64 after=digest(*setting);
            mix(b.hash,setting->GetName());
            mix(b.hash,{reinterpret_cast<const char*>(&before),sizeof(before)});
            mix(b.hash,{reinterpret_cast<const char*>(&after),sizeof(after)});
            mix(b.hash,result?"1":"0");
            b.changed+=before!=after;
            b.numericChanged+=number && before!=after;
        }
        b.yes+=result;
        b.scoped+=within==ini;
        b.numeric+=number;
        b.numericYes+=number && result;
        ++b.count;
        ++total;
        b.stop=Clock::now();
        nested=false;
        return result;
    }
    void dump()
    {
#ifdef STARTUP_TRAIN_INI
        trial.print();
#endif
        std::ostringstream out;
        for (unsigned i=0;i<used;++i) {
            const auto& b=batches[i];
            std::string_view path(b.path);
            const auto slash=path.find_last_of("/\\");
            auto leaf=path.substr(slash+1);
            if (leaf.find_first_of("\r\t\n")!=leaf.npos) leaf="<other>";
            out << "FILE\t" << leaf << '\t' << (path.size()-leaf.size()) << '\t'
                << b.count << '\t' << b.yes << '\t' << b.changed << '\t' << b.scoped
                << '\t' << b.numeric << '\t' << b.numericYes << '\t' << b.numericChanged
                << '\t' << b.skipped << '\t' << b.hash << '\t'
                << std::chrono::duration_cast<std::chrono::microseconds>(b.stop-b.start).count() << '\n';
        }
        SKSE::log::info("INI1\t{}\t{}\t{}\n{}ENDINI\t{}",GetCurrentProcessId(),used,allCount,
                        std::move(out).str(),total);
    }
    void onMessage(SKSE::MessagingInterface::Message* message)
    {
        if (!message) return;
#ifdef STARTUP_SUITE
        StartupScan::onMessage(message);
#endif
        using Bus=SKSE::MessagingInterface;
        static bool started{};
        if (message->type==Bus::kPostPostLoad && !started) {
            started=true;
            REL::Relocation<std::uintptr_t> table{Ini::VTABLE[0]};
#ifdef STARTUP_UNIVERSAL
            if (!matchesSEIniTable(table.address())) {
                SKSE::log::warn("IniCache idle: unexpected setting collection vtable or read function");
                return;
            }
#endif
#ifdef STARTUP_TRAIN_INI
            trial.start();
#endif
            readAll=reinterpret_cast<decltype(readAll)>(table.write_vfunc(readAllSlot,all));
            readOne=reinterpret_cast<decltype(readOne)>(table.write_vfunc(readOneSlot,one));
            owner.store(GetCurrentThreadId());
        } else if (message->type==Bus::kInputLoaded && owner.exchange(0)) {
            try { dump(); } catch (...) { SKSE::log::error("INI report failed"); }
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::IniCache {
    void onPostPostLoad(Message* m) { onMessage(m); }
    void onInputLoaded(Message* m) { onMessage(m); }
}
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(name);
    data.PluginVersion(version);
    data.CompatibleVersions({runtime});
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info = {SKSE::PluginInfo::kVersion, name, version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* messages=SKSE::GetMessagingInterface();
    return messages && messages->RegisterListener(onMessage);
}
#endif
