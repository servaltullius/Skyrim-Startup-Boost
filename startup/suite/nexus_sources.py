"""Build internal adapters from pinned MIT sources without editing their checkouts."""
from pathlib import Path
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = {'loader':'FasterSaveAndStartupLoading-2.1.0', 'graphics':'AsyncShaderStartup'}
PINS = {'loader': '9ecd4dbd7649438384ceadac343ef2c80c6bcb9ecd59e3d247e5dc756f29a42f', 'graphics': '62114f6fa4a897b654ec7c8aaf16a7a829b033a3b5aa32501f2bdf7b574556d7'}


def source_files(name):
    source = ROOT/'.local/audit8'/PROJECTS[name]
    files = {'LICENSE.txt':(source/'LICENSE').read_bytes()}
    for p in sorted((source/'src').rglob('*')):
        if p.suffix not in ('.h','.hpp','.cpp','.inl'):
            continue
        rel = p.relative_to(source/'src')
        if name=='graphics' and rel.parts[0] not in ('async_pixel_shader','nvapi_drs_pool','common'):
            continue
        if p.name in ('entry_epi.cpp','entry_pfm.cpp'):
            continue
        files[rel.as_posix()] = p.read_bytes()
    return files


def fingerprint(files):
    h = hashlib.sha256()
    for name,data in sorted(files.items()):
        h.update(name.encode()+b'\0'+hashlib.sha256(data).digest())
    return h.hexdigest()


# Off unless the INI asks for them. IOManagerFastMap replaces a table of the engine for the whole session and
# compares only how many entries it holds. AllFormsTablePresize changes the order in which the game and the
# plugins walk through all forms.
OPTIONAL = ('IOManagerFastMap', 'AllFormsTablePresize')


def adapt(text):
    # The suite owns the only SKSE listener. Upstream consumes only the message type.
    prefix = text[:text.index('extern "C" {')]
    body = text[text.index('    plo::GlobalLogger().OpenSkseLog'):text.index('    auto* messaging =')]
    body = body.replace('FasterSaveAndStartupLoading.log','ActiveStartupSuite.Loader.log')
    body = body.replace('FasterSaveAndStartupLoading.ini','ActiveStartupSuite.ini')
    body = body.replace('return true;', 'return;')
    start = body.index('    g_cfg.epi.enabled')
    body = body[:start]+'    g_cfg.epi.enabled = false;\n'+body[body.index('    g_cfg.strpool.enabled'):]
    for name in OPTIONAL:
        default = f'L"{name}", L"Enabled", true)'
        if body.count(default) != 1:
            raise ValueError('Unexpected loader settings: '+name)
        body = body.replace(default, f'L"{name}", L"Enabled", false)')
    return prefix + """
namespace startup::suite::Nexus {
    void load(const void* raw, bool (*below)(const void*)) {
        auto* skse = static_cast<const plo::skse::SKSEInterface*>(raw);
""" + body + """
        if (plo::ini::ReadBool(iniPath, L"DataLoader", L"Audit", false)) {
            // The game answers every time as well, and each module compares the two answers.
            for (int* first : {&g_cfg.pfm.compareFirst, &g_cfg.strpool.compareFirst, &g_cfg.dyncast.compareFirst,
                               &g_cfg.modlist.compareFirst, &g_cfg.sourcelist.compareFirst, &g_cfg.largeref.compareFirst,
                               &g_cfg.audio.compareFirst, &g_cfg.iniset.compareFirst, &g_cfg.aecmp.compareFirst,
                               &g_cfg.inlinedmod.compareFirst, &g_cfg.regionlist.compareFirst})
                *first = INT_MAX;
            g_cfg.iomgr.sampleEvery = 1;
            g_cfg.formbatch.audit = true;
            plo::Log("[DataLoader] audit=1");
        }
        g_cfg.pfm.below = below;
        plo::pfm::Initialize(g_cfg.pfm);
        plo::prefetch::Configure(g_cfg.prefetch);
        plo::epi::Install(skse, g_cfg.epi);
        g_listenerOk = true;
    }
    void* openedFile(void* stream) noexcept { return plo::pfm::OpenedFile(static_cast<FILE*>(stream)); }
    void preparePlugins() {
        if (!g_listenerOk) return;
        plo::prefetch::OnInputLoaded(true);
    }
    void dispatch(std::uint32_t type) {
        if (!g_listenerOk) return;
        plo::skse::SKSEMessage msg{"SKSE", type, 0, nullptr};
        OnSkseMessage(&msg);
#ifdef STARTUP_PIPELINE_TRIAL
        // Pinned prefetch implementation has an atomic one-shot guard.
        // Keep its InputLoaded call as a fallback for missing PostPostLoad.
        if (type == plo::skse::kMessage_PostPostLoad) {
            plo::Log("Pipeline1 prefetch=postpost");
            plo::prefetch::OnInputLoaded();
        }
        if (type == plo::skse::kMessage_InputLoaded) {
            plo::Log("Pipeline1 input");
        }
#endif
    }
}
"""


def edit(files, path, changes):
    text = files[path].decode('utf8').replace('\\r\n','\n')
    for old, new in changes:
        if text.count(old) != 1:
            raise ValueError('Unexpected loader source: '+path)
        text = text.replace(old, new)
    files[path] = text.encode()


def prepare_prefetch(files):
    """Move only the Full build's read hints forward. Keep the original one-shot
    guard, memory budget, input event fallback and read-only file selection.
    """
    stem = 'esm_bg_prefetch/esm_bg_prefetch.'
    edit(files, stem+'h', [('void OnInputLoaded();', 'void OnInputLoaded(bool early = false);')])
    edit(files, stem+'cpp', [
        ('void OnInputLoaded()', 'void OnInputLoaded(bool early)'),
        ('bool includeBsas = true;', 'bool includeBsas = true;\n            bool early = false;'),
        ('budgetBytes, g_cfg.includeCoreBsas };', 'budgetBytes, g_cfg.includeCoreBsas, early };'),
        ('const bool includeBsas = p->includeBsas;',
         'const bool includeBsas = p->includeBsas;\n                const bool retain = p->early;'),
        # Background mode lowers page priority too. These pages must survive
        # through the directory walk until the engine maps the same plugin.
        ('SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_BEGIN);',
         'SetThreadPriority(GetCurrentThread(), retain ? THREAD_PRIORITY_BELOW_NORMAL : THREAD_MODE_BACKGROUND_BEGIN);'),
        ('OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr',
         'OPEN_EXISTING, retain ? FILE_ATTRIBUTE_NORMAL : FILE_FLAG_SEQUENTIAL_SCAN, nullptr'),
        ('SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_END);',
         'if (!retain) SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_END);\n'
         '                else Log("[FullPrefetch] complete files=%llu", static_cast<unsigned long long>(totalFiles));'),
    ])


def prepare_streams(files):
    """Let PluginFileMap work above StreamCeilingFix instead of standing aside.

    That plugin replaces the same imports of the game. The hooks here call it for every stream that
    PluginFileMap did not open. Its streams are not C runtime streams, so PluginFileMap must not look into them.
    `below` tells whether a replaced import leads into a build of it that was tested. PluginFileMap stands aside for any other.

    The streams of PluginFileMap are not C runtime streams either. Upstream keeps the read position where the C
    runtime expects the file number, so a plugin that asks _fileno about one ends the game. Here such a stream
    looks closed to the C runtime, and OpenedFile tells the rest of the core which file is behind it.
    """
    stem = 'plugin_file_map/'
    edit(files, stem+'mapped_stream_table.h', [
        ('''            Mapping* mapping = nullptr;         // 0..7
''', '''            // What the C runtime sees: a stream without flags. It reports an error for the file number -2
            // and ends the program for any other that it does not know.
            struct Closed
            {
                char* ptr = nullptr;
                char* base = nullptr;
                int cnt = 0;
                long flags = 0;
                long file = -2;
                int charbuf = 0;
                int bufsiz = 0;
                char* tmpfname = nullptr;
            } closed;
            CRITICAL_SECTION closedLock;
            VirtualStream() noexcept
            {
                static_assert(offsetof(VirtualStream, closedLock) == 0x30);
                InitializeCriticalSectionEx(&closedLock, 0, CRITICAL_SECTION_NO_DEBUG_INFO);
            }

            char pad0[40]{};                    // The rest starts at its own cache line.
            Mapping* mapping = nullptr;         // 0..7, counted from here
'''),
        ('static_assert(sizeof(VirtualStream) == 64);', 'static_assert(sizeof(VirtualStream) == 192);'),
        ('kVirtualCommitChunkBytes = 65536;', 'kVirtualCommitChunkBytes = 196608;'),
        ('        bool IsVirtualStream(const FILE* fp) const noexcept;\n',
         '        bool IsVirtualStream(const FILE* fp) const noexcept;\n        HANDLE OpenedFile(FILE* fp) const noexcept;\n'),
    ])
    edit(files, stem+'mapped_stream_table.cpp', [
        ('            vs->size = mapped ? mapping->size : 0;\n',
         '            vs->size = mapped ? mapping->size : 0;\n'
         '            vs->closed = {};  // The C runtime writes into a stream that it cannot close.\n'),
        ('    MappedStreamTable::VirtualStream* MappedStreamTable::AllocVirtualSlot() noexcept\n',
         '''    HANDLE MappedStreamTable::OpenedFile(FILE* fp) const noexcept
    {
        VirtualStream* vs = AsVirtualStream(fp);
        if (!vs) return nullptr;
        SrwSharedGuard guard(vs->lock);
        const bool open = vs->inUse.load(std::memory_order_acquire) && vs->mapping;
        return open && vs->mapping->hFile != INVALID_HANDLE_VALUE ? vs->mapping->hFile : nullptr;
    }

    MappedStreamTable::VirtualStream* MappedStreamTable::AllocVirtualSlot() noexcept
'''),
    ])
    edit(files, stem+'plugin_file_map.h', [
        ('    bool IsInstalled() noexcept;\n', '    bool IsInstalled() noexcept;\n\n'
         '    // The file behind a virtual stream, or null for any other stream.\n    HANDLE OpenedFile(FILE* stream) noexcept;\n')])
    edit(files, stem+'plugin_file_map.cpp', [
        ('    bool IsInstalled() noexcept\n', '    HANDLE OpenedFile(FILE* stream) noexcept { return Table().OpenedFile(stream); }\n\n'
         '    bool IsInstalled() noexcept\n')])
    edit(files, stem+'mapped_stream_table.h', [
        ('int sampleEvery = 256;\n', 'int sampleEvery = 256;\n        bool trackCrtStreams = true;\n'
         '        bool (*below)(const void* function) = nullptr;\n')])
    edit(files, stem+'mapped_stream_table.cpp', [
        ('m_stats.opens.fetch_add(1, std::memory_order_relaxed);\n        if (!fp || IsVirtualStream(fp)) return;\n',
         'm_stats.opens.fetch_add(1, std::memory_order_relaxed);\n'
         '        if (!fp || IsVirtualStream(fp) || !m_cfg.trackCrtStreams) return;\n')])
    edit(files, stem+'plugin_file_map.cpp', [
        ('''        resolved.reserve(val.hookable.size());
''', '''        resolved.reserve(val.hookable.size());
        std::size_t shared = 0;
'''),
        ('''            if (!want || now != want) {
''', '''            if (want && now != want && g_cfg.bypassStreamCeiling && g_cfg.below && g_cfg.below(now)) {
                ++shared;
            } else if (!want || now != want) {
'''),
        ('resolved.push_back({ spec, imp.iatSlot, want });', 'resolved.push_back({ spec, imp.iatSlot, now });'),
        ('''        Table().Configure(
            realCrt, g_cfg,
''', '''        g_cfg.trackCrtStreams = shared == 0;
        Table().Configure(
            realCrt, g_cfg,
'''),
        ('''            g_cfg.compareFirst, g_cfg.sampleEvery);
''', '''            g_cfg.compareFirst, g_cfg.sampleEvery);
        if (shared) {
            Log("[PluginFileMap] StreamCeilingFix.dll keeps the streams that PluginFileMap does not open (%zu slots)", shared);
        }
'''),
        # Setup reads this line. Keep the format that every released Setup knows.
        ('SUMMARY at %s: %s (bypassCeiling=%d), files', 'SUMMARY at %s: %s, files'),
        ('handedBack %llu, crtOpenNow %zu"', 'handedBack %llu, crtOpenNow %zu, bypassCeiling=%d"'),
        ('s.active ? "on" : "OFF", s.bypassStreamCeiling ? 1 : 0,', 's.active ? "on" : "OFF",'),
        ('            s.openMappedStreams);', '            s.openMappedStreams, s.bypassStreamCeiling ? 1 : 0);'),
    ])


def prepare_forms(files):
    """Compare FormArray718BatchReverse, which has no comparison of its own.

    With audit on, the game inserts as before. The faster way gives the same order only if a call does
    nothing to the array but insert at its front. The order in the summary makes two starts comparable.
    An array with a size but without data is an anomaly upstream. It is one here too, and nothing reads it.
    """
    stem = 'form_array_batch/form_array_batch.'
    edit(files, stem+'h', [
        ('bool enabled = true;', 'bool enabled = true;\n        bool audit = false;'),
        ('std::uint64_t anomalies = 0;\n', 'std::uint64_t anomalies = 0;\n        std::uint32_t size = 0;\n'
         '        std::uint64_t order = 0;\n'),
        ('std::atomic<bool> m_inCall{ false };', 'std::atomic<bool> m_inCall{ false };\n'
         '        std::atomic<const BstPtrArray*> m_array{ nullptr };'),
    ])
    edit(files, stem+'cpp', [
        ('''        const std::uint32_t preCount = arr->size;
        *m_b.appendFlag = 1;
''', '''        const std::uint32_t preCount = arr->size;
        m_array.store(arr, std::memory_order_relaxed);
        if (m_cfg.audit) {
            const auto sound = [arr] { return arr->data || !arr->size; };
            const bool wasSound = sound();
            const std::vector<void*> before(arr->data, arr->data + (wasSound ? preCount : 0u));
            const auto result = m_b.origConstructObjList(dataHandler, tesFile, isFirst);
            const std::uint32_t added = arr->size - preCount;
            m_calls.fetch_add(1, std::memory_order_relaxed);
            if (wasSound && sound() && arr->size >= preCount && std::equal(before.begin(), before.end(), arr->data + added)) {
                m_batched.fetch_add(added, std::memory_order_relaxed);
            } else {
                m_anomalies.fetch_add(1, std::memory_order_relaxed);
            }
            m_inCall.store(false, std::memory_order_release);
            return result;
        }
        *m_b.appendFlag = 1;
'''),
        ('''        return {
            m_calls.load(std::memory_order_relaxed),
            m_batched.load(std::memory_order_relaxed),
            m_rotates.load(std::memory_order_relaxed),
            m_anomalies.load(std::memory_order_relaxed),
        };
''', '''        Stats stats{
            m_calls.load(std::memory_order_relaxed),
            m_batched.load(std::memory_order_relaxed),
            m_rotates.load(std::memory_order_relaxed),
            m_anomalies.load(std::memory_order_relaxed),
        };
        if (const auto* arr = m_array.load(std::memory_order_relaxed)) {
            stats.size = arr->size;
            std::uint64_t order = 0xCBF29CE484222325ull;
            for (std::uint32_t i = 0; arr->data && i < arr->size; ++i) {
                constexpr std::size_t kFormId = 0x14;
                const auto* form = static_cast<const std::uint8_t*>(arr->data[i]);
                order = (order ^ (form ? *reinterpret_cast<const std::uint32_t*>(form + kFormId) : 0u)) * 0x100000001B3ull;
            }
            stats.order = order;
        }
        return stats;
'''),
        ('rotates=%llu anomalies=%llu active=%d"', 'rotates=%llu anomalies=%llu active=%d size=%u order=%016llX"'),
        ('''            Core().IsActive() ? 1 : 0);
''', '''            Core().IsActive() ? 1 : 0, st.size, static_cast<unsigned long long>(st.order));
'''),
    ])


def prepare_loader(files):
    prepare_prefetch(files)
    prepare_streams(files)
    prepare_forms(files)


def generate(out):
    expected = set()
    for name in PROJECTS:
        files = source_files(name)
        if fingerprint(files)!=PINS[name]:
            raise ValueError('Upstream source drift: '+name)
        if name=='loader':
            entry = files.pop('entry_combined.cpp').decode('utf8').replace('\r\n','\n')
            files['SuiteLoader.cpp'] = adapt(entry).encode()
            worker = 'esm_bg_prefetch/esm_bg_prefetch.cpp'
            original = b'SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_END);'
            if files[worker].count(original)!=1:
                raise ValueError('Prefetch worker changed')
            files[worker] = files[worker].replace(original, original+b'\n#ifdef STARTUP_PIPELINE_TRIAL\n'
                b'                Log("Pipeline1 complete files=%llu", static_cast<unsigned long long>(totalFiles));\n'
                b'#endif\n')
            prepare_loader(files)
        for rel, data in files.items():
            target = out/name/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            expected.add(target)
    if any(p not in expected for p in out.rglob('*') if p.is_file()):
        raise ValueError('Unexpected generated source')


if __name__=='__main__':
    generate(Path(sys.argv[1]))
