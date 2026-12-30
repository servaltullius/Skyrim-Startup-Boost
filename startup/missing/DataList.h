#pragma once
#include "Changes.h"
#include "Folders.h"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstring>
#include <cwchar>
#include <functional>
#include <memory>
#include <thread>
#include <utility>
#include <vector>

namespace startup::suite::MissingFiles {
    // The search of std::filesystem, which leaves out the short names, and the one of the game.
    struct PluginSearch {
        using Data = WIN32_FIND_DATAW;
        using Char = wchar_t;
        static HANDLE first(const wchar_t* path, Data* out) noexcept {
            return FindFirstFileExW(path, FindExInfoBasic, out, FindExSearchNameMatch, nullptr, 0);
        }
        static BOOL next(HANDLE search, Data* out) noexcept { return FindNextFileW(search, out); }
    };
    struct GameSearch {
        using Data = WIN32_FIND_DATAA;
        using Char = char;
        static HANDLE first(const char* path, Data* out) noexcept { return FindFirstFileA(path, out); }
        static BOOL next(HANDLE search, Data* out) noexcept { return FindNextFileA(search, out); }
    };

    // A folder as one of these searches lists it, in the same order.
    template<class Search>
    class Rows {
        using Data = typename Search::Data;
        using Char = typename Search::Char;
        using Text = std::basic_string_view<Char>;
        static constexpr std::size_t head = offsetof(Data, cFileName);  // Everything before the names.
        struct Row {
            std::array<std::byte, head> data;
            std::size_t name, other;  // Where the name and, right after it, the short name begin.
        };
        std::vector<Row> rows;
        std::vector<Char> text;

        std::size_t keep(const Char* name) {
            const auto at = text.size();
            text.insert(text.end(), name, name + Text(name).size() + 1);
            return at;
        }

    public:
        // The error that ended the list. Without one this is ERROR_NO_MORE_FILES. `seen` counts the rows.
        DWORD read(const std::basic_string<Char>& pattern, const std::atomic_bool& stopping, std::atomic_size_t& seen) {
            Data row;
            const auto search = Search::first(pattern.c_str(), &row);
            if (search == INVALID_HANDLE_VALUE) return GetLastError();
            struct Close { HANDLE search; ~Close() { FindClose(search); } } close{search};
            do {
                if (stopping.load(std::memory_order_relaxed)) return ERROR_OPERATION_ABORTED;
                auto& last = rows.emplace_back();
                std::memcpy(last.data.data(), &row, head);
                last.name = keep(row.cFileName);
                last.other = keep(row.cAlternateFileName);
                ++seen;
            } while (Search::next(search, &row));
            return GetLastError();
        }
        // Other attributes, times and sizes for a row. They come first in both structures.
        void renew(std::size_t i, const WIN32_FIND_DATAW& now) noexcept {
            std::memcpy(rows[i].data.data(), &now, offsetof(WIN32_FIND_DATAW, dwReserved0));
        }
        std::size_t size() const noexcept { return rows.size(); }
        Text name(std::size_t i) const noexcept { return {text.data() + rows[i].name, rows[i].other - rows[i].name - 1}; }
        void copy(std::size_t i, Data* out) const noexcept {
            const auto put = [](Char* to, const Char* from) { std::memcpy(to, from, (Text(from).size() + 1) * sizeof(Char)); };
            std::memcpy(out, rows[i].data.data(), head);
            put(out->cFileName, text.data() + rows[i].name);
            put(out->cAlternateFileName, text.data() + rows[i].other);
        }
        // Everything but the time of the last access, which Windows does not keep up to date and does not report.
        bool same(std::size_t i, const Data& other) const noexcept {
            if (i >= size()) return false;
            Data row;
            copy(i, &row);
            return row.dwFileAttributes == other.dwFileAttributes && row.nFileSizeHigh == other.nFileSizeHigh &&
                   row.nFileSizeLow == other.nFileSizeLow && Text(row.cFileName) == other.cFileName &&
                   Text(row.cAlternateFileName) == other.cAlternateFileName &&
                   (!(row.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) || row.dwReserved0 == other.dwReserved0) &&
                   !CompareFileTime(&row.ftCreationTime, &other.ftCreationTime) &&
                   !CompareFileTime(&row.ftLastWriteTime, &other.ftLastWriteTime);
        }
        bool same(const Rows& other) const noexcept {
            Data row;
            for (std::size_t i = 0; i < other.size(); ++i) {
                other.copy(i, &row);
                if (!same(i, row)) return false;
            }
            return size() == other.size();
        }
    };

    // Many plugins look through all names in the folder Data for files of their own, and the game does it too. With MO2
    // and a few thousand plugins and archives each search takes 0.1 to 0.2 seconds. Here a thread reads the folder once,
    // while SKSE loads the plugins, and every search gets these rows. Windows reports each change of a row, whatever program
    // makes it. Then the thread reads the folder again, and until it is done, everybody asks Windows as before.
    class DataList {
        template<class Search>
        struct List {
            std::basic_string<typename Search::Char> pattern;
            std::shared_ptr<const Rows<Search>> rows;
            std::size_t at{};  // The rows are true if this is still the number of changes.
            std::atomic_bool check{};
            std::atomic_uint64_t used{};
        };
        // What a plugin gets as the handle of its search.
        struct Cursor {
            std::atomic_bool taken{};
            bool game{};  // Which kind of rows these are.
            std::shared_ptr<const void> rows;
            std::size_t at{}, next{};
            HANDLE native{INVALID_HANDLE_VALUE};  // In an audit, which passes on what Windows says, and after passOn().
        };
        // Something changed in a file of this name, but maybe not in the one that is listed, and maybe not in its row.
        struct Doubt {
            std::wstring name;
            ULONGLONG at;  // GetTickCount64
        };
        static constexpr std::size_t every = 8;  // The thread compares the rows with Windows after one answer in so many.
        static constexpr std::size_t mostDoubts = 64, mostReads = 32;
        // Windows reports a change of another program before the USVFS of that program shows it in the folders of MO2.
        // So the thread reads the folder only after nothing has changed for so many milliseconds.
        static constexpr ULONGLONG quiet = 100;
        static constexpr DWORD patience = 100;  // Milliseconds without a new row, after which nobody waits for the thread.
        std::wstring folder;  // With a separator at the end.
        Changes files;
        std::size_t gameFolder{};  // Its number there. The one with all mods comes after it.
        Cursor cursors[32];

        mutable std::mutex lock;  // For all until the next blank line. Nothing that asks Windows for a file holds it.
        List<PluginSearch> plugins;
        List<GameSearch> game;
        std::size_t changes{1}, reads{}, renewed{};
        ULONGLONG changedAt{};  // GetTickCount64
        std::vector<Doubt> doubts;
        std::wstring last, changed, cause;

        std::atomic_bool begun{}, answers{}, stopping{};
        HANDLE ready{}, wake{};
        std::thread reader;
        std::atomic_uint64_t checked{}, different{}, late{}, microseconds{};
        std::atomic_size_t seen{};

        // Upper and lower case as NTFS compares them.
        static bool equal(std::wstring_view a, std::wstring_view b) noexcept {
            return a.size() == b.size() &&
                   CompareStringOrdinal(a.data(), static_cast<int>(a.size()), b.data(), static_cast<int>(b.size()), TRUE) == CSTR_EQUAL;
        }
        // The row of a name, or the number of rows.
        static std::size_t find(const Rows<PluginSearch>& rows, std::wstring_view name) noexcept {
            std::size_t i = 0;
            while (i < rows.size() && !equal(rows.name(i), name)) ++i;
            return i;
        }
        template<class Search> List<Search>& listOf() noexcept {
            if constexpr (std::is_same_v<Search, GameSearch>) return game;
            else return plugins;
        }

        void endLocked(std::wstring_view why) noexcept {
            if (!answers.exchange(false) || stopping) return;
            try { cause = why; }
            catch (...) {}
        }
        void end(std::wstring_view why) noexcept {
            std::lock_guard guard(lock);
            endLocked(why);
        }
        void changeLocked(std::wstring_view name) noexcept {
            ++changes;
            changedAt = GetTickCount64();
            try {
                last = name;
                if (changed.size() < 200) (changed += changed.empty() ? L"" : L"|") += name;
            } catch (...) {}
            SetEvent(wake);
        }
        void change(std::wstring_view name) noexcept {
            if (!answers) return;
            std::lock_guard guard(lock);
            changeLocked(name);
        }
        void doubt(std::wstring_view name) noexcept {
            if (!answers) return;
            std::lock_guard guard(lock);
            const auto now = GetTickCount64();
            for (auto& known : doubts)
                if (equal(known.name, name)) {
                    known.at = now;
                    return;
                }
            try {
                if (doubts.size() < mostDoubts) {
                    doubts.emplace_back(std::wstring(name), now);
                    return;
                }
            } catch (...) {}
            // It is cheaper to read the folder again, and that settles all of them.
            doubts.clear();
            changeLocked(name);
        }
        // What Windows reports about a path below one of the folders.
        void told(std::size_t place, DWORD action, std::wstring_view path) noexcept {
            const bool stays = action == FILE_ACTION_MODIFIED;
            if (place >= gameFolder) {
                // The files of Data are one folder deeper here.
                const auto end = path.find(L'\\');
                if (end == path.npos) {
                    // The first two rows have the times of Data and of the folder of the game. With MO2 the other
                    // functions give the time of another folder for Data. It can also be another folder now.
                    if (place == gameFolder && equal(path, L"Data")) change(L".");
                    else if (!stays) place == gameFolder ? doubt(L"..") : change(path);
                    return;
                }
                if (place == gameFolder && !equal(path.substr(0, end), L"Data")) return;
                path.remove_prefix(end + 1);
            }
            if (path.find(L'\\') != path.npos) return;
            // Windows may give the short name of a file, which no row has.
            if (stays && path.find(L'~') == path.npos) doubt(path);
            else change(path);
        }

        template<class Search>
        void read(List<Search>& list) noexcept {
            LARGE_INTEGER begin, done, second;
            QueryPerformanceCounter(&begin);
            try {
                std::size_t at;
                {
                    std::lock_guard guard(lock);
                    at = changes;
                    // A folder that changes all the time costs more than it saves.
                    if (reads++ == mostReads) return endLocked(last);
                }
                const auto rows = std::make_shared<Rows<Search>>();
                const auto error = rows->read(list.pattern, stopping, seen);
                std::lock_guard guard(lock);
                if (error != ERROR_NO_MORE_FILES) return endLocked(L"?read " + std::to_wstring(error));
                list.rows = rows;
                list.at = at;
            } catch (...) { end(L"?memory"); }
            QueryPerformanceCounter(&done);
            QueryPerformanceFrequency(&second);
            if (!microseconds) microseconds = (done.QuadPart - begin.QuadPart) * 1000000 / second.QuadPart;
        }
        void readFirst() noexcept {
            read(plugins);
            SetEvent(ready);
        }
        template<class Search>
        bool stale(const List<Search>& list) noexcept {
            std::lock_guard guard(lock);
            return answers && list.at != changes;
        }
        void settle() noexcept {
            while (answers) {
                ULONGLONG since;
                {
                    std::lock_guard guard(lock);
                    since = GetTickCount64() - changedAt;
                }
                if (since >= quiet) return;
                WaitForSingleObject(wake, static_cast<DWORD>(quiet - since));  // stop() ends it at once.
            }
        }
        // Another program may be in the middle of a change that explains the difference.
        void disagree(std::size_t at) noexcept {
            for (int i = 0; i < 100; ++i) {
                files.update();
                look();
                {
                    std::lock_guard guard(lock);
                    if (!answers || changes != at) {
                        ++late;
                        return;
                    }
                }
                Sleep(1);
            }
            ++different;
            end(L"?different");
        }
        template<class Search>
        void compare(List<Search>& list) {
            if (!list.check.exchange(false)) return;
            std::size_t at;
            const auto rows = current(list, at);
            if (!rows) return;
            Rows<Search> now;
            const auto error = now.read(list.pattern, stopping, seen);
            if (stopping) return;
            ++checked;
            if (error != ERROR_NO_MORE_FILES || !rows->same(now)) disagree(at);
        }
        void work() noexcept {
            if (!begun.exchange(true)) readFirst();
            WaitForSingleObject(ready, INFINITE);
            try {
                do {
                    // The rows of the game are never newer than the ones of the plugins.
                    while (stale(plugins) || stale(game)) {
                        settle();
                        if (stale(plugins)) read(plugins);
                        else read(game);
                    }
                    compare(plugins);
                    compare(game);
                // settle() may have taken the signal of stop().
                } while (!stopping && WaitForSingleObject(wake, INFINITE) == WAIT_OBJECT_0 && !stopping);
            } catch (...) { end(L"?memory"); }
        }
        enum class Answer { same, renewed, changed };
        // Whether a row is still true. If not, `now` has what belongs there, or only a new list can tell.
        Answer ask(const Rows<PluginSearch>& rows, std::size_t row, const std::wstring& name, WIN32_FIND_DATAW& now) const {
            const auto path = folder + name;
            // The attributes, times and sizes come first in a row and are all that this function fills in. With MO2 a
            // search for one name takes 3 milliseconds, and this takes far less.
            WIN32_FIND_DATAW listed;
            rows.copy(row, &listed);
            now = listed;
            const bool found = GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &now);
            // A folder has a size only here, and no list shows it.
            if (found && now.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) now.nFileSizeLow = listed.nFileSizeLow;
            if (found && rows.same(row, now)) return Answer::same;
            // A search for ".." finds the folder of the game by its name.
            if (!found || name != L"..") {
                const auto search = PluginSearch::first(path.c_str(), &now);
                if (search == INVALID_HANDLE_VALUE) return Answer::changed;
                FindClose(search);
                if (rows.same(row, now)) return Answer::same;
            }
            const bool plain = !((listed.dwFileAttributes | now.dwFileAttributes) & FILE_ATTRIBUTE_REPARSE_POINT);
            return plain && !std::wcscmp(listed.cFileName, now.cFileName) && !std::wcscmp(listed.cAlternateFileName, now.cAlternateFileName)
                       ? Answer::renewed : Answer::changed;
        }
        // Gives a row of both lists new attributes, times and sizes. False if they have to be read again.
        bool renewLocked(std::size_t row, const WIN32_FIND_DATAW& now) {
            // Both have the same order. Only plain letters are the same in both kinds of names.
            if (game.at != changes || row >= game.rows->size() ||
                !std::ranges::equal(plugins.rows->name(row), game.rows->name(row), [](wchar_t a, char b) { return a == b && a < 0x80; })) return false;
            // Searches that go on keep the rows that they began with.
            const auto both = std::pair(std::make_shared<Rows<PluginSearch>>(*plugins.rows), std::make_shared<Rows<GameSearch>>(*game.rows));
            both.first->renew(row, now);
            both.second->renew(row, now);
            plugins.rows = both.first;
            game.rows = both.second;
            plugins.at = game.at = ++changes;
            ++renewed;
            return true;
        }
        // Asks Windows about every file in doubt. False if the rows changed meanwhile.
        bool settled() {
            const auto now = GetTickCount64();
            std::shared_ptr<const Rows<PluginSearch>> rows;
            std::vector<Doubt> asked;
            std::size_t at;
            {
                std::lock_guard guard(lock);
                if (doubts.empty() || !plugins.rows || plugins.at != changes) return true;
                rows = plugins.rows;
                asked = doubts;
                at = changes;
            }
            for (const auto& each : asked) {
                const auto row = find(*rows, each.name);
                if (row == rows->size()) continue;  // It belongs to a mod that is switched off.
                WIN32_FIND_DATAW data;
                const auto answer = ask(*rows, row, each.name, data);
                if (answer == Answer::same) continue;
                std::lock_guard guard(lock);
                if (at != changes) return false;
                if (answer == Answer::changed || !renewLocked(row, data)) {
                    changeLocked(each.name);
                    return true;
                }
                rows = plugins.rows;
                at = changes;
            }
            std::lock_guard guard(lock);
            if (at != changes) return false;
            std::erase_if(doubts, [=](const Doubt& each) { return each.at + quiet <= now; });
            return true;
        }
        // Another thread can be here at the same time. When it has renewed one row, it may still have to ask about the
        // next one. So each thread goes on until it has asked about all of them itself.
        void look() noexcept {
            try { while (!settled()) {} }
            catch (...) { end(L"?memory"); }
        }
        // Whether the first reading is done. This waits only while it goes on. The thread can be stuck, because it cannot
        // run while another plugin is being loaded. The USVFS of MO2 2.5.2 can also lose the signal for a thread that
        // waits for its lock. That thread sleeps for 0.8 seconds then.
        bool wasRead() noexcept {
            for (auto before = seen.load(); WaitForSingleObject(ready, patience) != WAIT_OBJECT_0;) {
                const auto now = seen.load();
                if (now == before) return false;
                before = now;
            }
            return true;
        }
        // The rows if they are still true, and since which change.
        template<class Search>
        std::shared_ptr<const Rows<Search>> current(const List<Search>& list, std::size_t& at) noexcept {
            if (!answers) return {};
            // A plugin can ask before the thread runs.
            if (!begun.exchange(true)) readFirst();
            else if (!wasRead()) return {};
            files.update();
            look();
            std::lock_guard guard(lock);
            at = changes;
            return answers && list.at == at ? list.rows : nullptr;
        }
        Cursor* take() noexcept {
            for (auto& cursor : cursors) {
                if (cursor.taken.exchange(true)) continue;
                // stop() looks at the cursors after it ends the answers. So one of the two sees the other.
                if (answers) return &cursor;
                cursor.taken = false;
                break;
            }
            return nullptr;
        }
        static void give(Cursor& cursor) noexcept {
            cursor.rows.reset();
            cursor.taken = false;
        }
        // Windows goes on with a search in the other kind of text too. For that, this becomes a search of Windows that is
        // as far as this one. False with the error if there is none.
        template<class Search>
        bool passOn(Cursor& cursor) noexcept {
            cursor.rows.reset();
            if (cursor.native != INVALID_HANDLE_VALUE) return true;
            typename Search::Data row;
            cursor.native = Search::first(listOf<Search>().pattern.c_str(), &row);
            if (cursor.native == INVALID_HANDLE_VALUE) return false;
            for (std::size_t i = 1; i < cursor.next && Search::next(cursor.native, &row); ++i) {}
            return true;
        }
        bool idle() const noexcept { return std::ranges::none_of(cursors, [](const Cursor& cursor) { return cursor.taken.load(); }); }
        Cursor* of(HANDLE search) noexcept {
            const auto at = reinterpret_cast<std::uintptr_t>(search) - reinterpret_cast<std::uintptr_t>(cursors);
            return at < sizeof cursors && at % sizeof(Cursor) == 0 ? &cursors[at / sizeof(Cursor)] : nullptr;
        }

    public:
        struct Stats {
            std::uint64_t names, reads, renewed, used, game, checked, different, late, microseconds;
            std::wstring changed, cause;  // The first names that changed, and the one that ended the answers before the time.
        };
        bool audit{};

        DataList() = default;
        DataList(const DataList&) = delete;
        ~DataList() {
            stop();
            for (const auto event : {ready, wake}) if (event) CloseHandle(event);
        }
        // The folder of the game as plugins and as the game name it, both with a separator at the end, the other folders
        // whose files are in Data, and the one that has all mods, or nothing. False if Windows does not report changes there.
        bool start(const std::wstring& path, const std::string& gamePath, std::vector<std::wstring> others, const std::wstring& mods) {
            folder = path + L"Data\\";
            plugins.pattern = folder + L"*";
            game.pattern = gamePath + "Data\\*";
            gameFolder = others.size();
            others.push_back(path);
            if (!mods.empty()) others.push_back(mods);
            ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
            wake = CreateEventW(nullptr, FALSE, FALSE, nullptr);
            if (!ready || !wake) return false;
            answers = true;
            try {
                if (files.start(others, Changes::listings, [this](std::size_t place, DWORD action, std::wstring_view name) { told(place, action, name); },
                                [this] { end(L"?changes"); })) {
                    reader = std::thread([this] { work(); });
                    return true;
                }
            } catch (...) {}
            answers = false;
            return false;
        }
        // No more answers. True if nobody is in the middle of a search. One that is goes on with the rows.
        bool stop() noexcept {
            stopping = true;
            answers = false;
            if (wake) SetEvent(wake);
            if (reader.joinable()) reader.join();
            files.stop();
            return idle();
        }

        // For a search through the whole folder. Null if Windows has to do it.
        template<class Search>
        HANDLE open(const typename Search::Char* path, typename Search::Data* out) noexcept {
            const auto prior = GetLastError();
            auto& list = listOf<Search>();
            std::size_t at{};
            auto rows = current(list, at);
            auto* cursor = rows ? take() : nullptr;
            SetLastError(prior);
            if (!cursor) return nullptr;
            cursor->game = std::is_same_v<Search, GameSearch>;
            cursor->at = at;
            cursor->next = 1;
            if (audit) {
                const auto native = cursor->native = Search::first(path, out);
                const auto error = GetLastError();
                const bool found = native != INVALID_HANDLE_VALUE;
                ++checked;
                if (found && rows->same(0, *out)) cursor->rows = std::move(rows);
                else disagree(at);
                if (!found) give(*cursor);
                SetLastError(error);
                return found ? cursor : INVALID_HANDLE_VALUE;
            }
            rows->copy(0, out);
            cursor->rows = std::move(rows);
            if (list.used++ % every == 0) {
                list.check = true;
                SetEvent(wake);
            }
            SetLastError(prior);
            return cursor;
        }
        bool owns(HANDLE search) noexcept { return of(search) != nullptr; }
        template<class Search>
        BOOL next(HANDLE search, typename Search::Data* out) noexcept {
            auto& cursor = *of(search);
            if (!cursor.taken) {
                SetLastError(ERROR_INVALID_HANDLE);
                return FALSE;
            }
            if (cursor.game != std::is_same_v<Search, GameSearch>) {
                const auto prior = GetLastError();
                if (!(cursor.game ? passOn<GameSearch>(cursor) : passOn<PluginSearch>(cursor))) return FALSE;
                SetLastError(prior);
            }
            const auto* rows = static_cast<const Rows<Search>*>(cursor.rows.get());
            const auto at = cursor.next;
            const bool more = rows && at < rows->size();
            if (more) ++cursor.next;
            if (cursor.native != INVALID_HANDLE_VALUE) {
                const auto found = Search::next(cursor.native, out);
                const auto error = GetLastError();
                if (rows && (found ? !rows->same(at, *out) : more || error != ERROR_NO_MORE_FILES)) {
                    disagree(cursor.at);
                    cursor.rows.reset();  // The rest of this search says nothing more.
                }
                SetLastError(error);
                return found;
            }
            if (more) rows->copy(at, out);
            else SetLastError(ERROR_NO_MORE_FILES);
            return more;
        }
        // `unused` tells that this was the last search after stop().
        BOOL close(HANDLE search, bool& unused) noexcept {
            auto& cursor = *of(search);
            if (!cursor.taken) {
                SetLastError(ERROR_INVALID_HANDLE);
                return FALSE;
            }
            const auto native = std::exchange(cursor.native, INVALID_HANDLE_VALUE);
            give(cursor);
            unused = stopping && !answers && idle();
            return native == INVALID_HANDLE_VALUE || FindClose(native);
        }
        Stats stats() const {
            std::lock_guard guard(lock);
            return {plugins.rows ? plugins.rows->size() : 0, reads, renewed, plugins.used, game.used, checked, different, late, microseconds, changed, cause};
        }
    };
}
