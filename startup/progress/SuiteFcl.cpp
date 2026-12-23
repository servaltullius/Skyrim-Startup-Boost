#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "Completion.h"
#include "Install.h"
#include <intrin.h>

namespace startup::suite::FclCompletion {
    namespace {
        // One exact build of the plugin. The progress thread's window function has
        // the same instructions in all three. Offsets are from the image.
        struct Span { DWORD at,size; std::string_view hash; };
        struct Build { std::string_view file; Span wait,worker,clock; DWORD joined,thread,running; };
        constexpr DWORD delayRead=0x4df,pollRead=0x4f9,delayAdd=0x4e2;
        constexpr Build builds[]{
            {"D254A8040307E7EB54AA27496578C765CE26075042F65169281E629827F1EEFD",  // 1.7.2
             {0x2db70,0x607,"E6473D2FB035237D55798E372ABED46FD7B51A40268C373E4B503E86D87DB836"},
             {0x32a60,0xb8e,"C4912F2B3C1E17BA65B16F8456011D5824F82282A38014F8B2AD4A9BD52117D3"},
             {0x1b920,0xda,"82C59603E93B7778B9EEBF7BCA5746F10F9934D58570A3D5E25129B7AB5DFAE8"},
             0x332e5,0xba840,0xba96e},
            {"3D690096103486C4F527EB0CADC6EA088EE7FD7F844B2360A140641A02E6E171",  // 1.7.1
             {0x2d110,0x607,"BF5AC56412A0C8970BEB40CBC7DBEBEA8A88B2870416CF59836344964671C2FC"},
             {0x311d0,0xa1b,"9DF143D8C8E4230C3D1F37F1AF1BCBFC129915134ED4B2DECE7762FF54A7186C"},
             {0x2870,0xda,"B5EE79834126F0DADA86924E47E558B6B5115763909E3880D997F5F62BBED08B"},
             0x319ad,0xb3690,0xb37ce},
            {"AC916AF98A9D87BDB9694F7D52C29201804E4F4E1EF9E5388186A86F98F1BE6A",  // 1.6
             {0x23740,0x607,"39EBFA9CB837814309C5E6F52B42F20E9366E495A0DCD040F48000BA6FB750E5"},
             {0x29a20,0x942,"8BED7E86DD10941C3AB9BED3316AB947DC077973590AA068FDB84655D4D78949"},
             {0x2aa0,0xda,"210F62851B8319895163F536DB445C235202A9289B75796F4A0BA64C0F85BECD"},
             0x2a1dd,0xa2770,0xa2829}
        };
        const Build* build{};
        std::uintptr_t image{};
        std::int64_t* (*clockNow)(std::int64_t*){};
        std::array<void*,1> target{};
        Completion stats;
        std::atomic_bool installed{};

        std::int64_t* sample(std::int64_t* value) {
            const auto site=reinterpret_cast<std::uintptr_t>(_ReturnAddress())-image;
            auto* result=clockNow(value);
            const auto read=site==build->wait.at+delayRead ? Read::delay : site==build->wait.at+pollRead ? Read::poll :
                            site==build->joined ? Read::joined : Read::other;
            if (!installed.load(std::memory_order_acquire) || result!=value || read==Read::other) return result;
            // std::thread keeps its handle and then its ID.
            const auto id=*reinterpret_cast<const DWORD*>(image+build->thread+sizeof(HANDLE));
            const auto stopped=*reinterpret_cast<const volatile unsigned char*>(image+build->running)==0;
            const auto cleared=read==Read::joined && !id && !*reinterpret_cast<const HANDLE*>(image+build->thread);
            std::array<std::uint8_t,7> code;
            std::memcpy(code.data(),reinterpret_cast<void*>(image+build->wait.at+delayAdd),code.size());
            stats.sample(read,*value,id==GetCurrentThreadId(),stopped,cleared,code);
            return result;
        }
    }
    void start() {
        for (const auto& known:builds) {
            image=modules::confirmed(L"FasterCellLookup.dll",known.file,known.wait.at,known.wait.size,known.wait.hash);
            if (image) { build=&known; break; }
        }
        auto same=[](const Span& code) {
            return modules::sha256(StartupShaders::View{reinterpret_cast<const StartupShaders::Byte*>(image+code.at),code.size})==code.hash;
        };
        auto verify=[&] { return image && same(build->worker) && same(build->clock); };
        if (!verify()) {
            SKSE::log::info("FCL_COMPLETION skipped=absent_or_unsupported");
            return;
        }
        stats.audit=settings().audit(Module::FclCompletion);
        target[0]=reinterpret_cast<void*>(image+build->clock.at);
        const auto init=SuiteMinHook::initialize();
        if (init!=MH_OK) SKSE::log::warn("FCL_INSTALL stage=init status={}",int(init));
        if (init==MH_OK) installClock(target, installed, [] {
            return MH_CreateHook(target[0],reinterpret_cast<void*>(sample),reinterpret_cast<void**>(&clockNow));
        }, [&] {
            return verify() && same(build->wait);
        }, [](int pass,const HookAttempt& trace,MH_STATUS status) {
            SKSE::log::info("FCL_INSTALL attempt={} stage={} status={} rollback={} snapshotError={}",
                pass,trace.stage,int(status),int(trace.rollback),trace.snapshotError);
        });
        SKSE::log::info("FCL_COMPLETION installed={} audit={}",int(installed.load()),int(stats.audit));
    }
    void finish() {
        if (!installed.exchange(false)) return;
        const auto status=SuiteMinHook::disableTargets(target);
        SKSE::log::info("FCL_DONE skipped={} polls={} joined={} disable={} kept={}",
            stats.skipped.load(),stats.polls.load(),stats.joined.load(),int(status),stats.kept.load());
    }
}
