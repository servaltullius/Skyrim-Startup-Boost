#pragma once
#include <Windows.h>
#include <winternl.h>
#include <string_view>

namespace startup::suite {
    // Windows calls a function with this after it has filled in the imports of a DLL and before any code of the
    // DLL runs, and again when it unloads the DLL.
    struct ImageNotice {
        ULONG flags;
        const UNICODE_STRING* path;
        const UNICODE_STRING* name;
        void* base;
        ULONG size;

        using Function = void(CALLBACK*)(ULONG reason, const ImageNotice* image, void*);
        static constexpr ULONG loaded = 1, unloaded = 2;
        // The function gets every DLL from now on until the process ends. It must not call the loader.
        static bool subscribe(Function function) noexcept {
            using Register = NTSTATUS(NTAPI*)(ULONG, Function, void*, void**);
            const auto add = reinterpret_cast<Register>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "LdrRegisterDllNotification"));
            void* cookie{};
            return add && add(0, function, nullptr, &cookie) >= 0;
        }
        // The file name of a DLL in the folder for SKSE plugins. Empty for any other DLL.
        std::wstring_view plugin() const noexcept {
            constexpr std::wstring_view folder = L"\\SKSE\\Plugins\\";
            const std::wstring_view whole{path->Buffer, path->Length / sizeof(wchar_t)};
            const auto at = whole.rfind(L'\\') + 1;
            if (at < folder.size() || _wcsnicmp(whole.data() + at - folder.size(), folder.data(), folder.size())) return {};
            return whole.substr(at);
        }
    };
}
