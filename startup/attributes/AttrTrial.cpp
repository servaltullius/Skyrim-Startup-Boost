// AE 1.6.1170 only. The control doesn't install an import hook.
#include "PCH.h"
#include "AttrTrial.h"
#include "../walkcache/WalkAudit.h"
#include "../combo/MatchModule.h"
#include "../suite/SuiteModules.h"
#include <intrin.h>

namespace startup::suite::AttrTrial {
    namespace {
        Trial trial;
        std::uintptr_t base{};
        bool installed{};

        // Sample consecutive requests in audit only. Retain game return RVAs, never module paths.
        struct Sample {
            Count sequence{};
            bool candidate{};
            std::array<unsigned,7> frames{};
        };
        std::array<Sample,768> samples{};
        std::size_t used{};
        void sample(Count sequence, bool candidate) noexcept {
            if (used == samples.size()) return;
            auto& s = samples[used++];
            s.sequence = sequence;
            s.candidate = candidate;
            void* stack[24]{};
            const auto n = CaptureStackBackTrace(0,24,stack,nullptr);
            std::size_t count{};
            for (unsigned i=0;i<n && count<s.frames.size();++i) {
                const auto rva = reinterpret_cast<std::uintptr_t>(stack[i])-base;
                if (rva < 0x1740000) s.frames[count++] = static_cast<unsigned>(rva);
            }
        }

        BOOL WINAPI query(LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress()) != base+0xD171D6)
                return GetFileAttributesExA(path,level,out);
            // ID 70164 pushes rbx, reserves 0x50 and calls the IAT (8-byte return slot).
            const auto caller = static_cast<const std::uintptr_t*>(_AddressOfReturnAddress())[0x60/8]-base;
            return trial.query(path,level,out,caller,GetFileAttributesExA,GetFileAttributesA,sample);
        }
        walk_study::Import hook{"GetFileAttributesExA",reinterpret_cast<void*>(query)};

        bool install(bool audit) {
            using namespace startup::modules;
            base = REL::Module::get().base();
            const auto bytes = reinterpret_cast<const Byte*>(base);
            if (REL::ID(70164).address()!=base+0xD171C0 || REL::ID(69981).address()!=base+0xD0F8E0 ||
                sha256({bytes+0xD171C0,0x49})!="59338302AA36AFA3B7E8D5E86BE4AE893C288BA259725DE9003F618598F09865" ||
                sha256({bytes+0xD0F97D,0x1D})!="9217F74988D0D7DE4090D9683A387C471DF4C42D6F26D07766B6CF6FA0A14E72") return false;
            hook.slot = SKSE::GetIATPtr<void*>(reinterpret_cast<REX::W32::HMODULE>(base),"KERNEL32.dll",hook.name);
            hook.original = reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"),hook.name));
            if (reinterpret_cast<std::uintptr_t>(hook.slot)!=base+0x174F388 ||
                !hook.original || *hook.slot!=hook.original) return false;
            wchar_t root[MAX_PATH];
            const auto n = GetModuleFileNameW(nullptr,root,MAX_PATH);
            if (!n || n>=MAX_PATH) return false;
            auto last = std::wcsrchr(root,L'\\');
            if (!last) return false;
            *last = 0;
            if (!trial.start(root,audit)) return false;
            if (hook.change(true)) return true;
            trial.close();
            return false;
        }
        auto us(Clock::duration d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); }
    }

    void start() {
        const bool audit = settings().audit(Module::AttrTrial);
        installed = install(audit);
        SKSE::log::info("ATTR_START study=17 installed={} audit={} owner={}",int(installed),int(audit),trial.owner);
    }

    void finish() {
        if (!settings().allows(Module::AttrTrial)) return;
        auto& t = trial;
        const bool active = t.active.exchange(false);
        const bool restored = !hook.attached || hook.change(false);
        t.close();
        SKSE::log::info("ATTR_DONE active={} restored={} calls={} native={} file={} directory={} success={} other={} "
            "eligible={} checked={} skipped={} different={} changed={} expired={} foreign={} rejected={} cwd={} "
            "sync={} async={} size={} unknown={} total_us={} api_us={} repeat_us={} probe_us={} sample_us={}",
            int(active),int(restored),t.calls,t.native,t.file,t.directory,t.success,t.other,t.eligible,t.checked,t.skipped,
            t.different,t.probeChanged,t.expired,t.foreign.load(),t.rejected,t.cwd,t.sync,t.async,t.size,t.unknown,
            us(t.total),us(t.api),us(t.repeat),us(t.probe),us(t.sampleCost));
        if (!t.audit) return;
        SKSE::log::info("ATTR_PATH relative={} absolute={} parent={} ini={} json={} nif={} xml={} txt={} misc={} samples={}",
            t.relative,t.absolute,t.sameParent,t.ini,t.json,t.nif,t.xml,t.txt,t.misc,used);
        for (std::size_t i=0;i<used;++i) {
            const auto& s = samples[i];
            const auto& a = s.frames;
            SKSE::log::info("ATTR_STACK seq={} candidate={} a={} b={} c={} d={} e={} f={} g={}",
                s.sequence,int(s.candidate),a[0],a[1],a[2],a[3],a[4],a[5],a[6]);
        }
    }
}
