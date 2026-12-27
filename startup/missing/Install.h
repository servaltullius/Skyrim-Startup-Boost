#pragma once
#include "Session.h"
#include "../suite/ScopedImport.h"
#include <winternl.h>
#include <Psapi.h>
#include <cstddef>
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
    inline void attachPlugins(HMODULE self) {
        std::vector<HMODULE> modules(4096);
        DWORD size{};
        if (!K32EnumProcessModules(GetCurrentProcess(), modules.data(), static_cast<DWORD>(modules.size() * sizeof(HMODULE)), &size)) return;
        modules.resize((std::min)(modules.size(), size / sizeof(HMODULE)));
        asks.reserve(modules.size());
        for (const auto module : modules)
            if (module != self && GetProcAddress(module, "SKSEPlugin_Load")) attach(module);
    }

    // The game sees the files of the mods as MO2 found them, but it also sees what other programs of
    // MO2 create meanwhile. MO2 puts such files into its folder "overwrite", wherever that is. This
    // makes a file in a folder, asks Windows where it is, and removes it. Empty if one of these fails.
    inline std::wstring newFiles(const std::wstring& folder) {
        const auto path = folder + L"ActiveStartupSuite." + std::to_wstring(GetCurrentProcessId()) + L".tmp";
        const auto file = CreateFileW(path.c_str(), GENERIC_READ | GENERIC_WRITE | DELETE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                      nullptr, CREATE_NEW, FILE_ATTRIBUTE_TEMPORARY | FILE_ATTRIBUTE_HIDDEN | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
        if (file == INVALID_HANDLE_VALUE) return {};
        // MO2 gives the other functions the name that the file has for the game.
        wchar_t name[1024];
        DWORD size{};
        if (const auto mapping = CreateFileMappingW(file, nullptr, PAGE_READWRITE, 0, 1, nullptr)) {
            if (const auto view = MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0)) {
                size = K32GetMappedFileNameW(GetCurrentProcess(), view, name, static_cast<DWORD>(std::size(name)));
                UnmapViewOfFile(view);
            }
            CloseHandle(mapping);
        }
        DeleteFileW(path.c_str());  // This also takes the name from the list of MO2.
        CloseHandle(file);
        const std::wstring_view found(name, size);
        const auto end = found.rfind(L'\\');
        return end == found.npos ? std::wstring{} : L"\\\\?\\GLOBALROOT" + std::wstring(found.substr(0, end));
    }

    // Returns how many functions stay because another mod put its own over them. Those only pass calls on.
    inline int restore() {
        int kept{};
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
}
