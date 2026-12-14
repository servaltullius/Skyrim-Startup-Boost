#include "PCH.h"
#include "CRC.h"
#include "Guard.h"

#ifdef PAGE_EXECUTE_READWRITE
#  undef PAGE_EXECUTE_READWRITE
#endif

namespace
{
    using namespace FastCRC;
    namespace win = REX::W32;
    namespace logger = SKSE::log;
    constexpr char name[] = "SkyrimFastCRC";
    constexpr REL::Version version{ 1, 0, 0, 0 };
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;

    struct Hook
    {
        std::uintptr_t address{};
        std::uint64_t installed{};

        bool active() const noexcept
        {
            return installed && std::memcmp(reinterpret_cast<void*>(address), &installed, 8) == 0;
        }

        // Both Skyrim entries start on a 32-byte boundary. Publish just one
        // complete instruction in a single aligned exchange, after the relay
        // is ready. Never replace another plugin's changed entry on rollback.
        bool exchange(std::uint64_t from, std::uint64_t to) const
        {
            auto* entry = reinterpret_cast<std::int64_t*>(address);
            std::uint32_t old{};
            if (!win::VirtualProtect(entry, 8, win::PAGE_EXECUTE_READWRITE, &old)) {
                return false;
            }
            const auto prev = _InterlockedCompareExchange64(entry, std::bit_cast<std::int64_t>(to),
                                                           std::bit_cast<std::int64_t>(from));
            std::uint32_t discarded{};
            const bool restored = win::VirtualProtect(entry, 8, old, &discarded);
            const bool flushed = win::FlushInstructionCache(win::GetCurrentProcess(), entry, 8);
            if (!restored || !flushed) {
                logger::error("Entry protection restored={}, cache flushed={}", restored, flushed);
            }
            return std::bit_cast<std::uint64_t>(prev) == from;
        }
    };

    Hook hook32, hook64;

    template <class Key>
    bool validate(Function<Key> function)
    {
        const auto check = [function](Key key) {
            const auto expected = hash(key);
            std::uint32_t output[3]{ 0x12345678u, ~expected, 0x87654321u };
            const auto result = function(&output[1], key);
            return expected == result && output[1] == expected &&
                   output[0] == 0x12345678u && output[2] == 0x87654321u;
        };
        // Cover every byte position and value, then exercise mixed inputs.
        for (std::size_t i = 0; i < sizeof(Key); ++i) {
            for (Key byte = 0; byte < 256; ++byte) {
                if (!check(byte << (8 * i))) {
                    return false;
                }
            }
        }
        std::uint64_t state = 1170;
        for (int i = 0; i < 4096; ++i) {
            state = state * 6364136223846793005ull + 1;
            if (!check(static_cast<Key>(state))) {
                return false;
            }
        }
        return check(~Key{ 0 });
    }

    // Opt-in at launch only. Time the identical engine entry point before and
    // after redirection, including the SKSE relay. No counters on the hot path.
    template <bool dependent, class Key>
    double measure(Function<Key> function)
    {
        using clock = std::chrono::steady_clock;
        constexpr int count = 131072;
        std::array<double, 11> runs{};
        for (auto& ns : runs) {
            std::uint32_t value{};
            Key key = 0;
            const auto start = clock::now();
            for (int i = 0; i < count; ++i) {
                key += static_cast<Key>(0x9E3779B97F4A7C15ull);
                if constexpr (dependent) {
                    key ^= value;
                }
                function(&value, key);
            }
            ns = std::chrono::duration<double, std::nano>(clock::now() - start).count() / count;
        }
        std::ranges::sort(runs);
        return runs[runs.size() / 2];
    }

    template <class Key>
    void install(const Target& target, Hook& hook, bool benchmark)
    {
        constexpr unsigned bits = sizeof(Key) * 8;
        static const auto address = REL::ID(target.id).address();
        const auto& module = REL::Module::get();
        const auto text = module.segment(REL::Segment::textx);
        const auto rva = address - module.base();
        const auto* code = reinterpret_cast<const std::uint8_t*>(address);
        if (rva != target.rva || address < text.address() ||
            address + target.size > text.address() + text.size() ||
            !matches(target, rva, { code, target.size })) {
            logger::warn("{}-bit skipped: unexpected location or modified function (ID {})", bits, target.id);
            return;
        }

        const auto fn = reinterpret_cast<Function<Key>>(address);
        if (!validate(fn)) {
            logger::warn("{}-bit skipped: original function disagrees with optimized CRC", bits);
            return;
        }
        const double original = benchmark ? measure<false>(fn) : 0.0;
        const double originalChain = benchmark ? measure<true>(fn) : 0.0;

        // SKSE owns this memory for the lifetime of the game. Prepare the
        // entire standard 14-byte indirect jump before publishing the branch.
        constexpr std::size_t relaySize = 14;
        const auto pool = SKSE::GetTrampolineInterface();
        auto* relay = pool ? static_cast<std::uint8_t*>(pool->AllocateFromBranchPool(relaySize)) : nullptr;
        const auto jump = branch(address, reinterpret_cast<std::uintptr_t>(relay));
        if (!relay || !jump) {
            logger::warn("{}-bit skipped: no reachable SKSE branch pool space", bits);
            return;
        }
        std::array<std::uint8_t, relaySize> stub{ 0xFF, 0x25 };
        const Function<Key> destination = &compute<Key>;
        std::memcpy(stub.data() + 6, &destination, sizeof(destination));
        std::memcpy(relay, stub.data(), stub.size());
        hook.address = address;
        if (!win::FlushInstructionCache(win::GetCurrentProcess(), relay, stub.size()) ||
            !matches(target, rva, { code, target.size }) ||
            !hook.exchange(originalEntry, *jump)) {
            logger::warn("{}-bit skipped: entry changed or could not install", bits);
            return;
        }

        hook.installed = *jump;
        if (!hook.active() || !validate(fn)) {
            const bool undone = hook.exchange(*jump, originalEntry);
            logger::error("{}-bit verification failed, restored={}", bits, undone);
            hook.installed = 0;
            return;
        }
        logger::info("{}-bit active, ID={}, checks per path={}", bits, target.id, sizeof(Key) * 256 + 4097);
        if (benchmark) {
            const double after = measure<false>(fn);
            const double afterChain = measure<true>(fn);
            logger::info("{}-bit independent keys median ns/call, original={:.3f}, patched={:.3f}, ratio={:.2f}x",
                         bits, original, after, original / after);
            logger::info("{}-bit dependent keys median ns/call, original={:.3f}, patched={:.3f}, ratio={:.2f}x",
                         bits, originalChain, afterChain, originalChain / afterChain);
        }
    }

    void onMessage(SKSE::MessagingInterface::Message* message)
    {
        using M = SKSE::MessagingInterface;
        if (message->type == M::kPostPostLoad) {
            std::error_code ec;
            const bool benchmark = std::filesystem::is_regular_file(
                "Data/SKSE/Plugins/SkyrimFastCRC.benchmark", ec);
            // On short independent keys the extra dispatch may cost more
            // than slicing saves. Keep that path opt-in, even when timing.
            if (std::filesystem::is_regular_file("Data/SKSE/Plugins/SkyrimFastCRC.enable32", ec)) {
                install<std::uint32_t>(key32, hook32, benchmark);
            } else {
                logger::info("32-bit disabled (opt-in), keeping the original engine function");
            }
            install<std::uint64_t>(key64, hook64, benchmark);
        } else if (message->type == M::kDataLoaded || message->type == M::kPostLoadGame) {
            logger::info("{}: entry checks, 32-bit={}, 64-bit={}",
                         message->type == M::kDataLoaded ? "DataLoaded" : "PostLoadGame",
                         hook32.active(), hook64.active());
        }
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(name);
    data.PluginVersion(version);
    data.UsesNoStructs();
    data.CompatibleVersions({ runtime });
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion() != runtime) {
        return false;
    }
    *info = { SKSE::PluginInfo::kVersion, name, version.pack() };
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion() != runtime) {
        return false;
    }
    SKSE::Init(skse, { .logName = name });
    logger::info("SkyrimFastCRC {} on Skyrim {}", version.string(), runtime.string());
    const auto messages = SKSE::GetMessagingInterface();
    return messages && messages->RegisterListener(onMessage);
}
