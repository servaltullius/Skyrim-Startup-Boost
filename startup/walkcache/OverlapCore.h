#pragma once
#include "WalkStudy.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <string_view>
#include <unordered_set>

namespace overlap {
    using U = std::uint32_t;
    using Q = std::uint64_t;
    inline Q key(std::string_view text) {
        Q h = 14695981039346656037ull;
        for (unsigned char c : text) h = (h ^ c) * 1099511628211ull;
        return h;
    }
    inline std::string canonical(std::string_view text) {
        std::string out;
        for (unsigned char c : text) {
            if (c == '/') c = '\\';
            if (c == '\\' && out.ends_with('\\')) continue;
            if ('a' <= c && c <= 'z') c -= 32;
            out.push_back(static_cast<char>(c));
        }
        return out;
    }
    struct Path {
        Q raw{}, full{}, parent{}, top{};
        U form{}, root{}, depth{}, shape{}, suffix{}, special{};
    };
    inline Path classify(std::string_view request, std::string_view data) {
        Path p;
        p.raw = key(request);
        const auto norm = canonical(request);
        std::string_view s = norm;
        if (s.starts_with(".\\")) s.remove_prefix(2);
        if (s.starts_with(data)) { p.form = 1; s.remove_prefix(data.size()); }
        else if (s.starts_with("DATA\\")) { p.form = 2; s.remove_prefix(5); }
        else p.form = s.find(':') != s.npos || s.starts_with('\\') ? 3 : 4;
        p.special = request.starts_with("\\\\") || s.find(':') != s.npos || s.ends_with('\\') ||
                    s.find("..\\") != s.npos || s.find(".\\") != s.npos || s.ends_with('.') || s.ends_with(' ') ||
                    std::any_of(s.begin(), s.end(), [](unsigned char c){return c >= 128;});
        auto first = s.find('\\'), last = s.rfind('\\');
        auto leaf = s.substr(last + 1);
        auto top = s.substr(0, first);
        p.top = first == s.npos ? 0 : key(top);
        p.depth = static_cast<U>(std::count(s.begin(), s.end(), '\\'));
        if (p.form <= 2 && p.depth) {
            U i{};
            for (auto name : {"TEXTURES","MESHES","INTERFACE","MUSIC","SOUND","SCRIPTS","GRASS","STRINGS"}) {
                ++i;
                if (top == name) p.root = i;
            }
        }
        p.full = key(s);
        p.parent = p.depth ? key(s.substr(0, last)) : 0;
        p.shape = leaf == "*" || leaf == "*.*" ? 1 : s.find_first_of("*?") != s.npos ? 2 : 0;
        U i{};
        for (auto ext : {".ESP",".ESM",".ESL",".BSA",".STRINGS",".DLSTRINGS",".ILSTRINGS",".INI",".SEQ",".PEX",".DDS",".NIF",".TXT",".SWF"}) {
            ++i;
            if (leaf.ends_with(ext)) p.suffix = i;
        }
        return p;
    }
    struct Tree {
        std::unordered_set<Q> dirs, files;
        bool build(const walk_study::Trace& t, std::string_view data) {
            std::vector<std::string> stack;
            if (t.failed || t.opens != t.ends || !t.opens) return false;
            for (auto& r : t.rows) {
                if (!r.query.empty()) {
                    auto dir = canonical(r.query);
                    if (!dir.starts_with(data) || !dir.ends_with("\\*")) return false;
                    dir.resize(dir.size()-2);
                    dir.erase(0, data.size());
                    if (!dirs.insert(key(dir)).second) return false;
                    stack.push_back(std::move(dir));
                }
                if (stack.empty()) return false;
                if (r.error == ERROR_NO_MORE_FILES) stack.pop_back();
                else if (r.error || r.name.empty()) return false;
                else if (!(r.attributes & FILE_ATTRIBUTE_DIRECTORY))
                    files.insert(key(stack.back() + "\\" + canonical(r.name)));
            }
            return stack.empty() && dirs.size() == t.opens;
        }
        U match(const Path& p) const {
            if (!p.root) return 0;
            if (p.special) return 1;
            if (!dirs.contains(p.parent)) return 2;
            if (p.shape) return p.shape == 1 ? 3 : 4;
            if (files.contains(p.full)) return 5;
            if (dirs.contains(p.full)) return 6;
            return 7;
        }
    };
    // One outstanding request per directory. Windows queues the next changes
    // on this handle between completions. A zero-byte completion loses coverage.
    struct Watch {
        HANDLE dir{INVALID_HANDLE_VALUE};
        OVERLAPPED op{};
        alignas(DWORD) std::array<unsigned char, 65536> buffer{};
        U error{}, lost{}, count[3]{}, marker[3]{}, names[3]{};
        bool pending{}, providerTree{};
        U covered[3]{};
        bool inTree(std::wstring_view file) const noexcept {
            if (providerTree) {
                auto cut = file.find(L'\\');
                if (cut == file.npos) return false;
                file.remove_prefix(cut+1);
            }
            auto name = file.substr(0,file.find(L'\\'));
            for (auto root : {L"TEXTURES",L"MESHES",L"INTERFACE",L"MUSIC",L"SOUND",L"SCRIPTS",L"GRASS",L"STRINGS"})
                if (CompareStringOrdinal(name.data(), static_cast<int>(name.size()), root, -1, TRUE) == CSTR_EQUAL)
                    return true;
            return false;
        }
        void arm() noexcept {
            if (error || pending) return;
            ResetEvent(op.hEvent);
            const DWORD mask = FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_DIR_NAME |
                FILE_NOTIFY_CHANGE_SIZE | FILE_NOTIFY_CHANGE_ATTRIBUTES | FILE_NOTIFY_CHANGE_LAST_WRITE;
            if (ReadDirectoryChangesW(dir, buffer.data(), static_cast<DWORD>(buffer.size()),
                                      TRUE, mask, nullptr, &op, nullptr)) pending = true;
            else error = GetLastError();
        }
        void start(const wchar_t* root) noexcept {
            dir = CreateFileW(root, FILE_LIST_DIRECTORY, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                              nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OVERLAPPED, nullptr);
            if (dir == INVALID_HANDLE_VALUE) { error = GetLastError(); return; }
            op.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
            if (!op.hEvent) { error = GetLastError(); return; }
            arm();
        }
        void drain(unsigned stage) noexcept {
            while (pending && WaitForSingleObject(op.hEvent, 0) == WAIT_OBJECT_0) {
                DWORD bytes{};
                pending = false;
                if (!GetOverlappedResult(dir, &op, &bytes, FALSE)) { error = GetLastError(); break; }
                if (!bytes) ++lost;
                for (DWORD offset = 0; offset < bytes;) {
                    auto row = reinterpret_cast<FILE_NOTIFY_INFORMATION*>(buffer.data()+offset);
                    ++count[stage];
                    if (row->Action != FILE_ACTION_MODIFIED) ++names[stage];
                    std::wstring_view file(row->FileName, row->FileNameLength/sizeof(wchar_t));
                    if (inTree(file)) ++covered[stage];
                    if (file.ends_with(L"OverlapStudy15.tmp")) ++marker[stage];
                    if (!row->NextEntryOffset) break;
                    offset += row->NextEntryOffset;
                }
                arm();
            }
        }
        void close() noexcept {
            if (pending) {
                CancelIoEx(dir, &op);
                DWORD bytes{};
                if (GetOverlappedResult(dir, &op, &bytes, TRUE)) ++lost;
                else if (GetLastError() != ERROR_OPERATION_ABORTED) error = GetLastError();
                pending = false;
            }
            if (op.hEvent) CloseHandle(op.hEvent);
            if (dir != INVALID_HANDLE_VALUE) CloseHandle(dir);
            op.hEvent = nullptr;
            dir = INVALID_HANDLE_VALUE;
        }
    };
}
