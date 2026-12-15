#ifdef STARTUP_STREAM_TEST
#include <Windows.h>
#include <cstring>
#else
#include "PCH.h"
#include "../suite/SuiteModules.h"
#include <SKSE/IAT.h>
#endif
#include "FileModel.h"
#include <io.h>
#include <cerrno>
#include <mutex>
#include <unordered_map>

namespace startup::suite::PluginFiles {
    namespace {
        using Tick = std::uint64_t;
        Tick now() noexcept {
            LARGE_INTEGER value{};
            QueryPerformanceCounter(&value);
            return value.QuadPart;
        }
        struct Errors {
            DWORD last{GetLastError()};
            int err{errno};
            unsigned long dos{_doserrno};
            ~Errors() { _doserrno = dos; errno = err; SetLastError(last); }
        };
        struct Cost {
            Tick count{}, ticks{};
            void record(Tick start, Tick end) noexcept { ++count; ticks += end - start; }
        };
        struct Stats {
            Cost open, read, seek, tell, close;
            Tick bytes{}, smallReads{}, failed{}, shortReads{}, seeks64{}, text{}, reused{};
        };
        Stats stages[2]{};
        std::size_t phase{};
        std::mutex guard;
        bool active{}, audit{}, mapped{};
        Tick transfers{}, transferred{}, advancedTicks{}, retired{};
        Tick nativeReads{}, nativeBytes{}, nativeSeeks{};
        Tick dropped{}, mismatches{}, faults{}, mappedBytes{}, checkedBytes{}, releases{}, positionChecks{};
        Cost mapping, copying, cleanup, confirmed;
        Tick frequency{};
        Tick us(Tick ticks) noexcept { return ticks * 1000000 / frequency; }

        // Retain the actual FILE*, but never own, move, or close its descriptor.
        // Replay only in audit mode, using a separate read-only view.
        struct File {
            Cursor cursor{};
            const unsigned char* view{};
            Tick calls{};
            bool retiredStream{};
            void map(FILE* f) noexcept {
                const auto begin = now();
                const auto fd = _fileno(f);
                if (fd < 0) { ++faults; return; }
                const auto handle = reinterpret_cast<HANDLE>(_get_osfhandle(fd));
                LARGE_INTEGER length{};
                if (handle == INVALID_HANDLE_VALUE || !GetFileSizeEx(handle, &length) || length.QuadPart <= 0) {
                    ++faults;
                    return;
                }
                const auto section = CreateFileMappingW(handle, nullptr, PAGE_READONLY, 0, 0, nullptr);
                if (!section) { ++faults; return; }
                view = static_cast<const unsigned char*>(MapViewOfFile(section, FILE_MAP_READ, 0, 0, 0));
                CloseHandle(section);
                if (!view) { ++faults; return; }
                cursor.length = length.QuadPart;
                mappedBytes += length.QuadPart;
                mapping.record(begin, now());
            }
            void release() noexcept {
                if (!view) return;
                const auto begin = now();
                if (UnmapViewOfFile(view)) ++releases;
                else ++faults;
                view = nullptr;
                cleanup.record(begin, now());
            }
            void check(FILE* f, std::int64_t expected) noexcept {
                const auto actual = _ftelli64(f);
                ++positionChecks;
                if (actual != expected || actual < 0) {
                    ++mismatches;
                    release();
                } else cursor.pos = actual;
            }
        };
        std::unordered_map<FILE*,File> files;
        // Buffer access is serialized by guard. Time the copy separately from
        // byte comparison and never use the game's output as scratch.
        unsigned char scratch[65536]{};
        bool identical(const unsigned char* data, const unsigned char* actual, std::size_t n) noexcept {
            __try {
                while (n) {
                    const auto size = std::min(n, sizeof(scratch));
                    const auto begin = now();
                    std::memcpy(scratch, data, size);
                    copying.record(begin, now());
                    if (std::memcmp(actual, scratch, size)) return false;
                    checkedBytes += size;
                    data += size;
                    actual += size;
                    n -= size;
                }
                return true;
            } __except (GetExceptionCode() == EXCEPTION_IN_PAGE_ERROR ?
                        EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) {
                ++faults;
                return false;
            }
        }

        template<class C>
        void opened(FILE* f, const C* name, const C* mode, Tick begin, Tick end) noexcept {
            Errors errors;
            if (!plugin(name)) return;
            std::lock_guard lock(guard);
            if (!active) return;
            auto& stats = stages[phase];
            stats.open.record(begin,end);
            if (!f) { ++stats.failed; return; }
            if (!binary(mode)) { ++stats.text; return; }
            try {
                auto [it, fresh] = files.try_emplace(f);
                if (!fresh) {
                    ++stats.reused;
                    it->second.release();
                    it->second = {};
                }
                if (audit) it->second.map(f);
            } catch (...) { ++dropped; }
        }
        template<class C, auto Open>
        errno_t openSecure(FILE** out, const C* name, const C* mode) {
            const auto begin = now();
            const auto error = Open(out, name, mode);
            opened(error || !out ? nullptr : *out, name, mode, begin, now());
            return error;
        }
        FILE* openPlain(const char* name, const char* mode) {
            const auto begin = now();
            auto* f = std::fopen(name, mode);
            opened(f, name, mode, begin, now());
            return f;
        }
        bool copyFromView(void* out, const unsigned char* in, std::size_t bytes) noexcept {
            __try {
                std::memcpy(out, in, bytes);
                return true;
            } __except (GetExceptionCode() == EXCEPTION_IN_PAGE_ERROR ?
                        EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) { return false; }
        }
        // Always take the CRT stream lock before the table mutex. The CRT
        // permits recursive entry on the owning thread.
        struct StreamLock {
            FILE* stream;
            explicit StreamLock(FILE* f) : stream(mapped || audit ? f : nullptr) {
                if (stream) _lock_file(stream);
            }
            ~StreamLock() { if (stream) _unlock_file(stream); }
            StreamLock(const StreamLock&) = delete;
        };
        // No virtual stream position. Even after a served read, unrelated
        // consumers can immediately use the same CRT stream without handoff.
        bool tryRead(void* out, std::size_t width, std::size_t count, FILE* f, Tick begin) {
            if (!out || !width || !count || !f) return false;
            Errors errors;
            std::lock_guard lock(guard);
            if (!active || faults || mismatches || dropped) return false;
            const auto it = files.find(f);
            if (it == files.end()) return false;
            auto& file = it->second;
            // Avoid creating and destroying a mapping for one-pass streams.
            // A short history is a reuse signal, not an assumed file size.
            if (file.retiredStream) return false;
            if (++file.calls <= warmupReads) return false;
            if (file.calls == warmupReads + 1) {
                const auto pos = _ftelli64(f);
                if (pos >= 0 && !std::feof(f) && !std::ferror(f)) {
                    file.map(f);
                    file.cursor.pos = pos;
                }
                return false;  // compare the first read of this view natively
            }
            if (!file.view || !((file.calls - warmupReads - 1) % 256)) return false;
            const auto n = file.cursor.bytes(width,count);
            if (!n || !*n || *n / width != count || std::feof(f) || std::ferror(f)) return false;
            const auto pos = file.cursor.pos;
            if (_ftelli64(f) != pos) {
                ++mismatches;
                file.release();
                return false;
            }
            const auto start = now();
            if (!copyFromView(out,file.view+pos,*n)) {
                ++faults;
                file.release();
                return false;
            }
            const auto copied = now();
            const auto next = pos + static_cast<std::int64_t>(*n);
            if (_fseeki64(f,next,SEEK_SET)) {
                ++faults;
                file.release();
                return false;
            }
            const auto end = now();
            file.cursor.pos = next;
            advancedTicks += end - copied;
            copying.record(start,copied);
            ++transfers;
            transferred += *n;
            auto& stats = stages[phase];
            stats.read.record(begin,end);
            stats.bytes += *n;
            if (*n <= 4096) ++stats.smallReads;
            return true;
        }
        int pushBack(int ch, FILE* f) {
            StreamLock stream(f);
            // A character pushed back need not match the byte on disk.
            {
                Errors errors;
                std::lock_guard lock(guard);
                const auto it = files.find(f);
                if (active && it != files.end() && !it->second.retiredStream) {
                    it->second.release();
                    it->second.retiredStream = true;
                    ++retired;
                }
            }
            return std::ungetc(ch,f);
        }
        std::size_t read(void* out, std::size_t width, std::size_t count, FILE* f) {
            StreamLock stream(f);
            const auto begin = now();
            if (mapped && tryRead(out,width,count,f,begin)) return count;
            const auto result = std::fread(out,width,count,f);
            const auto end = now();
            Errors errors;
            std::lock_guard lock(guard);
            if (!active) return result;
            const auto it = files.find(f);
            if (it == files.end()) return result;
            auto& stats = stages[phase];
            stats.read.record(begin,end);
            stats.bytes += result * width;
            if (result * width <= 4096) ++stats.smallReads;
            if (result != count) ++stats.shortReads;
            auto& file = it->second;
            if (!file.view) {
                ++nativeReads;
                nativeBytes += result * width;
            }
            if (file.view && width && count) {
                const auto bytes = file.cursor.bytes(width,count);
                if (!bytes || *bytes / width != result ||
                    (*bytes && !identical(file.view + file.cursor.pos,
                                          static_cast<const unsigned char*>(out), *bytes))) {
                    ++mismatches;
                    file.release();
                } else {
                    confirmed.record(begin,end);
                    file.check(f,file.cursor.pos + static_cast<std::int64_t>(*bytes));
                }
            }
            return result;
        }
        template<class Offset, auto Seek>
        int seek(FILE* f, Offset offset, int origin) {
            StreamLock stream(f);
            const auto begin = now();
            const auto result = Seek(f,offset,origin);
            const auto end = now();
            Errors errors;
            std::lock_guard lock(guard);
            if (!active) return result;
            const auto it = files.find(f);
            if (it == files.end()) return result;
            auto& stats = stages[phase];
            stats.seek.record(begin,end);
            if constexpr (sizeof(Offset) == 8) ++stats.seeks64;
            auto& file = it->second;
            if (!file.view) ++nativeSeeks;
            if (file.view) {
                const auto predicted = file.cursor.seek(offset,origin);
                if (result || !predicted) {
                    ++mismatches;
                    file.release();
                } else file.check(f,*predicted);
            }
            return result;
        }
        long tell(FILE* f) {
            StreamLock stream(f);
            const auto begin = now();
            const auto result = std::ftell(f);
            const auto end = now();
            Errors errors;
            std::lock_guard lock(guard);
            if (!active) return result;
            const auto it = files.find(f);
            if (it != files.end()) {
                stages[phase].tell.record(begin,end);
                if (it->second.view && result != it->second.cursor.pos) ++mismatches;
            }
            return result;
        }
        int close(FILE* f) {
            bool tracked = false;
            {
                Errors errors;
                std::lock_guard lock(guard);
                if (active) {
                    const auto it = files.find(f);
                    if (it != files.end()) {
                        it->second.release();
                        files.erase(it);
                        tracked = true;
                    }
                }
            }
            const auto begin = now();
            const auto result = std::fclose(f);
            const auto end = now();
            if (tracked) {
                Errors errors;
                std::lock_guard lock(guard);
                if (active) stages[phase].close.record(begin,end);
            }
            return result;
        }

#ifndef STARTUP_STREAM_TEST
        struct Import {
            const char* name;
            void* callback;
            void** entry{};
            void* original{};
            bool owned{};
            bool change(void* from, void* to) const noexcept {
                DWORD previous{}, ignored{};
                if (!VirtualProtect(entry,sizeof(*entry),PAGE_READWRITE,&previous)) return false;
                const auto before = InterlockedCompareExchangePointer(entry,to,from);
                if (!VirtualProtect(entry,sizeof(*entry),previous,&ignored)) ++faults;
                return before == from;
            }
        };
        Import imports[]{
            {"fopen_s",reinterpret_cast<void*>(&openSecure<char,::fopen_s>)},
            {"_wfopen_s",reinterpret_cast<void*>(&openSecure<wchar_t,::_wfopen_s>)},
            {"fopen",reinterpret_cast<void*>(&openPlain)},
            {"fread",reinterpret_cast<void*>(&read)},
            {"fseek",reinterpret_cast<void*>(&seek<long,::fseek>)},
            {"_fseeki64",reinterpret_cast<void*>(&seek<__int64,::_fseeki64>)},
            {"ftell",reinterpret_cast<void*>(&tell)},
            {"ungetc",reinterpret_cast<void*>(&pushBack)},
            {"fclose",reinterpret_cast<void*>(&close)}
        };
        bool restore() noexcept {
            bool ok = true;
            for (auto& i : imports) {
                if (!i.owned) continue;
                if (i.change(i.callback,i.original)) i.owned = false;
                else ok = false;
            }
            return ok;
        }
    }

    void start() {
        if (GetModuleHandleW(L"FasterSaveAndStartupLoading.dll")) {
            SKSE::log::info("FILES_SKIP duplicate=1");
            return;
        }
        std::lock_guard lock(guard);
        if (active) return;
        LARGE_INTEGER hz{};
        QueryPerformanceFrequency(&hz);
        frequency = hz.QuadPart;
        audit = settings().audit(Module::PluginFiles);
        mapped = !audit && settings().mappedReads;
        files.reserve(4096);
        const auto crt = GetModuleHandleW(L"ucrtbase.dll");
        for (auto& i : imports) {
            i.entry = SKSE::GetIATPtr<void*>("api-ms-win-crt-stdio-l1-1-0.dll",i.name);
            if (crt) i.original = reinterpret_cast<void*>(GetProcAddress(crt,i.name));
            if (!i.original || !i.entry || *i.entry != i.original) {
                SKSE::log::info("FILES_SKIP unavailable_or_owned={}",i.name);
                return;
            }
        }
        for (auto& i : imports) {
            if (!i.change(i.original,i.callback)) {
                const bool restored = restore();
                SKSE::log::error("FILES_SKIP interrupted={} restored={}",i.name,restored);
                return;
            }
            i.owned = true;
        }
        active = true;
        SKSE::log::info("FILES_START audit={} mapped={}",audit,mapped);
    }
    void input() {
        std::lock_guard lock(guard);
        phase = 1;
    }
    void finish() {
        std::lock_guard lock(guard);
        if (!active) return;
        active = false;
        const bool restored = restore();
        const auto remaining = files.size();
        for (auto& pair : files) {
            auto& file = pair.second;
            file.release();
        }
        files.clear();
        for (std::size_t i = 0; i < std::size(stages); ++i) {
            const auto& s = stages[i];
            SKSE::log::info("FILES_IO phase={} opens={} open_us={} reads={} read_us={} bytes={} seeks={} seek_us={} tells={} tell_us={} closed={} close_us={} failed={} short_reads={} small={} wide_seek={} text={} reused={}",
                i,s.open.count,us(s.open.ticks),s.read.count,us(s.read.ticks),s.bytes,
                s.seek.count,us(s.seek.ticks),s.tell.count,us(s.tell.ticks),s.close.count,
                us(s.close.ticks),s.failed,s.shortReads,s.smallReads,s.seeks64,s.text,s.reused);
        }
        SKSE::log::info("FILES_DONE restored={} remaining={} dropped={} mapped={} mapped_bytes={} map_us={} released={} unmap_us={} copy_us={} reads_checked={} checked_bytes={} position_checks={} different={} faults={}",
            restored,remaining,dropped,mapping.count,mappedBytes,us(mapping.ticks),releases,us(cleanup.ticks),
            us(copying.ticks),confirmed.count,checkedBytes,positionChecks,mismatches,faults);
        SKSE::log::info("FILES_READ served={} bytes={} advance_us={} retired={} native_reads={} native_bytes={} native_seeks={} warmup={}",
            transfers,transferred,us(advancedTicks),retired,nativeReads,nativeBytes,nativeSeeks,warmupReads);
#endif
    }
}
