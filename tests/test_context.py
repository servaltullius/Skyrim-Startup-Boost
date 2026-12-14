import unittest
from startup.context import verify as v
from startup.context.prepare import local_context


class TestContext(unittest.TestCase):
    def test_counter_validation(self):
        line='STARTUPCONTEXT1 987 1 1 64 1000 12 1010 2 3'
        self.assertEqual(v.counts(line,987,1)['reads'],1000)
        off='STARTUPCONTEXT1 987 0 0 64 0 0 0 0 0'
        self.assertEqual(v.counts(off,987,0)['reads'],0)
        for bad in [line.replace('1010','1012'),line.replace('987','789'),
                    line.replace('1 1 64','1 0 64'),line.replace('64','65'),
                    line.replace('2 3','2 1'),line+'\n'+line,off]:
            with self.assertRaises(ValueError):v.counts(bad,987,1)
        with self.assertRaises(ValueError):v.counts(off[:-1]+'1',987,0)

    def test_cross_process_guard_order_unchanged(self):
        head=['#include "hookcontext.h"','  s_Instance = this;']
        for op in ['Read','Write']:
            head.extend(['  s_Instance->m_Mutex.wait(200);',f'  s_Instance->m_Tree.enter{op}(100);',
                         '  instance->m_Tree.leave'+op+('();' if op=='Read' else '(100);'),
                         '  instance->m_Mutex.signal();'])
        src='\n'.join(head)
        after=local_context(src)
        self.assertEqual([l for l in after.splitlines() if 'm_Tree' in l],
                         [l for l in head if 'm_Tree' in l])
        self.assertLess(after.index('initialize('),after.index('s_Instance = this'))
        self.assertEqual(after.count('choice().enter('),2)
        self.assertEqual(after.count('choice().leave('),2)
        with self.assertRaises(ValueError):local_context(src.replace('wait(200)','wait(100)'))
