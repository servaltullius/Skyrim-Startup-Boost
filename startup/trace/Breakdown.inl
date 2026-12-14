// Included in Plugin.cpp's anonymous namespace for the optional profiling build.
// No extra IO is performed on behalf of the game.
namespace Breakdown
{
    struct Usage
    {
        std::uint64_t kernel{}, user{}, reads{}, bytes{}, cycles{};
        static Usage get() noexcept
        {
            FILETIME created{}, ended{}, kernel{}, user{};
            IO_COUNTERS counters{};
            ULONG64 cycles{};
            if (!GetThreadTimes(GetCurrentThread(), &created, &ended, &kernel, &user) ||
                !GetProcessIoCounters(GetCurrentProcess(), &counters) ||
                !QueryThreadCycleTime(GetCurrentThread(), &cycles)) {
                ++failures;
            }
            const auto ticks = [](FILETIME t) {
                return (std::uint64_t{t.dwHighDateTime} << 32) | t.dwLowDateTime;
            };
            return { ticks(kernel), ticks(user), counters.ReadOperationCount,
                     counters.ReadTransferCount, cycles };
        }
        void write(std::ostream& out) const
        {
            out << '\t' << kernel << '\t' << user << '\t' << reads << '\t' << bytes << '\t' << cycles;
        }
    };

    // A child timer counts only a direct transition into the monitored set.
    // Descendants of this child remain included in it, not added again.
    struct Child
    {
        const char* tag{};
        std::uint64_t count{};
        Stamp ns{};
    };

    struct World
    {
        RE::FormID id;
        Usage before, after;
        Stamp start, end;
        using Counts = std::array<std::size_t, 5>;
        Counts initial, final;
        std::array<Child, 512> children{};
        struct Cell { RE::FormID id; Stamp time; bool persistent; };
        std::vector<Cell> cells;
#if defined(TRACE_CELLS)
        const RE::TESWorldSpace* activeWorld{};
        struct Extra {
            RE::FormID id{};
            std::size_t refs{}, objects{}, largeBefore{}, largeAfter{}, calls{};
            Stamp childNs{};
        };
        std::vector<Extra> details;
        std::array<Child, 512> descendants{};
#endif
        const RE::TESObjectCELL* persistent{};
        static Counts counts(const RE::TESWorldSpace* w)
        {
            return { w->cellMap.size(), w->fixedPersistentRefMap.size(),
                     w->largeRefData.cellFormIDMap.size(), w->largeRefData.formIDCellMap.size(),
                     w->largeRefData.cellFormIDMapFiltered.size() };
        }
    };
    thread_local World* current{};
#if defined(TRACE_CELLS)
    struct InsideCell { World* world; World::Extra extra; };
    thread_local InsideCell* inCell{};
    struct Descendant
    {
        InsideCell* owner;
        Child& group;
        Stamp begin;
        Descendant(RE::FormType type, const char* tag, bool init) :
            owner(inCell), group(owner->world->descendants[2*static_cast<std::uint8_t>(type)+init])
        {
            inCell = nullptr;
            group.tag = tag;
            begin = now();
        }
        ~Descendant()
        {
            const auto duration = now()-begin;
            ++group.count;
            group.ns += duration;
            ++owner->extra.calls;
            owner->extra.childNs += duration;
            inCell = owner;
        }
    };
#endif
    struct ChildScope
    {
        World* parent;
        Child& child;
        Stamp start;
        bool cell{}, persistent{};
        RE::FormID id{};
#if defined(TRACE_CELLS)
        InsideCell detail{};
#endif
        template <class T>
        ChildScope(RE::FormType type, const char* tag, bool init, T* self) :
            parent(current), child(current->children[2 * static_cast<std::uint8_t>(type) + init])
        {
            current = nullptr;
            child.tag = tag;
            if constexpr (std::is_same_v<T, RE::TESObjectCELL>) {
                cell = init;
                id = self->GetFormID();
                persistent = self == parent->persistent;
#if defined(TRACE_CELLS)
                if (cell) {
                    detail.world = parent;
                    detail.extra.id = id;
                    const auto& data = self->GetRuntimeData();
                    detail.extra.refs = data.references.size();
                    detail.extra.objects = data.objectList.size();
                    detail.extra.largeBefore = parent->activeWorld->largeRefData.formIDCellMap.size();
                    inCell = &detail;
                }
#endif
            }
            start = now();
        }
        ~ChildScope()
        {
            const auto elapsed = now() - start;
            child.ns += elapsed;
            ++child.count;
            if (cell) {
#if defined(TRACE_CELLS)
                inCell = nullptr;
                detail.extra.largeAfter = parent->activeWorld->largeRefData.formIDCellMap.size();
                try { parent->details.push_back(detail.extra); }
                catch (...) { ++failures; }
#endif
                try { parent->cells.push_back({id,elapsed,persistent}); }
                catch (...) { ++failures; }
            }
            current = parent;
        }
    };

    // Captured on the actual record-loading thread. The process counters
    // include concurrent work; thread CPU counters do not.
    Usage initial, first;
    Stamp firstNs{};
    std::atomic_bool beforeForms{};
    std::uint32_t firstThread{};
    std::deque<World> worlds;
    std::mutex worldLock;
    std::shared_mutex live;

#include "LookupRows.inl"

    void beginRecord()
    {
        if (!beforeForms.load(std::memory_order_relaxed) || !beforeForms.exchange(false)) return;
        std::shared_lock capture(live);
        if (!enabled.load()) return;
        firstNs = now();
        if (stopLookup) stopLookup();
        first = Usage::get();
        firstThread = GetCurrentThreadId();
    }

    template <class Fn>
    void world(RE::TESWorldSpace* self, Fn init)
    {
        std::shared_lock capture(live);
        if (!enabled.load()) return init(self);
        World* w{};
        try {
            std::lock_guard lock(worldLock);
            w = &worlds.emplace_back();
        } catch (...) { ++failures; }
        if (!w) return init(self);
        w->id = self->GetFormID();
        w->persistent = self->persistentCell;
#if defined(TRACE_CELLS)
        w->activeWorld = self;
#endif
        w->initial = World::counts(self);
        w->before = Usage::get();
        current = w;
        w->start = now();
        init(self);
        w->end = now();
        current = nullptr;
        w->persistent = nullptr;
#if defined(TRACE_CELLS)
        w->activeWorld = nullptr;
#endif
        w->after = Usage::get();
        w->final = World::counts(self);
    }

    using namespace RE::BSResource;
    struct Event
    {
        Stamp begin, end;
        std::uint64_t request, actual;
        std::uint32_t file;
        int error;
        char source, operation;
        unsigned calls{}, tiny{};
        Stamp sum{}, peak{};
    };
    struct Reader
    {
        std::uint32_t tid = GetCurrentThreadId();
        std::map<std::string, std::uint32_t, std::less<>> paths;
        decltype(paths)::iterator last = paths.end();
        std::deque<Event> entries;
        std::unordered_map<std::uint64_t, Event*> lastBin;
    };
    std::mutex readersLock;
    std::deque<Reader> readers;
    std::atomic_uint recorded{};
    thread_local bool inIO{};
    struct IOscope
    {
        IOscope() { inIO = true; }
        ~IOscope() { inIO = false; }
    };
    Reader* attachReader()
    {
        std::lock_guard lock(readersLock);
        return &readers.emplace_back();
    }
    void record(const RE::BSResource::Stream* self, Event e) noexcept
    {
        try {

            RE::BSFixedString name;
            const bool named = self->DoGetName(name);
            const std::string_view path = named ? std::string_view(name) : std::string_view{};
            std::shared_lock capture(live);
            if (!enabled.load()) { ++failures; return; }
            static thread_local auto* local = attachReader();
            auto& it = local->last;
            if (it == local->paths.end() || it->first != path) {
                it = local->paths.find(path);
                if (it == local->paths.end()) {
                    it = local->paths.emplace(path, static_cast<unsigned>(local->paths.size()+1)).first;
                }
            }
            e.file = it->second;
            const auto key = (std::uint64_t{e.file} << 32) |
                             (static_cast<unsigned>(e.source) << 24) |
                             (static_cast<unsigned>(e.operation) << 16) |
                             static_cast<std::uint16_t>(e.error);
            auto& batch = local->lastBin[key];
            const auto elapsed = e.end - e.begin;
            const unsigned tiny = e.operation=='R' && e.request<=4;
            if (!batch || e.end-batch->begin > 2'000'000) {
                if (recorded.fetch_add(1, std::memory_order_relaxed)>=600000) {
                    ++failures;
                    return;
                }
                e.calls = 1;
                e.tiny = tiny;
                e.sum = e.peak = elapsed;
                batch = &local->entries.emplace_back(e);
            } else {
                batch->end = e.end;
                batch->request += e.request;
                batch->actual += e.actual;
                batch->sum += elapsed;
                batch->peak = std::max(batch->peak, elapsed);
                batch->tiny += tiny;
                ++batch->calls;
            }
        } catch (...) { ++failures; }
    }

    template <class T, char Label>
    struct Resource
    {
        static inline ErrorCode (*open)(T*);
        static inline ErrorCode (*read)(const T*, void*, std::uint64_t, std::uint64_t&);
        static ErrorCode opening(T* self)
        {
            if (!beforeForms.load() || inIO) return open(self);
            IOscope scope;
            const auto start = now();
            const auto result = open(self);
            record(self, {start, now(), 0, 0, 0, static_cast<int>(result), Label, 'O'});
            return result;
        }
        static ErrorCode reading(const T* self, void* buffer, std::uint64_t size, std::uint64_t& done)
        {
            if (!beforeForms.load() || inIO) return read(self, buffer, size, done);
            IOscope scope;
            const auto start = now();
            const auto result = read(self, buffer, size, done);
            record(self, {start, now(), size, result == ErrorCode::kNone ? done : 0, 0,
                          static_cast<int>(result), Label, 'R'});
            return result;
        }
        static void install()
        {
            // CommonLib BSResource::StreamBase::DoOpen and Stream::DoRead.
            REL::Relocation<std::uintptr_t> table{ T::VTABLE[0] };
            open = reinterpret_cast<decltype(open)>(table.write_vfunc(1, opening));
            read = reinterpret_cast<decltype(read)>(table.write_vfunc(6, reading));
        }
    };

    void install()
    {
        Resource<LooseFileStream, 'L'>::install();
        Resource<ArchiveStream, 'A'>::install();
        Resource<CompressedArchiveStream, 'C'>::install();
    }
    void begin()
    {
        startLookup();
        initial = Usage::get();
        beforeForms.store(true);
    }
    void dump()
    {
        beforeForms.store(false);
        std::unique_lock settled(live, std::try_to_lock);
        if (!settled) { ++failures; return; }
        std::ostringstream out;
        out << "FIRST\t" << firstThread << '\t' << firstNs;
        initial.write(out);
        first.write(out);
        out << '\n';
        {
            std::lock_guard lock(worldLock);
            for (const auto& w : worlds) {
                out << "WORLD\t" << w.id << '\t' << w.start << '\t' << w.end;
                w.before.write(out);
                w.after.write(out);
                for (const auto& counts : {w.initial, w.final})
                    for (auto n : counts) out << '\t' << n;
                out << '\n';
                for (unsigned i=0; i<w.children.size(); ++i) {
                    const auto& c = w.children[i];
                    if (c.count) out << "CHILD\t" << w.id << '\t' << c.tag << '\t' << i%2 << '\t'
                                     << c.count << '\t' << c.ns << '\n';
                }
                for (const auto& c : w.cells)
                    out << "CELL\t" << w.id << '\t' << c.id << '\t' << c.time << '\t' << c.persistent << '\n';
#if defined(TRACE_CELLS)
                for (const auto& c : w.details)
                    out << "EXTRA\t" << w.id << '\t' << c.id << '\t' << c.refs << '\t' << c.objects
                        << '\t' << c.largeBefore << '\t' << c.largeAfter << '\t' << c.calls << '\t' << c.childNs << '\n';
                for (unsigned i=0; i<w.descendants.size(); ++i) {
                    const auto& c = w.descendants[i];
                    if (c.count) out << "DESC\t" << w.id << '\t' << c.tag << '\t' << i%2 << '\t'
                                     << c.count << '\t' << c.ns << '\n';
                }
#endif
            }
        }
        {
            std::lock_guard lock(readersLock);
            for (const auto& r : readers) {
                out << "READER\t" << r.tid << '\n';
                for (const auto& [name,id] : r.paths) {
                    out << "PATH\t" << id << '\t';
                    constexpr char hex[] = "0123456789abcdef";
                    for (const unsigned char c : name) out << hex[c>>4] << hex[c&15];
                    out << '\n';
                }
                for (const auto& e : r.entries)
                    out << "IO\t" << e.operation << '\t' << e.source << '\t' << e.file << '\t'
                        << e.begin << '\t' << e.end << '\t' << e.request << '\t' << e.actual
                        << '\t' << e.error << '\t' << e.calls << '\t' << e.sum << '\t'
                        << e.peak << '\t' << e.tiny << '\n';
            }
        }
        lookupRows(out);
        SKSE::log::info("DETAIL2\n{}DONE\t{}", std::move(out).str(), recorded.load());
    }
}
