// AE 1.6.1170 only. No additional trampoline or permanent file-system hook.
#include "PCH.h"
#include "RootTrial.h"
#include "WalkAudit.h"
#include "../combo/MatchModule.h"
#include "../suite/SuiteModules.h"
#include <intrin.h>

namespace startup::suite::RootTrial {
    namespace {
        Trial trial;
        std::uintptr_t base{};
        bool installed{};
        std::atomic_bool reached{}, aborted{};
        std::atomic<DWORD> loader{};

        HANDLE WINAPI first(LPCSTR path, LPWIN32_FIND_DATAA out) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress()) != base+0x1C6DB7)
                return FindFirstFileA(path,out);
            return trial.find(path,out,FindFirstFileA);
        }
        walk_study::Import search{"FindFirstFileA",reinterpret_cast<void*>(first)};

        bool install() {
            using namespace startup::modules;
            base = REL::Module::get().base();
            auto bytes = reinterpret_cast<const Byte*>(base);
            if (REL::ID(13958).address() != base+0x1C6D40 ||
                sha256({bytes+0x1C6D40,0xD9}) != "400582928BDEF3024517ABFEA865A199A0D69C60C287F52CD80788E0C8D9EAA0" ||
                sha256({bytes+0x1B984F,13}) != "64DD3BD9F52AFEA90989A6A569B87428E47FB6E300ABDBE3AAA05E804A5E9E95")
                return false;
            search.slot = SKSE::GetIATPtr<void*>(reinterpret_cast<REX::W32::HMODULE>(base),"KERNEL32.dll",search.name);
            search.original = reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"),search.name));
            if (reinterpret_cast<std::uintptr_t>(search.slot) != base+0x174F2B8 ||
                !search.original || *search.slot != search.original) return false;
            wchar_t path[MAX_PATH];
            const auto n = GetModuleFileNameW(nullptr,path,MAX_PATH);
            if (!n || n >= MAX_PATH) return false;
            auto last = std::wcsrchr(path,L'\\');
            if (!last) return false;
            *last = 0;
            if (!trial.start(path,settings().allows(Module::RootTrial),settings().audit(Module::RootTrial))) return false;
            if (search.change(true)) return true;
            trial.stop();
            return false;
        }
        auto us(Clock::duration d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); }
    }

    void start() {
        installed = install();
        SKSE::log::info("ROOT_START study=1.2.0.16 installed={} enabled={} audit={}",int(installed),int(trial.enabled),int(trial.audit));
    }
    void source() noexcept {
        aborted = !trial.active.exchange(false);
        loader = GetCurrentThreadId();
        reached = true;
    }
    void finish() {
        const bool closed = trial.close();
        const bool restored = !search.attached || search.change(false);
        auto& s = trial;
        SKSE::log::info("ROOT_DONE reached={} aborted={} closed={} restored={} owner={} loader={} calls={} native={} "
            "misses={} eligible={} checked={} skipped={} different={} changes={} rejected={} cwd={} digest={} "
            "span_us={} total_us={} api_us={} repeat_us={} probe_us={}",
            int(reached.load()),int(aborted.load()),int(closed),int(restored),s.owner,loader.load(),s.calls,s.native,
            s.misses,s.eligible,s.checked,s.skipped,s.different,s.changes,s.rejected,s.cwdDrift,s.digest,
            us(s.last-s.first),us(s.total),us(s.api),us(s.repeatApi),us(s.probes));
    }
}
