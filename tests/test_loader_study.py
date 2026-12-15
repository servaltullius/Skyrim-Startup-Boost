import re
import unittest

from startup.vmsync.compare_loader import parse, partition


class LoaderTest(unittest.TestCase):
    text = (
        '] POOL_START installed=true audit=true\n'
        '] POOL_LOOKUP kind=ci calls=200 native_us=300 excluded=1 repeat=44 repeat_us=16 changed=2 changed_us=3\n'
        '] POOL_LOOKUP kind=cs calls=90 native_us=200 excluded=4 repeat=51 repeat_us=42 changed=1 changed_us=7\n'
        '] POOL_END disable=0 thread=300 span_us=1300 probe_us=50 quest=15 quest_us=160 '
        'clear=30 clear_us=50 prepare=30 prepare_us=20 admission=16 admission_us=5 nested_us=90\n'
        '] VMSYNC_DATA1 pid=12 armed=1 pendingTasks=0 submitted=90 completedRun=90 completedDtor=0 '
        'addFailed=0 syncQuest=16 syncFallback=0 nullTasks=0 waits=1 timeouts=0 unexpectedQuestPending=0\n'
    )

    def test_inclusive_costs_are_not_added_twice(self):
        result = parse(self.text, 300, True)
        self.assertEqual(result['repeated_us'], 58)
        self.assertEqual(result['nonoverlap_us'], 645)
        self.assertEqual(result['remaining_us'], 655)
        self.assertNotIn('pid', result['vm'])
        self.assertNotIn('thread', result['detail'])

    def test_invalid_probes(self):
        for old, new in [('nested_us=90', 'nested_us=236'), ('span_us=1300', 'span_us=640'),
                         ('repeat=44', 'repeat=198'), ('repeat_us=16', 'repeat_us=300'),
                         ('thread=300', 'thread=299'), ('completedRun=90', 'completedRun=89'),
                         ('disable=0', 'disable=1'), ('quest=15', 'quest=17'), ('prepare=30', 'prepare=29'),
                         ('installed=true', 'installed=false')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(self.text.replace(old, new), 300, True)

    def test_control_never_compares_keys(self):
        text = self.text.replace('audit=true', 'audit=false')
        with self.assertRaises(ValueError):
            parse(text, 300, False)
        text = re.sub(r'(repeat|changed|excluded|repeat_us|changed_us)=\d+', r'\1=0', text)
        self.assertEqual(parse(text, 300, False)['repeated_us'], 0)

    def test_vm_only_does_not_report_zero_lookup_cost(self):
        missing = self.text.replace('installed=true', 'installed=false')
        with self.assertRaises(ValueError):
            parse(missing, 300, True, vm_only=True)
        missing = re.sub(r'(calls|native_us|repeat|changed|excluded|repeat_us|changed_us|nested_us|probe_us)=\d+',
                         r'\1=0', missing)
        result = parse(missing, 300, True, vm_only=True)
        self.assertIsNone(result['lookups'])
        self.assertNotIn('strings_us', result)
        with self.assertRaises(ValueError):
            parse(missing, 300, True)

    def test_one_sample_one_owner_at_equal_boundaries(self):
        stages = [0, 1, 2, 3, 4]
        listeners = [(4, 4, 'first'), (4, 5, 'second'), (5, 6, 'third')]
        stack = [('usvfs_x64.dll', 7), ('zlib1.dll', 5)]
        samples = [(t, 11, stack) for t in (1, 4, 5, 6)] + [(4, 12, stack)]
        rows = partition(samples, 11, stages, listeners)
        self.assertEqual(set(rows), {'sources_refs', 'second', 'third'})
        self.assertTrue(all(c == {'VFS': 1} for c in rows.values()))
        with self.assertRaises(ValueError):
            partition(samples, 11, stages, [(4, 5, 'first'), (6, 7, 'second')])
