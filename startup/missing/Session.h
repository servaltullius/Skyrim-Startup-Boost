#pragma once
#include "Changes.h"
#include "DataList.h"
#include "Folders.h"
#include <algorithm>
#include <vector>

namespace startup::suite::MissingFiles {
    // Stands in for the file calls of the game and of the plugins. A name that the folder
    // listings prove absent fails at once, a search through Data gets rows that are read once,
    // and everything else goes to Windows.
    class Session {
        Tree tree;
        std::string root;  // The same folder as the game spells it, with a separator at the end.
        bool plain{};      // Whether that is ASCII. Letters inside other characters have no case.
        Created created;
        DataList list;
        Changes changes;
        std::atomic_bool running{}, opened{};
        std::atomic_uint64_t calls{}, turns{}, used{}, opens{}, asked{}, checked{}, different{}, late{}, renewed{}, other{};

        bool same(char a, char b) const noexcept { return a == b || (plain && !_strnicmp(&a, &b, 1)); }
        static bool same(wchar_t a, wchar_t b) noexcept {
            const auto lower = [](wchar_t c) { return c >= L'A' && c <= L'Z' ? static_cast<wchar_t>(c + 32) : c; };
            return lower(a) == lower(b);
        }
        // The length of the current folder, or 0. In the USVFS of MO2 2.5.2 the ANSI function also counts the end of the text.
        static std::size_t current(char* at) noexcept { return GetCurrentDirectoryA(MAX_PATH, at) - 1u < MAX_PATH - 1u ? strnlen_s(at, MAX_PATH) : 0; }
        static std::size_t current(wchar_t* at) noexcept { return GetCurrentDirectoryW(MAX_PATH, at) - 1u < MAX_PATH - 1u ? wcsnlen_s(at, MAX_PATH) : 0; }
        // The part of the path below the game's folder, or nothing.
        template<class Char>
        std::basic_string_view<Char> below(std::basic_string_view<Char> path, const std::basic_string<Char>& game) const noexcept {
            if (path.size() < 2) return {};
            if (path[1] == ':') {
                if (path.size() <= game.size()) return {};
                for (std::size_t i = 0; i < game.size(); ++i)
                    if (!same(path[i] == '/' ? Char('\\') : path[i], game[i])) return {};
                return path.substr(game.size());
            }
            if (path[0] == '\\' || path[0] == '/') return {};
            Char at[MAX_PATH];
            const auto size = current(at);
            if (size + 1 != game.size()) return {};
            for (std::size_t i = 0; i < size; ++i) if (!same(at[i], game[i])) return {};
            return path;
        }

        // Unless a new name explains it, stop: this PC does not behave as expected.
        void disagree(const Parts& parts) noexcept {
            for (int i = 0; i < 100; ++i) {
                changes.update();
                if (created.any(parts)) return;
                // Another program may be in the middle of the change.
                if (!i) late.fetch_add(1, std::memory_order_relaxed);
                Sleep(1);
            }
            different.fetch_add(1, std::memory_order_relaxed);
            stop();
        }
        void stop() noexcept { running.store(false, std::memory_order_release); }
        void changed(std::wstring_view path) noexcept {
            try { created.add(path); }
            catch (...) { stop(); }
        }

        // Windows treats longer paths in its own way.
        bool locate(LPCSTR path, Parts& parts) const noexcept { return locate(text(path), parts); }
        bool locate(LPCWSTR path, Parts& parts) const noexcept { return locate(text(path), parts); }
        static std::string_view text(LPCSTR path) noexcept { return {path, strnlen_s(path, MAX_PATH)}; }
        static std::wstring_view text(LPCWSTR path) noexcept { return {path, wcsnlen_s(path, MAX_PATH)}; }
        bool locate(std::string_view path, Parts& parts) const noexcept {
            const auto name = below(path, root);
            return !name.empty() && root.size() + name.size() < MAX_PATH - 12 && parts.parse(name);
        }
        bool locate(std::wstring_view path, Parts& parts) const noexcept {
            const auto name = below(path, tree.root);
            if (name.empty() || tree.root.size() + name.size() >= MAX_PATH - 12) return false;
            char narrow[MAX_PATH];
            for (std::size_t i = 0; i < name.size(); ++i) {
                if (name[i] > L'~') return false;
                narrow[i] = static_cast<char>(name[i]);
            }
            return parts.parse({narrow, name.size()});
        }

        // Whether the path means all names in the folder Data.
        template<class Char>
        bool listsData(std::basic_string_view<Char> path) const noexcept {
            if (path.empty() || path.size() >= MAX_PATH || path.back() != '*') return false;  // text() ends there.
            path.remove_suffix(1);
            const auto whole = path.size();
            while (!path.empty() && (path.back() == '\\' || path.back() == '/')) path.remove_suffix(1);
            if (path.size() == whole) return false;  // Names that begin with Data.
            while (path.size() > 2 && path[0] == '.' && (path[1] == '\\' || path[1] == '/')) path.remove_prefix(2);
            Parts parts;
            return locate(path, parts) && parts.count == 1 && parts.name[0] == "DATA";
        }

        // One question in many, and all of them in an audit, also goes to Windows.
        bool compares() noexcept {
            const auto turn = turns.fetch_add(1, std::memory_order_relaxed);
            return audit || turn < 32 || turn % 1024 == 0;
        }

        template<class Path, class Result, class Call>
        Result serve(Use use, Path path, Result failure, Call call) noexcept {
            const auto prior = GetLastError();
            const auto native = [&] {
                SetLastError(prior);
                return call();
            };
            calls.fetch_add(1, std::memory_order_relaxed);
            Parts parts;
            if (!locate(path, parts)) {
                other.fetch_add(1, std::memory_order_relaxed);
                return native();
            }
            changes.update();
            if (!active()) return native();
            if (created.any(parts)) {
                renewed.fetch_add(1, std::memory_order_relaxed);
                return native();
            }
            Tree::Place at;
            const auto state = tree.find(parts, at);
            if (state == Tree::State::present) return native();
            auto& known = at.folder->error[use][at.last];
            const auto error = state == Tree::State::missing ? known.load(std::memory_order_relaxed) : 0;
            if (!error) {
                const auto found = native();
                const auto code = GetLastError();
                const bool absent = found == failure && (code == ERROR_FILE_NOT_FOUND || code == ERROR_PATH_NOT_FOUND);
                if (state == Tree::State::unread) {
                    try { if (absent) tree.absence(parts, at); }
                    catch (...) { stop(); }
                } else {
                    // The first absence of this kind in a folder shows which error Windows gives.
                    checked.fetch_add(1, std::memory_order_relaxed);
                    if (absent) known.store(code, std::memory_order_relaxed);
                    else disagree(parts);
                }
                SetLastError(code);
                return found;
            }
            if (compares()) {
                const auto found = native();
                const auto code = GetLastError();
                checked.fetch_add(1, std::memory_order_relaxed);
                if (found != failure || code != error) disagree(parts);
                SetLastError(code);
                return found;
            }
            (use == opening ? opens : use == wide ? asked : used).fetch_add(1, std::memory_order_relaxed);
            SetLastError(error);
            return failure;
        }

        template<class Path, class Call>
        BOOL attributesOf(Use use, Path path, GET_FILEEX_INFO_LEVELS level, LPVOID out, Call call) noexcept {
            if (!active() || !path || !out || level != GetFileExInfoStandard) return call();
            return serve(use, path, FALSE, call);
        }

    public:
        struct Stats {
            std::uint64_t calls, used, opens, asked, checked, different, late, renewed, other, created, listings, entries, microseconds;
        };
        bool audit{};
        bool idle{};  // Since close(): no plugin is in the middle of a search through Data.
        decltype(&GetFileAttributesExA) getAttributes{&GetFileAttributesExA};
        decltype(&GetFileAttributesExW) getAttributesWide{&GetFileAttributesExW};
        decltype(&CreateFileA) createFile{&CreateFileA};

        bool active() const noexcept { return running.load(std::memory_order_acquire); }
        bool prepare(const std::wstring& game, bool compare) {
            char text[MAX_PATH];
            const bool utf8 = GetACP() == CP_UTF8;
            BOOL lost{};
            const auto size = WideCharToMultiByte(CP_ACP, utf8 ? WC_ERR_INVALID_CHARS : WC_NO_BEST_FIT_CHARS, game.data(), static_cast<int>(game.size()),
                                                  text, MAX_PATH, nullptr, utf8 ? nullptr : &lost);
            if (size < 4 || lost || text[1] != ':' || text[2] != '\\') return false;
            root.assign(text, size);
            plain = root.size() == game.size() && std::ranges::all_of(root, [](char c) { return c > 0; });
            tree.root = game;
            audit = compare;
            return true;
        }
        // MO2 lets the game see new files of other folders too. False if Windows does not report changes.
        bool open(std::vector<std::wstring> others = {}) {
            others.push_back(tree.root);
            if (!changes.start(others, Changes::names, [this](std::size_t, DWORD, std::wstring_view path) { changed(path); }, [this] { stop(); })) return false;
            opened = true;
            running.store(true, std::memory_order_release);
            return true;
        }
        // Begins with the list of Data, which works without open(). `mods` is the folder with all mods, or empty.
        bool share(const std::vector<std::wstring>& others, const std::wstring& mods) {
            list.audit = audit;
            return list.start(tree.root, root, others, mods);
        }
        // True for the first call after open(), even if the session stopped by itself.
        bool close() noexcept {
            stop();
            idle = list.stop();
            changes.stop();
            return opened.exchange(false);
        }
        void named(std::wstring_view path) noexcept { if (active()) changed(path); }
        Stats stats() const noexcept {
            return {calls, used, opens, asked, checked, different, late, renewed, other, created.size(), tree.listings, tree.entries, tree.microseconds};
        }

        DataList::Stats listStats() const { return list.stats(); }
        // The searches of std::filesystem and of the game. A handle from here means nothing to Windows.
        HANDLE search(LPCWSTR path, FINDEX_INFO_LEVELS level, LPVOID out, FINDEX_SEARCH_OPS kind, LPVOID filter, DWORD flags) noexcept {
            const auto prior = GetLastError();
            const bool whole = path && out && level == FindExInfoBasic && kind == FindExSearchNameMatch && !filter && !flags && listsData(text(path));
            SetLastError(prior);
            if (whole) if (const auto found = list.open<PluginSearch>(path, static_cast<WIN32_FIND_DATAW*>(out))) return found;
            return FindFirstFileExW(path, level, out, kind, filter, flags);
        }
        HANDLE search(LPCSTR path, LPWIN32_FIND_DATAA out) noexcept {
            const auto prior = GetLastError();
            const bool whole = path && out && listsData(text(path));
            SetLastError(prior);
            if (whole) if (const auto found = list.open<GameSearch>(path, out)) return found;
            return FindFirstFileA(path, out);
        }
        BOOL next(HANDLE search, LPWIN32_FIND_DATAW out) noexcept { return list.owns(search) ? list.next<PluginSearch>(search, out) : FindNextFileW(search, out); }
        BOOL next(HANDLE search, LPWIN32_FIND_DATAA out) noexcept { return list.owns(search) ? list.next<GameSearch>(search, out) : FindNextFileA(search, out); }
        // `unused` tells that this was the last search from here and that no other one can follow.
        BOOL end(HANDLE search, bool& unused) noexcept { return list.owns(search) ? list.close(search, unused) : FindClose(search); }

        BOOL query(LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) noexcept {
            return attributesOf(attributes, path, level, out, [&] { return getAttributes(path, level, out); });
        }
        BOOL query(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) noexcept {
            return attributesOf(wide, path, level, out, [&] { return getAttributesWide(path, level, out); });
        }
        HANDLE create(LPCSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security, DWORD disposition,
                      DWORD flags, HANDLE model) noexcept {
            const auto call = [&] { return createFile(path, access, share, security, disposition, flags, model); };
            if (!active() || !path || disposition != OPEN_EXISTING || (access && access != GENERIC_READ)) return call();
            return serve(opening, path, INVALID_HANDLE_VALUE, call);
        }
    };
}
