import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from startup.usvfsOptional2p import identity, compare, package


class Optional2P(unittest.TestCase):
    def test_kid_resolved_order_predicts_high_heel_total(self):
        high = '[12:29:42:619] \t\tHighHeel [KYWD:FE0B4D7B]\n'
        boots = '[12:29:42:619] \t\tOCF_FeetTypeHeels_Boots [KYWD:FF002222]\n'
        parse = compare.kid_precedence
        self.assertEqual(parse(high+boots,499)['HighHeel'],1)
        self.assertEqual(parse(boots+high,503)['HighHeel'],2)
        for text in (high, high+high+boots, boots+high):
            with self.assertRaises(ValueError):
                parse(text,499)

    def test_kid_input_order_preserves_duplicates_and_ignores_clocks(self):
        parse = compare.kid_input_order
        a = '[10:31] INI : X_KID.ini\n[10:32] [X_KID.ini] First\n'
        b = '[10:33] [X_KID.ini] Second\n'
        result = parse(a+b)
        self.assertEqual(result, parse((a+b).replace('10:', '11:')))
        self.assertEqual((result['ini']['rows'], result['rules']['rows']), (1, 2))
        self.assertNotEqual(result, parse(b+a))
        self.assertNotEqual(result, parse(a+b+b))

    def test_batch_boundaries(self):
        patch = (package.HERE/'optional.patch').read_text(encoding='utf8')
        self.assertEqual(patch.count('diff --git '), 4)
        for token in ('USVFS_ENABLE_MO2_252_ACCEL','.fast','FastFind','EarlyViews','detach()'):
            self.assertNotIn(token, patch)
        for token in ('bytes < 64 * MiB','confirmedParent != parent','WaitForThreadpoolWorkCallbacks',
                      'CloseThreadpoolWork','ERROR_PATH_NOT_FOUND','if (!flushPendingLinks(false))'):
            self.assertIn(token, patch)

    def test_wrong_subsystem_fails(self):
        def image(subsystem):
            return SimpleNamespace(OPTIONAL_HEADER=SimpleNamespace(
                MajorLinkerVersion=14, MinorLinkerVersion=44, Subsystem=subsystem))
        with patch.object(identity,'STOCK',{'usvfs_x64.dll':identity.sha(b'data')}), \
             patch.object(Path,'read_bytes',return_value=b'data'), \
             patch.object(identity,'inspect',return_value=([],{})), \
             patch.object(identity,'symbols',return_value=set()), \
             patch.object(identity.pefile,'PE',side_effect=[image(3),image(2)]):
            with self.assertRaisesRegex(ValueError,'subsystem drift'):
                identity.compare(Path(),Path())

    def test_contract_dumps(self):
        cases=compare.load(compare.EVIDENCE/'contract.json')
        self.assertEqual(set(cases),{'missing','chain','no_source','flags','file','clear','rules','priority'})
        for rows in cases.values():
            self.assertEqual(len({(r['sha256'],r['bytes']) for r in rows}),1)
            self.assertEqual({(r['arch'],r['arm']) for r in rows},
                             {(arch,arm) for arch in ('x64','x86') for arm in ('installed','candidate')})

    def test_fixed_dumps_match_both_stock_architectures(self):
        data = compare.load(compare.EVIDENCE/'revision1/regression.json')
        self.assertEqual(set(data),{'alias','dot','space','clear','plain','qa_roots','qa_alias',
            'qa_missing','qa_chain','qa_no_source','qa_flags','qa_file','qa_clear','qa_rules','qa_priority'})
        for name, row in data.items():
            with self.subTest(name=name):
                self.assertEqual(set(row),{'x64','x86'})
                stock = row['x64']['stock']
                self.assertRegex(stock,r'^[0-9a-f]{64}$')
                for arch in row.values():
                    self.assertEqual(arch['stock'],stock)
                    self.assertEqual(arch['2p.1'],stock)
                    if name in ('alias','clear'):
                        self.assertEqual(arch['2p'],'error=13')
                    elif name in ('dot','space'):
                        self.assertNotEqual(arch['2p'],stock)
                    elif name=='plain':
                        self.assertEqual(arch['2p'],stock)

    def test_pairing(self):
        rows=[]
        for i,(tag,n) in enumerate(zip(compare.ORDER,(94,86,73,70,84,90))):
            rows.append(dict(tag=tag,start=f'2026-12-16T10:0{i}:00',end=f'2026-12-16T10:0{i}:10',
                             restoration={},world={},live={'kid_matches':[1]},**dict.fromkeys(compare.FIELDS,n)))
        with patch.object(compare,'check_content'):
            report=compare.summary(rows)
        self.assertEqual(report['abccba']['menu_s']['pairs']['B-A'],[-8,-6])
        self.assertEqual(report['abccba']['menu_s']['C-B'],-13.5)
        self.assertEqual(report['abccba']['menu_s']['C-A'],-20.5)
        self.assertEqual(report['gap60'],11.5)
        with self.assertRaisesRegex(ValueError,'ABCCBA'):
            compare.summary(rows[:-1])

    def test_four_arms_and_interaction(self):
        rows = []
        for i,(tag,value) in enumerate(zip(compare.FACTORIAL,(100,84,94,75,74,90,83,98))):
            rows.append(dict(tag=tag,start=f'2026-12-16T10:0{i}:00',end=f'2026-12-16T10:0{i}:10',
                             restoration={},world={},live={'kid_matches':[1]},**dict.fromkeys(compare.FIELDS,value)))
        with patch.object(compare,'check_content'):
            report = compare.summary(rows,factorial=True)
            menu = report['factorial']['menu_s']
            self.assertEqual(menu['pairs']['D-A'],[-16,-15])
            self.assertEqual(menu['pairs']['C-D'],[-9,-9])
            self.assertEqual(menu['pairs']['interaction'],[-3,-1])
            self.assertEqual(menu['interaction'],-2)
            self.assertEqual(report['gap60'],14.5)
            with self.assertRaisesRegex(ValueError,'ADBCCBDA'):
                compare.summary(rows[:1]+rows[2:],factorial=True)
            rows[1]['restoration'] = {'drift':True}
            with self.assertRaisesRegex(ValueError,'Baseline drift'):
                compare.summary(rows,factorial=True)

    def test_added_runtime_symbol_fails(self):
        for dll in ('msvcp140.dll', 'vcruntime140.dll', 'api-ms-win-crt-runtime-l1-1-0.dll'):
            with self.assertRaisesRegex(ValueError,'Unexpected CRT/STL'):
                identity.check_imports(set(),{(dll,'new')},'x86')

    def test_app_local_missing_symbol_fails(self):
        imports = {('msvcp140.dll','expected')}
        with patch.object(identity, 'runtime', side_effect=[({'expected'},{}),(set(),{})]):
            with self.assertRaisesRegex(ValueError,'PG Patcher'):
                identity.check_imports(imports,imports,'x64')

    def test_wrong_linker_fails(self):
        fake = SimpleNamespace(OPTIONAL_HEADER=SimpleNamespace(MajorLinkerVersion=14, MinorLinkerVersion=50))
        with patch.object(identity,'STOCK',{'usvfs_x64.dll':identity.sha(b'data')}), \
             patch.object(Path,'read_bytes',return_value=b'data'), \
             patch.object(identity,'inspect',return_value=([],{})), \
             patch.object(identity.pefile,'PE',return_value=fake):
            with self.assertRaisesRegex(ValueError,'linker drift'):
                identity.compare(Path(),Path())

    def test_wrong_vfs_version_or_pid(self):
        text = ('usvfs dll {0} initialized in process 11\nusvfs dll {0} initialized in process 12\n'
                'parallel bulk link: 4404 dirs scan=510 ms insert=804 ms free=20 ms\ninithooks in process 12 successful\nattached to mod_organizer_instance_1 with 1 nodes, size 4,194,304 B\n'
                'attached to mod_organizer_instance_5 with 10 nodes, size 268,435,456 B\n').format(identity.VERSION).encode()
        self.assertEqual(compare.vfs_log(text,11,12,True)['process_count'],2)
        with self.assertRaisesRegex(ValueError,'Wrong VFS'):
            compare.vfs_log(text,11,12,True,identity.ORIGINAL_2P)
        for child,arm in ((12,False),(13,True)):
            with self.assertRaisesRegex(ValueError,'Wrong VFS'):
                compare.vfs_log(text,11,child,arm)

    def test_rank_dispatch_windows_across_both_runs(self):
        first = {'a':{'observed_ms':9},'b':{'observed_ms':5}}
        second = {'a':{'observed_ms':0},'b':{'observed_ms':6}}
        result = compare.largest_windows(first,second)
        self.assertEqual(list(result),['b','a'])
        self.assertEqual(result['b']['mean_ms'],5.5)
        with self.assertRaisesRegex(ValueError,'dispatch set drift'):
            compare.largest_windows(first,{'b':second['b']})

    def test_same_indoor_reference_despite_outdoor_inventory_delta(self):
        runs = compare.load(compare.EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
        reference, = [r for r in runs if r['tag']=='B1']
        world = dict(fingerprints=reference['fingerprints'].copy(),world_diff=['inventory','player'])
        compare.verify_indoor(world)
        world['fingerprints']['player']='changed'
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            compare.verify_indoor(world)

    def test_kid_distribution_requires_corresponding_index(self):
        runs = compare.load(compare.EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
        for r in runs:
            if r['tag'] not in ('Cold','B1'):
                continue
            counts = [('HighHeel [test]',r['high_heel'],24607)]
            self.assertEqual(compare.verify_kid(r['live'],counts),r['high_heel'])
            r['live']['index']['accepted']+=1
            with self.assertRaisesRegex(ValueError,'KID'):
                compare.verify_kid(r['live'],counts)

    def test_same_distribution_different_candidate_mask(self):
        ref = compare.load(compare.EVIDENCE.parent/'suitePhase3/combat.json')['runs']['M1']
        counts = [('HighHeel [test]',503,24607)]
        self.assertEqual(compare.verify_kid(ref['live'],counts),503)
        ref['live']['index']['candidates']+=1
        with self.assertRaisesRegex(ValueError,'KID'):
            compare.verify_kid(ref['live'],counts)

class LauncherCounters(unittest.TestCase):
    def test_longest_run_excludes_marker_edges_and_other_io(self):
        from startup.usvfsOptional2p.launcher_profile import split
        samples = [dict(begin=i*10**9, end=i*10**9+1, user=i/2, kernel=i/4,
                        reads=n, read_bytes=n*64, writes=0, other=i*100)
                   for i,n in enumerate([1,1,2,2,2,3,3])]
        result = split(samples, 10**9, 6*10**9)
        self.assertEqual(result['samples'], 5)
        self.assertEqual(result['longest_no_read']['seconds'], 2)
        self.assertEqual(result['longest_no_read']['other'], 200)
        self.assertEqual(result['after']['reads'], 1)
        with self.assertRaises(ValueError):
            split(samples[1:], 10**9, 6*10**9)
        samples[3]['other'] = 0
        with self.assertRaises(ValueError):
            split(samples, 10**9, 6*10**9)

    def test_same_order_requires_all_counts(self):
        from startup.usvfsOptional2p import launcher_profile as profile
        boots = '[12:00] \t\tOCF_FeetTypeHeels_Boots [KYWD:FF002222]\n'
        high = '[12:00] \t\tHighHeel [KYWD:FE0B4D7B]\n'
        rows = ('[12:00] HighHeel [0xD7B~Test.esp] added to 503/24607\n'
                '[12:00] Extra added to 1/100\n')
        sample = boots+high+rows
        with patch.object(profile, 'log', return_value=sample):
            groups = profile.match_order(Path(), sample)
            self.assertEqual(groups['OCF_FeetTypeHeels_Boots']['rows'], 2)
        with patch.object(profile, 'log', side_effect=[sample, sample.replace('1/100','2/100')]):
            with self.assertRaisesRegex(ValueError, 'Same-order'):
                profile.match_order(Path(), sample)

class RefreshTiming(unittest.TestCase):
    def test_separate_shutdown_refresh_and_reject_wrong_mode(self):
        from startup.mo2native.compare_refresh import counters
        record = "REFRESH_BEGIN event=1 entries=3\nREFRESH_END us=150\n"
        for key,n,t in [('modSlots',3,100),('drain',1,25),('opens',22,300),
                        ('queries',44,50),('closes',20,10),('handles',4,50)]:
            record += f'REFRESH_TOTAL {key} calls={n} us={t}\n'
        text = record+'[RootBuilder] Generating root mod build data.\n'+record
        self.assertEqual(counters(text,True)['elapsed_us'],150)
        with self.assertRaises(ValueError):
            counters(text,False)
        for changed in (text.replace('entries=3','entries=4'),text.replace('us=150','us=110'),
                        text.replace('closes','opens'), record+text):
            with self.assertRaises(ValueError):
                counters(changed,True)

    def test_graphics_gate(self):
        from startup.usvfsOptional2p.compare import graphics_metrics
        shader = ('queued 50, compiled 50, failed 0, syncFallback 0 (backpressure 0)\n'
                  'loads 22 (hits 21, real 1 in 0.13 s), destroys 17 (deferred 17), mutations 0; retained (openRefs 7)')
        pixels = ('PIX1 3 8 false\nPIXIMAGE1 30 500 1 29 0 0 0 5\nPIXLINE1 40 900 2 38 0 0 0 4\n'
                  'PIXEND1 false 0\nPIXSAVE1 false 29 38')
        self.assertEqual(graphics_metrics(shader,pixels,3)['drs_hits'],21)
        for s,p in [(shader.replace('failed 0','failed 1'),pixels),
                    (shader.replace('mutations 0','mutations 1'),pixels),
                    (shader,pixels.replace('2 38','2 34')), (shader,pixels.replace('PIXEND1','X'))]:
            with self.assertRaises(ValueError):
                graphics_metrics(s,p,3)

    def test_system_cpu_counts_kernel_once(self):
        from startup.mo2native.preflight import busy_cores
        start = SimpleNamespace(user=100, system=200, idle=300)
        stop = SimpleNamespace(user=102, system=203, idle=311, interrupt=2, dpc=1)
        self.assertEqual(busy_cores(start,stop,16),5)
        for a,b in [(start,start),(stop,start)]:
            with self.assertRaises(ValueError):
                busy_cores(a,b,16)
