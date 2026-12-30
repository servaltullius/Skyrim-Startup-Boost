#pragma once
#include "Session.h"
#include "../suite/PluginNotice.h"
#include "../suite/ScopedImport.h"
#include <Psapi.h>
#include <algorithm>
#include <array>
#include <cstddef>
#include <mutex>
#include <string>
#include <vector>

namespace startup::suite::MissingFiles {
    inline Session session;

    inline BOOL WINAPI query(LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
        return session.query(path, level, out);
    }
    inline BOOL WINAPI queryWide(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
        return session.query(path, level, out);
    }
    inline HANDLE WINAPI open(LPCSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security, DWORD disposition,
                              DWORD flags, HANDLE model) {
        return session.create(path, access, share, security, disposition, flags, model);
    }

    using SetInformation = NTSTATUS(NTAPI*)(HANDLE, PIO_STATUS_BLOCK, PVOID, ULONG, int);
    inline decltype(&NtCreateFile) createFile{};
    inline SetInformation setInformation{};

    // A folder that this process renames or deletes takes the names in it along.
    inline bool losesName(int kind) noexcept {
        switch (kind) {
        case 10: case 56: case 65: case 66:  // FileRenameInformation and its other forms
        case 13: case 64:                    // FileDispositionInformation, FileDispositionInformationEx
            return true;
        }
        return false;
    }
    inline void namedNow(HANDLE file) noexcept {
        struct { FILE_NAME_INFO info; wchar_t rest[1024]; } name;
        const auto error = GetLastError();
        if (GetFileInformationByHandleEx(file, FileNameInfo, &name, sizeof name))
            session.named({name.info.FileName, name.info.FileNameLength / sizeof(wchar_t)});
        SetLastError(error);
    }

    // FILE_RENAME_INFORMATION and FILE_LINK_INFORMATION share this layout.
    struct NewName {
        ULONG flags;
        HANDLE root;
        ULONG length;
        wchar_t name[1];
    };
    // The kinds of NtSetInformationFile that give a file another name.
    inline bool namesFile(int kind) noexcept {
        switch (kind) {
        case 10: case 11:                    // FileRenameInformation, FileLinkInformation
        case 56: case 57:                    // the same two, bypassing the access check
        case 65: case 66: case 72: case 73:  // the Ex forms
            return true;
        }
        return false;
    }

    inline NTSTATUS NTAPI create(PHANDLE file, ACCESS_MASK access, POBJECT_ATTRIBUTES object, PIO_STATUS_BLOCK io,
                                 PLARGE_INTEGER size, ULONG attributes, ULONG share, ULONG disposition, ULONG options,
                                 PVOID ea, ULONG length) {
        constexpr ULONG_PTR created = 2;  // FILE_CREATED
        const auto status = createFile(file, access, object, io, size, attributes, share, disposition, options, ea, length);
        if (status >= 0 && object && object->ObjectName &&
            (options & FILE_DELETE_ON_CLOSE || (disposition != FILE_OPEN && io && io->Information == created)))
            session.named({object->ObjectName->Buffer, object->ObjectName->Length / sizeof(wchar_t)});
        return status;
    }
    inline NTSTATUS NTAPI inform(HANDLE file, PIO_STATUS_BLOCK io, PVOID data, ULONG length, int kind) {
        if (losesName(kind)) namedNow(file);
        const auto status = setInformation(file, io, data, length, kind);
        if (status >= 0 && namesFile(kind)) {
            const auto to = static_cast<const NewName*>(data);
            session.named({to->name, to->length / sizeof(wchar_t)});
        }
        return status;
    }

    // CreateFile, CopyFile, MoveFile, CreateDirectory and CreateHardLink reach NT
    // through these two imports of KERNELBASE.
    inline ScopedImport observers[]{
        {"NtCreateFile", reinterpret_cast<void*>(&create)},
        {"NtSetInformationFile", reinterpret_cast<void*>(&inform)}
    };
    // The game's own calls. Each works without the other.
    inline ScopedImport answers[]{
        {"GetFileAttributesExA", reinterpret_cast<void*>(&query)},
        {"CreateFileA", reinterpret_cast<void*>(&open)}
    };

    // The calls of the SKSE plugins. std::filesystem looks at a path through this function.
    inline std::vector<ScopedImport> asks;
    // A plugin with an unusual image, or whose import another mod changed, keeps its own.
    inline void attach(HMODULE plugin) {
        ScopedImport call{"GetFileAttributesExW", reinterpret_cast<void*>(&queryWide)};
        if (PluginImage::mapped(plugin).base && call.resolve(plugin, "KERNEL32.dll") && call.change(true)) asks.push_back(call);
    }
    // The SKSE plugins that are loaded, without this one.
    inline std::vector<HMODULE> loadedPlugins(HMODULE self) {
        std::vector<HMODULE> modules(4096);
        DWORD size{};
        if (!K32EnumProcessModules(GetCurrentProcess(), modules.data(), static_cast<DWORD>(modules.size() * sizeof(HMODULE)), &size)) return {};
        modules.resize((std::min)(modules.size(), size / sizeof(HMODULE)));
        std::erase_if(modules, [=](HMODULE module) { return module == self || !GetProcAddress(module, "SKSEPlugin_Load"); });
        return modules;
    }
    inline void attachPlugins(HMODULE self) {
        const auto plugins = loadedPlugins(self);
        asks.reserve(asks.size() + plugins.size());  // Nothing may fail between a change and its note.
        for (const auto plugin : plugins) attach(plugin);
    }

    inline HANDLE WINAPI searchFirst(LPCWSTR path, FINDEX_INFO_LEVELS level, LPVOID out, FINDEX_SEARCH_OPS kind, LPVOID filter, DWORD flags) {
        return session.search(path, level, out, kind, filter, flags);
    }
    inline HANDLE WINAPI searchFirstA(LPCSTR path, LPWIN32_FIND_DATAA out) { return session.search(path, out); }
    inline BOOL WINAPI searchNext(HANDLE search, LPWIN32_FIND_DATAW out) { return session.next(search, out); }
    inline BOOL WINAPI searchNextA(HANDLE search, LPWIN32_FIND_DATAA out) { return session.next(search, out); }
    inline BOOL WINAPI searchEnd(HANDLE search);

    // The searches of the plugins and of the game. A plugin that lists Data while SKSE loads it does so long before
    // the other calls are taken over, so these are taken over before any code of the plugin runs.
    class Searches {
        // std::filesystem brings the last three into a plugin. Many plugins also have the first one, which goes on with
        // such a search in the other kind of text. The one that begins a search comes last.
        static constexpr std::size_t other = 0, opens = 3, calls = 4;
        using Calls = std::array<ScopedImport, calls>;
        Calls plugin{{
            {"FindNextFileA", reinterpret_cast<void*>(&searchNextA)},
            {"FindNextFileW", reinterpret_cast<void*>(&searchNext)},
            {"FindClose", reinterpret_cast<void*>(&searchEnd)},
            {"FindFirstFileExW", reinterpret_cast<void*>(&searchFirst)}
        }};
        Calls game{{
            {"FindNextFileW", reinterpret_cast<void*>(&searchNext)},
            {"FindNextFileA", reinterpret_cast<void*>(&searchNextA)},
            {"FindClose", reinterpret_cast<void*>(&searchEnd)},
            {"FindFirstFileA", reinterpret_cast<void*>(&searchFirstA)}
        }};
        std::mutex lock;
        std::vector<Calls> all;
        bool watching{};

        static bool back(ScopedImport& call) noexcept { return !call.attached || call.change(false); }

    public:
        void begin() noexcept {
            const auto kernel = GetModuleHandleW(L"KERNEL32.dll");
            for (auto* kind : {&plugin, &game})
                for (auto& call : *kind) call.original = reinterpret_cast<void*>(GetProcAddress(kernel, call.name));
            watching = true;
        }
        // False if the image does not import what it needs from Windows. Calls nothing of the loader, because
        // another thread can hold its lock and wait for ours.
        bool add(HMODULE image, bool isGame = false) {
            std::lock_guard guard(lock);
            if (!watching) return false;
            auto taken = isGame ? game : plugin;
            for (auto& call : taken) {
                const bool found = call.locate(image, "KERNEL32.dll");
                if (found ? *call.slot != call.original : &call != &taken[other]) return false;
            }
            all.reserve(all.size() + 1);
            for (auto& call : taken)
                if (call.slot && !call.change(true)) {
                    for (auto& each : taken) back(each);
                    return false;
                }
            all.push_back(taken);
            return true;
        }
        void remove(const void* image, std::size_t size) noexcept {
            std::lock_guard guard(lock);
            std::erase_if(all, [=](const Calls& taken) {
                return reinterpret_cast<std::uintptr_t>(taken[opens].slot) - reinterpret_cast<std::uintptr_t>(image) < size;
            });
        }
        std::size_t size() noexcept {
            std::lock_guard guard(lock);
            return all.size();
        }
        // While somebody is in the middle of a search, the functions that know the handle stay everywhere. The end of
        // the last search gives them back.
        // Returns how many of the others stay because another mod put its own over them.
        int end(bool idle) noexcept {
            std::lock_guard guard(lock);
            watching = false;
            int kept{};
            for (auto& taken : all) {
                kept += !back(taken[opens]);
                if (idle) for (std::size_t i = 0; i < opens; ++i) kept += !back(taken[i]);
            }
            return kept;
        }
    };
    inline Searches searches;
    inline BOOL WINAPI searchEnd(HANDLE search) {
        bool unused{};
        const auto done = session.end(search, unused);
        if (unused) {
            const auto error = GetLastError();
            searches.end(true);
            SetLastError(error);
        }
        return done;
    }
    inline void searchesOf(HMODULE plugin, std::wstring_view name) {
        // LiveWalk and OarProjects take over the searches of these two, and only if Windows still answers them.
        for (const std::wstring_view other : {L"CRDW.dll", L"OpenAnimationReplacer.dll"})
            if (name.size() == other.size() && !_wcsnicmp(name.data(), other.data(), other.size())) return;
        searches.add(plugin);
    }
    inline void CALLBACK pluginLoaded(ULONG reason, const ImageNotice* image, void*) noexcept {
        if (reason == ImageNotice::unloaded) return searches.remove(image->base, image->size);
        if (reason != ImageNotice::loaded || image->plugin().empty()) return;
        try { searchesOf(static_cast<HMODULE>(image->base), image->plugin()); }
        catch (...) {}
    }

    // The folder of a file that is mapped here, as Windows knows it. MO2 gives the other functions the name that the
    // file has for the game. Empty if Windows does not tell.
    inline std::wstring folderOf(const void* view) {
        wchar_t name[1024];
        const std::wstring_view found(name, K32GetMappedFileNameW(GetCurrentProcess(), const_cast<void*>(view), name, static_cast<DWORD>(std::size(name))));
        const auto end = found.rfind(L'\\');
        return end == found.npos ? std::wstring{} : L"\\\\?\\GLOBALROOT" + std::wstring(found.substr(0, end));
    }
    // The folder in which MO2 keeps all mods, from the place of a plugin. Empty if the plugin is not in a mod.
    inline std::wstring modsOf(const void* plugin, const std::wstring& overwrite) {
        constexpr std::wstring_view below = L"\\SKSE\\Plugins";
        auto mod = folderOf(plugin);
        if (mod.size() <= below.size() || _wcsicmp(mod.c_str() + mod.size() - below.size(), below.data())) return {};
        mod.resize(mod.size() - below.size());
        const auto end = mod.rfind(L'\\');
        return _wcsicmp(mod.c_str(), overwrite.c_str()) && _wcsicmp(mod.c_str() + end, L"\\Data") ? mod.substr(0, end) : std::wstring{};
    }

    // The game sees the files of the mods as MO2 found them, but it also sees what other programs of
    // MO2 create meanwhile. MO2 puts such files into its folder "overwrite", wherever that is. This
    // makes a file in a folder, asks Windows where it is, and removes it. Empty if one of these fails.
    inline std::wstring newFiles(const std::wstring& data) {
        const auto path = data + L"ActiveStartupSuite." + std::to_wstring(GetCurrentProcessId()) + L".tmp";
        const auto file = CreateFileW(path.c_str(), GENERIC_READ | GENERIC_WRITE | DELETE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                      nullptr, CREATE_NEW, FILE_ATTRIBUTE_TEMPORARY | FILE_ATTRIBUTE_HIDDEN | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
        if (file == INVALID_HANDLE_VALUE) return {};
        std::wstring folder;
        if (const auto mapping = CreateFileMappingW(file, nullptr, PAGE_READWRITE, 0, 1, nullptr)) {
            if (const auto view = MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0)) {
                folder = folderOf(view);
                UnmapViewOfFile(view);
            }
            CloseHandle(mapping);
        }
        DeleteFileW(path.c_str());  // This also takes the name from the list of MO2.
        CloseHandle(file);
        return folder;
    }

    // Returns how many functions stay because another mod put its own over them. Those only pass calls on.
    inline int restore() {
        int kept = searches.end(session.idle);
        const auto back = [&](ScopedImport& call) { kept += call.attached && !call.change(false); };
        for (auto& call : asks) back(call);
        for (auto& call : answers) back(call);
        for (auto& call : observers) back(call);
        return kept;
    }
    // True if at least one of the game's calls is answered here.
    inline bool install() {
        const auto base = GetModuleHandleW(L"KERNELBASE.dll");
        for (auto& call : observers) if (!call.resolve(base, "ntdll.dll")) return false;
        createFile = reinterpret_cast<decltype(createFile)>(observers[0].original);
        setInformation = reinterpret_cast<SetInformation>(observers[1].original);
        for (auto& call : observers) if (!call.change(true)) return false;
        bool any{};
        for (auto& call : answers)
            any |= call.resolve(GetModuleHandleW(nullptr), "KERNEL32.dll") && call.change(true);
        return any;
    }
    // Takes the calls over when every plugin is loaded. Null, or why nothing is answered. Then every function is back.
    inline const char* begin(HMODULE self, const std::vector<std::wstring>& others) noexcept {
        const char* failed{"imports"};
        try {
            if (install()) {
                attachPlugins(self);
                failed = session.open(others) ? nullptr : "changes";
            }
        } catch (...) { failed = "memory"; }  // Or Windows gives no thread.
        if (failed) {
            session.close();
            restore();
        }
        return failed;
    }
}
