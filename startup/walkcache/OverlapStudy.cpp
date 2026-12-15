// AE 1170 diagnostic only. All results come from the original call.
#include "PCH.h"
#include "OverlapStudy.h"
#include "OverlapCore.h"
#include "WalkAudit.h"
#include "../combo/MatchModule.h"
#include "../suite/SuiteMinHook.h"
#include <intrin.h>
#include <atomic>
#include <memory>

namespace startup::suite::OverlapStudy {
    using namespace overlap;
    using Clock = std::chrono::steady_clock;
    using Hash = std::array<unsigned char, 32>;
    struct Prefix {
        unsigned char* input;
        U available, read;
        unsigned char* output;
        U capacity, written;
    };
    static_assert(sizeof(Prefix) == 32 && offsetof(Prefix, output) == 16);
    using Decode = int(*)(void*, int);
    using Seek = bool(*)(void*, bool);
    struct Record {
        Q utc, ns, hashNs;
        U tid, route, n, capacity, consumed, produced, status, flush;
        Hash src, dst;
    };
    struct Request {
        Path path;
        Q ns, utc;
        U tid, error, match, cwd;
    };
    static_assert(sizeof(Record) == 120 && sizeof(Request) == 88);
    constexpr U maxFiles = 65536, maxRecords = 524288;
    struct State {
        Watch watches[4];
        std::string data;
        std::unique_ptr<Record[]> records{new Record[maxRecords]};
        std::unique_ptr<Request[]> requests{new Request[maxFiles]};
        std::atomic_uint files{}, calls{}, failures{}, writers{}, seeks{};
        std::atomic_bool active{}, searching{};
        Q begin{}, walked{}, input{}, source{}, markerBefore{}, markerAfter{};
        U roots{}, loader{};
        bool pathHook{}, decodeHook{}, modexHooks{};
    };
    State* state{};
    std::uintptr_t base{};
    Decode engine{}, internal{};
    Seek seek{};
    thread_local bool inModex{};
    std::array<void*, 2> targets{};
    Q now() noexcept {
        FILETIME v;
        GetSystemTimePreciseAsFileTime(&v);
        return (Q(v.dwHighDateTime) << 32) | v.dwLowDateTime;
    }
    Q nanos(Clock::time_point start) noexcept {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
    }
    struct Writer {
        Writer() { ++state->writers; }
        ~Writer() { --state->writers; }
    };
    bool digest(unsigned char* p, U size, Hash& out) noexcept {
        return p && size && BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, p, size, out.data(), 32) == 0;
    }
    int observe(void* stream, int flush, Decode native, U route) {
        Writer guard;
        auto& s = *state;
        if (!s.active || !stream) return native(stream, flush);
        const auto index = s.calls++;
        if (index >= maxRecords) return native(stream, flush);
        auto& r = s.records[index];
        r = {};
        auto last = GetLastError();
        Prefix v;
        std::memcpy(&v, stream, sizeof(v));
        r.tid = GetCurrentThreadId();
        r.route = route;
        r.n = v.available;
        r.capacity = v.capacity;
        r.flush = flush;
        auto start = Clock::now();
        if (!digest(v.input, v.available, r.src)) ++s.failures;
        r.hashNs = nanos(start);
        r.utc = now();
        SetLastError(last);
        start = Clock::now();
        const auto code = native(stream, flush);
        r.ns = nanos(start);
        last = GetLastError();
        r.status = code;
        Prefix end;
        std::memcpy(&end, stream, sizeof(end));
        r.consumed = v.available-end.available;
        r.produced = v.capacity-end.capacity;
        start = Clock::now();
        if (r.produced > v.capacity || !digest(v.output, r.produced, r.dst)) ++s.failures;
        r.hashNs += nanos(start);
        SetLastError(last);
        return code;
    }
    int decode(void* stream, int flush) { return observe(stream, flush, engine, inModex ? 1 : 0); }
    int inflate(void* stream, int flush) { return observe(stream, flush, internal, 2); }
    bool nextForm(void* file, bool skip) {
        struct Scope {
            bool previous{inModex};
            ~Scope(){ inModex = previous; }
        } scope;
        inModex = true;
        ++state->seeks;
        return seek(file, skip);
    }
    // Record only the process CWD category at call time. classify() examines
    // the request separately and does not resolve relative names against the CWD.
    U cwdClass() {
        char buf[MAX_PATH]{};
        const auto n = GetCurrentDirectoryA(MAX_PATH, buf);
        if (!n || n >= MAX_PATH) return 4;
        auto cwd = canonical(buf);
        if (!cwd.ends_with('\\')) cwd.push_back('\\');
        if (cwd == state->data) return 2;
        return cwd+"DATA\\" == state->data ? 1 : 3;
    }
    HANDLE WINAPI first(LPCSTR path, LPWIN32_FIND_DATAA out) {
        if (reinterpret_cast<std::uintptr_t>(_ReturnAddress()) != base+0x1c6db7 || !state->searching)
            return FindFirstFileA(path, out);
        Writer guard;
        if (!state->searching) return FindFirstFileA(path, out);
        auto prior = GetLastError();
        U cwd{};
        try { cwd = cwdClass(); } catch (...) { ++state->failures; }
        const auto utc = now();
        SetLastError(prior);
        auto start = Clock::now();
        auto h = FindFirstFileA(path, out);
        auto last = GetLastError();
        auto elapsed = nanos(start);
        const auto i = state->files++;
        if (i < maxFiles) {
            try {
                state->requests[i] = {classify(path ? path : "", state->data), elapsed, utc, GetCurrentThreadId(),
                    h == INVALID_HANDLE_VALUE ? last : 0u, 0, cwd};
            } catch (...) { ++state->failures; }
        }
        SetLastError(last);
        return h;
    }
    walk_study::Import search{"FindFirstFileA", (void*)first};
    bool installEngine() {
        using modules::directCall;
        auto& t = SKSE::GetTrampoline();
        if (t.capacity() - t.allocated_size() < 16 || !GetModuleHandleW(L"FastDecompressSkyrim.dll")) return false;
        const auto reader = base+0x1c9790, call = reader+0x211;
        auto pin = [](std::uintptr_t p, size_t n){ return key({reinterpret_cast<const char*>(p), n}); };
        if (REL::ID(14032).address() != reader || REL::ID(56875).address() != base+0xa7b340 ||
            pin(reader,56) != 0xa5a4af6ac27f6ba2ULL || pin(reader+0x1a0,0x95) != 0xd3e8f64f0b74a5feULL ||
            !directCall(reader+0x1df,base+0xa7cdd0) || !directCall(call,base+0xa7b340) ||
            !directCall(reader+0x22d,base+0xa7cbe0)) return false;
        engine = reinterpret_cast<Decode>(base+0xa7b340);
        // Keep forwarding through the original entry (including the installed decompressor).
        t.write_call<5>(call, decode);
        return true;
    }
    bool installModex() {
        auto mod = modules::confirmed(L"Modex.dll", "F8DC4AF473B89131EECBDBE1FF19E33149B22FF73FCBB035FE5BBCE0DD4BD712",
            0x1cd2f0, 0xc0, "CAC5EFE487FD32CD6F66260F51CFDFDB2020D697495285797FB4EAAC2A1A18D4");
        if (!mod || !modules::directCall(mod+0x9949c,mod+0x1cd2f0) ||
            modules::sha256({reinterpret_cast<const unsigned char*>(mod+0x1bdc30),0x1894}) !=
            "C9578F53E2B295CD6AE3C1506A5AB964428E7C4F77055B4C1BC5B900CD1FEFB8") return false;
        targets = {reinterpret_cast<void*>(mod+0x1cd2f0), reinterpret_cast<void*>(mod+0x1bdc30)};
        return SuiteMinHook::initialize() == MH_OK &&
            MH_CreateHook(targets[0], (void*)nextForm, (void**)&seek) == MH_OK &&
            MH_CreateHook(targets[1], (void*)inflate, (void**)&internal) == MH_OK &&
            SuiteMinHook::enableTargets(targets) == MH_OK;
    }
    Q marker() noexcept {
        WIN32_FILE_ATTRIBUTE_DATA data{};
        if (!GetFileAttributesExW(L"Data\\textures\\OverlapStudy15.tmp", GetFileExInfoStandard, &data)) return 0;
        auto v = data.ftLastWriteTime;
        return Q(v.dwHighDateTime) << 32 | v.dwLowDateTime;
    }
    void prepare() {
        char path[MAX_PATH]{};
        auto n = GetModuleFileNameA(nullptr,path,MAX_PATH);
        if (!n || n >= MAX_PATH || !strrchr(path,'\\')) return;
        strrchr(path,'\\')[1] = 0;
        state = new State;
        auto& s = *state;
        base = REL::Module::get().base();
        s.data = canonical(std::string(path)+"Data\\");
        auto game = std::filesystem::path(path);
        auto instance = game.parent_path().parent_path();
        s.watches[0].start((game/L"Data").c_str());
        s.watches[1].start((game/L"Data/textures").c_str());
        s.watches[2].providerTree = true;
        s.watches[2].start((instance/L"mods").c_str());
        s.watches[3].start((instance/L"overwrite").c_str());
        s.begin = now();
        s.markerBefore = marker();
        walk_study::prepare(true);
    }
    void post() { if (state) walk_study::install(); }
    void rootEnd() noexcept {
        if (++state->roots != 8) return;
        state->walked = now();
        for (auto& w : state->watches) w.drain(0);
    }
    void input() {
        if (!state) return;
        auto& s = *state;
        s.input = now();
        walk_study::restore();
        for (auto& w : s.watches) w.drain(1);
        search.slot = SKSE::GetIATPtr<void*>(reinterpret_cast<REX::W32::HMODULE>(base), "KERNEL32.dll", search.name);
        search.original = (void*)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), search.name);
        s.searching = true;
        s.pathHook = search.slot && search.original && *search.slot == search.original && search.change(true);
        s.active = true;
        s.decodeHook = installEngine();
        s.modexHooks = installModex();
        SKSE::log::info("OVERLAP_START path={} engine={} modex={} marker={}",int(s.pathHook),int(s.decodeHook),
                        int(s.modexHooks),int(s.markerBefore != 0));
    }
    void source() noexcept {
        if (!state) return;
        auto& s = *state;
        s.source = now();
        s.loader = GetCurrentThreadId();
        s.searching = false;
        s.markerAfter = marker();
        for (auto& w : s.watches) { w.drain(2); w.close(); }
    }
    void finish() {
        if (!state) return;
        auto& s = *state;
        s.active = s.searching = false;
        const bool restored = search.attached && search.change(false);
        const auto status = s.modexHooks ? SuiteMinHook::disableTargets(targets) : MH_ERROR_NOT_CREATED;
        Tree tree;
        bool ok = s.source && !s.writers && s.files <= maxFiles && s.calls <= maxRecords &&
            walk_study::run && walk_study::run->restored && tree.build(walk_study::run->live,s.data);
        if (ok) {
            for (U i = 0; i < s.files; ++i) s.requests[i].match = tree.match(s.requests[i].path);
            const std::filesystem::path log{L"G:/skyrim-build/SkyrimStartup/overlap15"};
            {
                std::ofstream out(log / ("Overlap15-"+std::to_string(s.begin)+".bin"),std::ios::binary | std::ios::noreplace);
                out.write(reinterpret_cast<const char*>(s.requests.get()),s.files*sizeof(Request));
                out.write(reinterpret_cast<const char*>(s.records.get()),s.calls*sizeof(Record));
                out.close();
                ok = out.good();
            }
            s.requests.reset();
            s.records.reset();
        }
        SKSE::log::info("OVERLAP_END saved={} restored={} disable={} failed={} loader={} roots={} dirs={} leaves={} files={} calls={} seeks={} begin={} walked={} input={} source={} mapped={}",
            int(ok),int(restored),int(status),s.failures.load(),s.loader,s.roots,tree.dirs.size(),tree.files.size(),
            s.files.load(),s.calls.load(),s.seeks.load(),s.begin,s.walked,s.input,s.source,
            int(s.markerBefore && s.markerAfter && s.markerAfter != s.markerBefore));
        for (U i = 0; i < 4; ++i) {
            auto& w = s.watches[i];
            w.close();
            SKSE::log::info("OVERLAP_WATCH id={} error={} lost={} walk={} gap={} input={} names={} marker0={} marker1={} marker2={} roots0={} roots1={} roots2={}",
                i,w.error,w.lost,w.count[0],w.count[1],w.count[2],w.names[0]+w.names[1]+w.names[2],
                w.marker[0],w.marker[1],w.marker[2],w.covered[0],w.covered[1],w.covered[2]);
        }
        walk_study::report();
    }
}
