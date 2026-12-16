#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "Completion.h"
#include "Install.h"
#include <intrin.h>

namespace startup::suite::FclCompletion {
    namespace {
        std::uintptr_t image{};
        std::int64_t* (*clockNow)(std::int64_t*){};
        std::array<void*,1> target{};
        Completion stats;
        std::atomic_bool installed{};

        std::int64_t* sample(std::int64_t* value) {
            const auto site=reinterpret_cast<std::uintptr_t>(_ReturnAddress())-image;
            auto* result=clockNow(value);
            if (!installed.load(std::memory_order_acquire) || result!=value || (site!=0x2e04f && site!=0x2e069 && site!=0x332e5)) return result;
            const auto id=*reinterpret_cast<const DWORD*>(image+0xba848);
            const auto stopped=*reinterpret_cast<const volatile unsigned char*>(image+0xba96e)==0;
            const auto cleared=site==0x332e5 && !id && !*reinterpret_cast<const HANDLE*>(image+0xba840);
            std::array<std::uint8_t,7> code;
            std::memcpy(code.data(),reinterpret_cast<void*>(image+0x2e052),code.size());
            stats.sample(site,*value,id==GetCurrentThreadId(),stopped,cleared,code);
            return result;
        }
    }
    void start() {
        image=modules::confirmed(L"FasterCellLookup.dll",
            "D254A8040307E7EB54AA27496578C765CE26075042F65169281E629827F1EEFD",0x2db70,0x2e177-0x2db70,
            "E6473D2FB035237D55798E372ABED46FD7B51A40268C373E4B503E86D87DB836");
        auto same=[](std::size_t first,std::size_t end,std::string_view hash) {
            return modules::sha256(StartupShaders::View{reinterpret_cast<const StartupShaders::Byte*>(image+first),end-first})==hash;
        };
        auto verify=[&] {
            return image &&
                same(0x32a60,0x335ee,"C4912F2B3C1E17BA65B16F8456011D5824F82282A38014F8B2AD4A9BD52117D3") &&
                same(0x1b920,0x1b9fa,"82C59603E93B7778B9EEBF7BCA5746F10F9934D58570A3D5E25129B7AB5DFAE8");
        };
        if (!verify()) {
            SKSE::log::info("FCL_COMPLETION skipped=absent_or_unsupported");
            return;
        }
        target[0]=reinterpret_cast<void*>(image+0x1b920);
        const auto init=SuiteMinHook::initialize();
        if (init!=MH_OK) SKSE::log::warn("FCL_INSTALL stage=init status={}",int(init));
        if (init==MH_OK) installClock(target, installed, [] {
            return MH_CreateHook(target[0],reinterpret_cast<void*>(sample),reinterpret_cast<void**>(&clockNow));
        }, [&] {
            return verify() && same(0x2db70,0x2e177,"E6473D2FB035237D55798E372ABED46FD7B51A40268C373E4B503E86D87DB836");
        }, [](int pass,const HookAttempt& trace,MH_STATUS status) {
            SKSE::log::info("FCL_INSTALL attempt={} stage={} status={} rollback={} snapshotError={}",
                pass,trace.stage,int(status),int(trace.rollback),trace.snapshotError);
        });
        SKSE::log::info("FCL_COMPLETION installed={} audit={}",int(installed.load()),int(settings().audit(Module::FclCompletion)));
    }
    void finish() {
        if (!installed.exchange(false)) return;
        const auto status=SuiteMinHook::disableTargets(target);
        SKSE::log::info("FCL_DONE skipped={} polls={} joined={} disable={}",
            stats.skipped.load(),stats.polls.load(),stats.joined.load(),int(status));
    }
}
