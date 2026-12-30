#pragma once
#include <Windows.h>
#include <process.h>
#include <filesystem>
#include <string>
#include <string_view>

// Changes a file or folder: make, write, hide, move over, replace, rename, delete, or open without sharing.
inline bool change(std::wstring_view how, const std::filesystem::path& path) {
    const auto name = path.wstring(), other = name + L".other";
    const auto opens = [&](DWORD access, DWORD share, DWORD disposition, const std::wstring& at) {
        const auto h = CreateFileW(at.c_str(), access, share, nullptr, disposition, 0, nullptr);
        DWORD size;
        const bool done = h != INVALID_HANDLE_VALUE && (access != GENERIC_WRITE || WriteFile(h, "new", 3, &size, nullptr));
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        return done;
    };
    if (how == L"make") return opens(GENERIC_WRITE, 0, CREATE_NEW, name);
    if (how == L"write") return opens(GENERIC_WRITE, 0, TRUNCATE_EXISTING, name);
    if (how == L"hide") return SetFileAttributesW(name.c_str(), FILE_ATTRIBUTE_HIDDEN) != FALSE;
    if (how == L"alone") return opens(GENERIC_READ, 0, OPEN_EXISTING, name);
    if (how == L"over") return opens(GENERIC_WRITE, 0, CREATE_NEW, other) && MoveFileExW(other.c_str(), name.c_str(), MOVEFILE_REPLACE_EXISTING);
    if (how == L"replace") return opens(GENERIC_WRITE, 0, CREATE_NEW, other) && ReplaceFileW(name.c_str(), other.c_str(), nullptr, 0, nullptr, nullptr);
    if (how == L"rename") return MoveFileExW(name.c_str(), other.c_str(), 0);
    if (how == L"delete") return DeleteFileW(name.c_str()) || RemoveDirectoryW(name.c_str());
    return false;
}
// The same in another process.
inline bool elsewhere(std::wstring_view how, const std::filesystem::path& path) {
    wchar_t program[1024];
    return GetModuleFileNameW(nullptr, program, 1024) && !_wspawnl(_P_WAIT, program, L"test", L"change", how.data(), (L'"' + path.wstring() + L'"').c_str(), nullptr);
}
