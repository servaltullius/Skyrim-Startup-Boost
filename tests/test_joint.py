from pathlib import Path
import sys
from unittest import TestCase
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'startup'))
from joint import compare as c
from joint import pack


def rows():
    out = []
    for i, label in enumerate(c.ORDER):
        build = 'test' if i in (1, 2) else 'absent'
        session = dict.fromkeys(('profile','mo2','modlist','plugins_idle','compass_ini','crc'), 'same')
        session.update(label=label, game=i, kid=build, compass=build, usvfs_hash=build, trace=build)
        out.append(dict(session=session, shared_skse='same', kid_ini=1, kid_rows=1,
                        hud={'snapshot':{'visible':True}}, devbench={'save':{'playerLoaded':True}},
                        seconds=dict.fromkeys(c.METRICS, [11,8,7,15][i])))
    return out


class Joint(TestCase):
    def test_abba(self):
        self.assertEqual(c.paired(rows())['mo_to_menu'],
                         dict(stock=13, suite=7.5, saved=5.5, pairs=[3,8]))

    def test_bad_runs(self):
        for key in ('kid','usvfs_hash','trace','compass_ini','label','plugins_idle'):
            data = rows()
            data[1]['session'][key] = 'wrong'
            with self.assertRaises(ValueError):
                c.paired(data)
        data = rows()
        data[2]['hud']['snapshot']['visible'] = False
        with self.assertRaises(ValueError):
            c.paired(data)

    def test_virtual_list_serialization(self):
        original = b'# text\n*x\n+y\n'
        with TemporaryDirectory() as t:
            folder = Path(t)
            (folder/'original-plugins.txt').write_bytes(original)
            for i, data in enumerate([b'# other\r\n*x\r\n+y\r\n',b'+y\n*x\n',b'x\n+y\n']):
                (folder/'alternate-plugins.txt').write_bytes(data)
                meta = dict(label='demo', plugins=c.digest(data), plugins_idle=c.digest(original))
                if not i:
                    c.check_plugins(meta,folder)
                else:
                    with self.assertRaises(ValueError):
                        c.check_plugins(meta,folder)

    def test_kid_duplicates(self):
        text = '*RESULT*\n[1] Armor\n[2] \tKey [0xFF02] added to 1/2\n[3] \tKey [0xFF32] added to 2/2\n'
        a = c.kid_map(text)
        self.assertEqual(a[('Armor','Key')], ['1/2','2/2'])
        self.assertEqual(c.kid_diff([a,c.kid_map(text.replace('FF02','FF33'))]), [])
        self.assertEqual(len(c.kid_diff([a,c.kid_map(text.replace('1/2','0/2'))])),1)
        with self.assertRaises(ValueError):
            c.kid_diff([a,{}])

    def test_archive(self):
        self.assertEqual(pack.archive({'b':b'1', 'a':b'2'}),pack.archive({'a':b'2','b':b'1'}))
        with self.assertRaises(ValueError):
            pack.archive({'../unsafe':b'x'})

    def test_only_one_trace(self):
        logs = ''.join(f'plugin {name}.dll (data) loaded correctly (handle 2)\n' for name in
                       ('CompassNavigationOverhaul','po3_KeywordItemDistributor','SkyrimLoadTrace'))
        self.assertEqual(len(c.skse_names(logs,True)),2)
        for s, enabled in [(logs,False),(logs+logs.splitlines()[-1],True)]:
            with self.assertRaises(ValueError):
                c.skse_names(s,enabled)
