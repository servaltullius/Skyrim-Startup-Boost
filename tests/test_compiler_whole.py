import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from startup.compiler import verify_whole as verify
from startup.records.verify import detail


class ComparisonTests(TestCase):
    def test_incomplete_selection(self):
        with self.assertRaises(ValueError):
            detail(None, ['B1','B2'], vfs_by_tag={'B1':verify.PIN['whole']})

    def test_paired_order(self):
        rows=[]
        for i,name in enumerate(verify.ORDER[4:]):
            secs={k:i for k in ('mo_to_game','game_to_input','input_to_data','data_to_menu','mo_to_ready',
                                'dispatch_elapsed','dispatch_cpu','mapping')}
            rows.append({'whole':{'kind':name},'seconds':secs})
        self.assertEqual(verify.stats(rows)['mo_to_ready']['pairs'],[1,-1,1])
        with self.assertRaises(ValueError):
            verify.stats(rows[::-1])

    def test_launch_matches_selection(self):
        with TemporaryDirectory() as folder:
            t=Path(folder)
            (t/'comparison').mkdir()
            (t/'B1').mkdir()
            def write(path,d):
                (t/path).write_text(json.dumps(d),encoding='utf8')
            plan={k:{'sha':h,'size':20} for k,h in verify.PIN.items()}
            write('before.json',{'B':{verify.NAME:plan['reference']}})
            write('comparison/plan.json',plan)
            s={'game_pid':12,'mo':'2026-12-12T12:00:00+09:00','usvfs_hash':verify.PIN['whole']}
            c={'label':'B1','type':'whole','current':plan['whole'],'utc':'2026-12-12T02:59:59Z'}
            write('B1/session.json',s)
            write('selected-B1.json',c)
            (t/'B1/usvfs.log').write_text('sample',encoding='utf8')
            with patch.object(verify,'values',return_value={'mode':1}) as v:
                self.assertEqual(verify.selection(t,'B1')['kind'],'whole')
                v.assert_called_once_with('sample',12,1)
                for key,wrong in [('type','reference'),('label','B2'),('current',plan['reference']),
                                  ('utc','2026-12-12T03:00:00Z')]:
                    write('selected-B1.json',{**c,key:wrong})
                    with self.subTest(key=key), self.assertRaises(ValueError):
                        verify.selection(t,'B1')
                write('selected-B1.json',c)
                write('B1/session.json',{**s,'usvfs_hash':verify.PIN['reference']})
                with self.assertRaises(ValueError):
                    verify.selection(t,'B1')
