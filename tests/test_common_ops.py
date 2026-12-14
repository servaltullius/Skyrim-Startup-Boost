from startup.stacks.common_ops import concept,classify,partition
import unittest


def fake(module,offset):
    return concept({1:{'malloc'},2:{'Thread32Next'},3:{'ZwCreateFile'},4:{'SleepEx'},
                    5:{'RtlLeaveCriticalSection'}}.get(offset, set()))


class CommonOpsTest(unittest.TestCase):
    def test_exact_export_names_only(self):
        self.assertEqual(concept({'NtCreateFile','ZwCreateFile'}),{'files'})
        self.assertFalse(concept({'NtCreateFileExtra','unknown','SleepExW','RtlAllocateHea'}))

    def test_outermost_runtime_boundary(self):
        self.assertEqual(classify([('ntdll.dll',1),('kernel32.dll',2),('plugin.dll',3)],fake),
                         ('threads','plugin.dll'))
        self.assertEqual(classify([('plugin.dll',1),('ntdll.dll',2)],fake),('unclassified','plugin.dll'))

    def test_omitted_callers(self):
        self.assertEqual(classify([('ntdll.dll',3)],fake),('files','unresolved'))
        self.assertEqual(classify([('kernelbase.dll',4),('ucrtbase.dll',1)],fake),('heap','unresolved'))

    def test_counts(self):
        rows=[('launcher',[('ntdll.dll',3)]),('pre',[('kernelbase.dll',4)]),
              ('data',[('ntdll.dll',3),('usvfs_x64.dll',33)]),('data',[('game.exe',36)])]
        out=partition(rows,fake)
        self.assertEqual(out['game']['files']['samples'],1)
        self.assertEqual(out['game']['files']['callers'],{'usvfs_x64.dll':1})
        self.assertEqual(out['counts']['launcher'],{'files':1})
        self.assertEqual(sum(sum(q.values()) for q in out['counts'].values()),len(rows))

    def test_reject_empty(self):
        with self.assertRaises(ValueError):partition([('pre',[])],fake)


if __name__=='__main__':unittest.main()
