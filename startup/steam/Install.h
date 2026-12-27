#pragma once
#include "Later.h"
#include "../suite/ScopedImport.h"
#include <unknwn.h>

namespace startup::suite::SteamInput {
    inline Later later;

    using Find = void*(*)(int, const char*);
    inline Find findInterface{};
    inline void* find(int user, const char* name) {
        const auto object = findInterface(user, name);
        return object && name && !std::strcmp(name, version) ? later.over(object) : object;
    }
    inline ScopedImport finder{"SteamInternal_FindOrCreateUserInterface", reinterpret_cast<void*>(&find)};

    // The calls of the game that can notice a controller. Steam Input is ready before the first of them,
    // as it would be if the game had waited for it.
    inline void* originals[5]{};
    template<std::size_t I, class Result, class... Arguments>
    Result WINAPI afterwards(Arguments... arguments) {
        later.wait();
        return reinterpret_cast<Result(WINAPI*)(Arguments...)>(originals[I])(arguments...);
    }
    struct Observer {
        const char* library;
        ScopedImport call;
    };
    inline Observer observers[]{
        {"steam_api64.dll", {"SteamAPI_RunCallbacks", reinterpret_cast<void*>(&afterwards<0, void>)}},
        {"DINPUT8.dll", {"DirectInput8Create", reinterpret_cast<void*>(&afterwards<1, HRESULT, HINSTANCE, DWORD, REFIID, void**, IUnknown*>)}},
        {"SETUPAPI.dll", {"SetupDiGetClassDevsW", reinterpret_cast<void*>(&afterwards<2, HANDLE, const GUID*, const wchar_t*, HWND, DWORD>)}},
        {"XINPUT1_3.dll", {.name = "XInputGetState", .wrapper = reinterpret_cast<void*>(&afterwards<3, DWORD, DWORD, void*>), .ordinal = 2}},
        {"XINPUT1_3.dll", {.name = "XInputGetCapabilities", .wrapper = reinterpret_cast<void*>(&afterwards<4, DWORD, DWORD, DWORD, void*>), .ordinal = 4}}
    };
    static_assert(std::size(observers) == std::size(originals));

    // Returns how many functions stay because another mod put its own over them. Those only pass calls on.
    inline int restore() {
        int kept = finder.attached && !finder.change(false);
        for (auto& [library, call] : observers) kept += call.attached && !call.change(false);
        return kept;
    }
    // What another mod put there before is called like the function of the library.
    inline bool attach() {
        for (std::size_t i = 0; i < std::size(observers); ++i) {
            auto& call = observers[i].call;
            originals[i] = call.original = *call.slot;
            if (!call.change(true)) return false;
        }
        finder.original = *finder.slot;
        findInterface = reinterpret_cast<Find>(finder.original);
        return finder.change(true);
    }
    // Nothing is moved unless every observer waits for it.
    inline bool install() {
        const auto game = GetModuleHandleW(nullptr);
        if (!finder.locate(game, "steam_api64.dll")) return false;
        for (auto& [library, call] : observers) if (!call.locate(game, library)) return false;
        return attach();
    }
}
