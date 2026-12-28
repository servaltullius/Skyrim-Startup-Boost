import unittest
from pathlib import Path
from startup.suite import nexus_sources as sources
from startup.suite import package_suite as pkg


class NexusTrialTests(unittest.TestCase):
    def test_source_pin_covers_files_and_names(self):
        h = sources.fingerprint
        original = {'src/a.h':b'foo','src/b.h':b'bar'}
        self.assertEqual(h(original),h(dict(reversed(list(original.items())))))
        self.assertNotEqual(h(original),h({'src/a.h':b'foo','src/b.h':b'baz'}))
        self.assertNotEqual(h(original),h({'src/a.h':b'foo','src/c.h':b'bar'}))

    def test_config_preserves_beta_and_scopes_discovery(self):
        import configparser
        def config(name):
            cfg = configparser.ConfigParser(strict=True)
            cfg.read_string((pkg.SUITE/name).read_text('ascii'))
            return cfg
        beta = config('Beta2.ini')
        trial = config('NexusTrial.ini')
        self.assertEqual(set(trial)-set(beta),{'WheelerPixels','DataLoader','AsyncGraphics'})
        self.assertEqual(trial['OarProjects'].pop('DiscoverRoots'),'1')
        for name in beta:
            self.assertEqual(dict(beta[name]),dict(trial[name]))
        self.assertEqual(sum(trial[name].getboolean('Enabled',False)
                             for name in trial.sections() if name!='General'),19)

    def test_single_listener_adapter(self):
        if not (sources.ROOT/'.local/audit8'/sources.PROJECTS['loader']/'src').exists():
            self.skipTest('private dependency cache absent')
        files = sources.source_files('loader')
        self.assertEqual(sources.fingerprint(files),sources.PINS['loader'])
        text = sources.adapt(files['entry_combined.cpp'].decode())
        for key in ('RegisterListener','SKSEPlugin_Load','__declspec(dllexport)',
                    'FasterSaveAndStartupLoading.ini','FasterSaveAndStartupLoading.log'):
            self.assertNotIn(key,text)
        self.assertIn('g_cfg.epi.enabled = false;',text)
        self.assertIn('OnSkseMessage(&msg);',text)
        # These two change more than the speed. The INI has to ask for them.
        for key in sources.OPTIONAL:
            self.assertIn(f'L"{key}", L"Enabled", false)',text)
            self.assertNotIn(f'L"{key}", L"Enabled", true)',text)
        # An audit has to reach every comparison that the modules have.
        settings = text[text.index('L"DataLoader", L"Audit", false'):text.index('plo::pfm::Initialize(g_cfg.pfm);')]
        header = b''.join(data for name,data in files.items() if name.endswith('.h') and not name.startswith('enable_parent'))
        self.assertEqual(settings.count('.compareFirst'),header.count(b'int compareFirst'))
        self.assertIn('g_cfg.iomgr.sampleEvery = 1;',settings)
        self.assertIn('g_cfg.formbatch.audit = true;',settings)

    def test_streams_of_streamceilingfix(self):
        if not (sources.ROOT/'.local/audit8'/sources.PROJECTS['loader']/'src').exists():
            self.skipTest('private loader source absent')
        files = sources.source_files('loader')
        sources.prepare_loader(files)
        hooks = files['plugin_file_map/plugin_file_map.cpp']
        # The core says whose streams it knows. The name of a file does not count.
        self.assertIn(b'g_cfg.below && g_cfg.below(now)', hooks)
        self.assertNotIn(b'_stricmp(owner', hooks)
        self.assertIn(b'resolved.push_back({ spec, imp.iatSlot, now });', hooks)
        # Every released Setup reads this line.
        self.assertIn(b'"[PluginFileMap] SUMMARY at %s: %s, files mapped ', hooks)
        self.assertIn(b'MISMATCHES %llu, pageErrors %llu, "', hooks)

    def test_refresh_without_local_marker(self):
        from startup.mo2native.refresh import sources
        source = Path('.local/moBuild138/out/modorganizer_super/modorganizer/src')
        if not source.exists():
            self.skipTest('private MO2 source tree absent')
        header = sources(source,always=True)['envfs.h']
        self.assertIn('const bool event = true;', header)
        self.assertNotIn('SPS_REFRESH_EVENT', header)
        self.assertNotIn('event.flag', header)
        with self.assertRaises(ValueError):
            sources(source, Path('event.flag'), always=True)

    def test_early_plugin_reads_retain_one_shot_and_budget(self):
        if not (sources.ROOT/'.local/audit8'/sources.PROJECTS['loader']/'src').exists():
            self.skipTest('private loader source absent')
        files = sources.source_files('loader')
        sources.prepare_loader(files)
        worker = files['esm_bg_prefetch/esm_bg_prefetch.cpp']
        self.assertEqual(1, worker.count(b'g_started.exchange(true'))
        self.assertIn(b'totalBytes < budgetBytes', worker)
        self.assertIn(b'retain ? FILE_ATTRIBUTE_NORMAL : FILE_FLAG_SEQUENTIAL_SCAN', worker)
        self.assertIn(b'retain ? THREAD_PRIORITY_BELOW_NORMAL : THREAD_MODE_BACKGROUND_BEGIN', worker)
        with self.assertRaises(ValueError):
            sources.prepare_loader(files)

    def test_manager_embeds_all_pairs(self):
        import json
        from startup.usvfsOptional2p.package import EVIDENCE, render_manager
        report = json.loads((EVIDENCE/'identity.json').read_text())
        for extra in (False, True):
            if extra:
                report['ModOrganizer.exe'] = dict(stock=dict(sha256='1'*64),candidate=dict(sha256='2'*64))
            script = render_manager(report).decode()
            self.assertNotIn('@TRIAL@',script)
            self.assertNotIn('@STOCK@',script)
            for name, pair in report.items():
                for key in ('stock','candidate'):
                    self.assertIn(f"'{name}' = '{pair[key]['sha256']}'",script)
