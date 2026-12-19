"""Build internal adapters from pinned MIT sources without editing their checkouts."""
from pathlib import Path
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = {'loader':'FasterSaveAndStartupLoading', 'graphics':'AsyncShaderStartup'}
PINS = {'loader': 'e2d4751dba6e03c772602a681fb738eac7cd80cec6f0d84226c69f78c1a47945', 'graphics': '62114f6fa4a897b654ec7c8aaf16a7a829b033a3b5aa32501f2bdf7b574556d7'}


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


def adapt(text):
    # The suite owns the only SKSE listener. Upstream consumes only the message type.
    prefix = text[:text.index('extern "C" {')]
    body = text[text.index('    plo::GlobalLogger().OpenSkseLog'):text.index('    auto* messaging =')]
    body = body.replace('FasterSaveAndStartupLoading.log','ActiveStartupSuite.Loader.log')
    body = body.replace('FasterSaveAndStartupLoading.ini','ActiveStartupSuite.ini')
    body = body.replace('return true;', 'return;')
    start = body.index('    g_cfg.epi.enabled')
    body = body[:start]+'    g_cfg.epi.enabled = false;\n'+body[body.index('    g_cfg.strpool.enabled'):]
    return prefix + """
namespace startup::suite::Nexus {
    void load(const void* raw) {
        auto* skse = static_cast<const plo::skse::SKSEInterface*>(raw);
""" + body + """
        plo::pfm::Initialize(g_cfg.pfm);
        plo::prefetch::Configure(g_cfg.prefetch);
        plo::epi::Install(skse, g_cfg.epi);
        g_listenerOk = true;
    }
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


def prepare_loader(files):
    """Move only the Full build's read hints forward. Keep the original one-shot
    guard, memory budget, input event fallback and read-only file selection.
    """
    stem = 'esm_bg_prefetch/esm_bg_prefetch.'
    header, worker = stem+'h', stem+'cpp'
    changes = [
        (header, 'void OnInputLoaded();', 'void OnInputLoaded(bool early = false);'),
        (worker, 'void OnInputLoaded()', 'void OnInputLoaded(bool early)'),
        (worker, 'bool includeBsas = true;', 'bool includeBsas = true;\n            bool early = false;'),
        (worker, 'budgetBytes, g_cfg.includeCoreBsas };', 'budgetBytes, g_cfg.includeCoreBsas, early };'),
        (worker, 'const bool includeBsas = p->includeBsas;',
         'const bool includeBsas = p->includeBsas;\n                const bool retain = p->early;'),
        # Background mode lowers page priority too. These pages must survive
        # through the directory walk until the engine maps the same plugin.
        (worker, 'SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_BEGIN);',
         'SetThreadPriority(GetCurrentThread(), retain ? THREAD_PRIORITY_BELOW_NORMAL : THREAD_MODE_BACKGROUND_BEGIN);'),
        (worker, 'OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr',
         'OPEN_EXISTING, retain ? FILE_ATTRIBUTE_NORMAL : FILE_FLAG_SEQUENTIAL_SCAN, nullptr'),
        (worker, 'SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_END);',
         'if (!retain) SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_END);\n'
         '                else Log("[FullPrefetch] complete files=%llu", static_cast<unsigned long long>(totalFiles));'),
    ]
    for path, old, replacement in changes:
        if files[path].count(old.encode()) != 1:
            raise ValueError('Unexpected prefetch implementation: '+path)
        files[path] = files[path].replace(old.encode(), replacement.encode())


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
