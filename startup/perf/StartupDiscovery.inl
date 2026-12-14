// Included inside namespace Parsing. No game, form or animation work on this worker.
namespace Discovery
{
    namespace fs = std::filesystem;
    using Clock = std::chrono::steady_clock;
    inline auto elapsed(Clock::time_point start)
    {
        return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start).count();
    }

    struct Snapshot {
        fs::path base;
        std::vector<fs::directory_entry> roots;
        size_t files{}, dirs{};
        int64_t ms{};
    };

    inline Snapshot scan(const fs::directory_entry& start)
    {
        const auto begin = Clock::now();
        Snapshot s{};
        s.base = fs::absolute(start.path());
        for (fs::recursive_directory_iterator it(start), end; it != end; ++it) {
            const auto& item = *it;
            // Windows directory_entry already carries the directory attributes.
            // For symlinks, use the same target query as the original.
            if (!item.is_directory()) {
                ++s.files;
                continue;
            }
            ++s.dirs;
            if (!IsPathValid(item.path())) {
                it.disable_recursion_pending();
                continue;
            }
            const auto stem = item.path().stem().string();
            if (Utils::CompareStringsIgnoreCase(stem, "openanimationreplacer"sv) ||
                Utils::CompareStringsIgnoreCase(stem, "dynamicanimationreplacer"sv)) {
                s.roots.push_back(item);
                it.disable_recursion_pending();
            }
        }
        if (s.base != fs::absolute(start.path())) throw std::runtime_error("changed current directory");
        s.ms = elapsed(begin);
        return s;
    }

    struct Pending {
        std::mutex mutex;
        std::future<Snapshot> task;
        bool started{};
    };

    // Process lifetime. Avoid joining a worker under the Windows loader lock
    // if the game exits before DataLoaded. get() releases its state normally.
    inline Pending& pending()
    {
        static auto* work = new Pending;
        return *work;
    }

    inline std::optional<Snapshot> consume(const fs::directory_entry& start)
    {
        std::future<Snapshot> task;
        {
            auto& work = pending();
            std::scoped_lock lock(work.mutex);
            work.started = true;
            task = std::move(work.task);
        }
        if (!task.valid()) return {};
        try {
            const auto begin = Clock::now();
            auto s = task.get();
            if (s.base != fs::absolute(start.path()) || s.roots.empty()) return {};
            uint64_t fingerprint = 14695981039346656037ULL;
            for (const auto& e : s.roots) {
                if (!Utils::IsDirectory(e)) return {};
                for (auto c : e.path().native()) fingerprint = (fingerprint ^ static_cast<uint16_t>(c)) * 1099511628211ULL;
                fingerprint *= 1099511628211ULL;
            }
            logger::info("OARD1 {} {} {} {} {} {}", s.dirs, s.files, s.roots.size(), s.ms, elapsed(begin), fingerprint);
            return s;
        } catch (...) {
            return {};
        }
    }
}

void BeginDiscovery()
{
    try {
        auto& work = Discovery::pending();
        std::scoped_lock lock(work.mutex);
        if (work.started || StartupBatch::reference()) return;
        work.started = true;
        work.task = std::async(std::launch::async, [] {
            return Discovery::scan(std::filesystem::directory_entry("data\\meshes\\"));
        });
    } catch (...) {
        logger::warn("OAR discovery unavailable, retaining original traversal");
    }
}
