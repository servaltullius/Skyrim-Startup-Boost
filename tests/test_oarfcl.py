import unittest
from hashlib import sha256
import startup.oar.capture_oarfcl as capture
from pathlib import Path
from unittest.mock import Mock, patch

from startup.oar.capture_oarfcl import components, encode, measure, replay, settings
from startup.oar.compare_oarfcl import check_content


def suite(enabled, audit):
    lines = ['ActiveStartupSuite v1-2-1-3', f'SUITE_INIT1 modules={15+2*enabled} pid=3',
             'SUITE_DATA1 pid=3 menu=1 trampoline=120', 'SUITE_MENU1 pid=3',
             'SOURCE_DONE digest=9095302068080396876 disable=0 different=0', 'OAR_DONE disable=0',
             'D3DEND1 hits=118 compile=2 compile2=116 native=0 bypass=0 failed=0 ioErrors=0 outstanding=0',
             'KID_DONE items=91436 total=271716103 missed=0 fallback=0 disable=0',
             f'OAR_PROJECTS installed=true audit={str(bool(audit)).lower()}']
    if enabled:
        lines.extend([f'FCL_COMPLETION installed=1 audit={audit}', f'OAR_BATCH_START installed=1 audit={audit}',
                      'FCL_DONE skipped=1 polls=1 joined=1 disable=0',
                      'OAR_ADD gets=205 adds=205 waits=205 wait_ns=11 get_ns=12 add_ns=45 disable=0'])
    for i, count in enumerate((3320100,6794328),1):
        skipped = 0 if audit or not enabled else 50
        lines.extend(['OAR_RESULT names=4 lists=2 rows=3', 'OAR_INPUT verified=2',
                      f'OAR_NAMES calls=2 new=2 existing=0 hashes=0 native=0 checked={1+audit} different=0',
                      f'OAR_ORDER updates={count-skipped*2} stationary=12 checked={12 if audit else 1} different=0'])
        if enabled:
            lines.append(f'OAR_BATCH projects={i} submods={3150 if i==1 else 3324} visits={3150 if i==1 else 6462} skipped={skipped} bypassed={skipped*2} proven=12 different=0')
    return '\n'.join(lines)


class Trial(unittest.TestCase):
    def test_switch_and_packaging(self):
        root = Path(__file__).resolve().parents[1]
        build = (root/'startup/trace/build-msvc.ps1').read_text(encoding='utf-8')
        for token in ('[switch]$OarFclTrial','/DSTARTUP_OAR_FCL_TRIAL','SuiteFcl.cpp',
                      '[FclCompletion]','[OarBatch]','OarFclTrialTest.exe'):
            self.assertIn(token,build)
        for name in ('Beta1.ini','ActiveStartupSuite.ini'):
            original = (root/'startup/suite'/name).read_bytes()
            self.assertNotIn(b'[FclCompletion]',original)
            self.assertNotIn(b'[OarBatch]',original)

    def test_pair(self):
        for enabled, audit, mode in ((1,1,'audit'),(0,0,'control'),(1,0,'fast')):
            tail = f'Enabled={enabled}\nAudit={audit}'.encode()
            self.assertEqual(settings(b'x\n[FclCompletion]\n'+tail+b'\n[OarBatch]\n'+tail,b'x'),(enabled,audit))
            self.assertEqual(measure(suite(enabled,audit),3,enabled,audit)['mode'], mode)

    def test_partial_or_unsupported(self):
        with self.assertRaises(ValueError):
            settings(b'x\n[FclCompletion]\nEnabled=1\nAudit=0\n[OarBatch]\nEnabled=0\nAudit=0',b'x')
        for old, new in [('polls=1','polls=2'),('joined=1','joined=0'),('installed=1','installed=0'),
                         ('adds=205','adds=204'),('wait_ns=11','wait_ns=13'),('submods=3324','submods=3323'),('checked=12','checked=11'),('different=0','different=1'),
                         ('updates=3320100','updates=3320099'),('proven=12','proven=11')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measure(suite(1,1).replace(old,new),3,1,1)

    def test_disabled(self):
        with self.assertRaises(ValueError):
            measure(suite(0,0)+'\nOAR_BATCH_START installed=1 audit=0',3,0,0)

    def test_timers(self):
        log = '  Adding mods: 987ms\n  Total: 1234ms\n' + ''.join(
            f'  Updating animations in submods: {n}ms\n  Total: {n+5}ms\n' for n in range(1,18))
        data = components(log)
        self.assertEqual([data[k] for k in ('first_s','second_s','third_s','updates_s')],[1.234,.006,.007,.003])
        with self.assertRaises(ValueError):
            components(log.replace('  Total: 22ms',''))

    def test_order_and_flags(self):
        def sample(seq, order, members):
            return dict(evidence={},window=dict(coverage={}),
                        inputs=[dict(base=1,requests=3,members=members,verified=2,sequence=seq)],
                        projects=[dict(names=4,lists=1,rows=2,order=order)])
        ref = sample(1,2,3)
        self.assertEqual(check_content(ref,sample(0,1,3)),[False])
        for other in (sample(1,3,3),sample(0,1,2)):
            with self.assertRaises(ValueError):
                check_content(ref,other)

    def test_seven_log_summary(self):
        # Exercise the full assembly, including payload hashing followed by
        # group hashing. No Windows key or real player logs in the fixture.
        c = capture
        data = b'base\n[FclCompletion]\nEnabled=1\nAudit=1\n[OarBatch]\nEnabled=1\nAudit=1'
        payload = {'ActiveStartupSuite.ini':sha256(data).hexdigest().upper()}
        providers = {key.lower():value for key,value in (
            (c.FCL+'.dll',c.DLL),(c.FCL+'.ini',c.INI),(c.OAR+'.dll',c.OAR_SHA),(c.KID+'.dll',c.ORIGINAL))}
        coverage = {'verify-mismatch':9}
        records = {'session.json':dict(game_pid=3,game='2026-12-15T00:00:00'),
                   'deployment.json':dict(providers=providers,payload=payload),
                   'arrival.json':{},'comparison.json':dict(runs=[dict(window=dict(coverage=coverage))])}
        listeners = [dict(plugin=n,observed_ms=i+1,min_ms=i,max_ms=i+2,same_read=False)
                     for i,n in enumerate([c.FCL+'.dll',c.OAR+'.dll']+list(range(280)))]
        logs = {'ActiveStartupSuite':suite(1,1),
                'LoadAccel':'] first call +1', 'Modex':'Cached 9809 cells from 1926 mods. Raw records 134529',
                c.KID:'', c.OAR:'  Adding mods: 1ms\n  Total: 2ms\n' +
                '  Updating animations in submods: 1ms\n  Total: 3ms\n'*17, c.FCL:''}
        from collections import Counter
        with patch.multiple(c, load=lambda p:records[p.name], log=lambda p,n:logs[n],
                            archive=lambda p,t,n:(b'',dict.fromkeys(n,'hash')),
                            timing=lambda p:(None,listeners), intervals=lambda *args:listeners,
                            distribution=lambda t:Counter(test=5786),
                            outcome=lambda t:dict(fast=0,coverage=coverage),
                            groups=lambda t:dict(flags=Counter(test=1434),projects=Counter(test=17))), \
             patch.object(Path,'read_bytes',lambda p:b'base' if 'Ref1' in str(p) else data):
            result = c.summarize(Path('trial/B1'))
            self.assertEqual(len(result['logs']),7)
            self.assertEqual(len(result['submod_ms']),17)
            self.assertEqual(result['evidence']['flags']['count'],1434)
            self.assertEqual((result['fcl_s'],result['oar_s']),(.001,.002))
            providers['fastercelllookup.dll']='changed'
            with self.assertRaises(ValueError):
                c.summarize(Path('trial/B1'))

    def test_replay(self):
        p = Mock()
        p.__truediv__ = Mock(return_value=p)
        with patch('startup.oar.capture_oarfcl.summarize',return_value={'logs':7}):
            p.read_bytes.return_value = encode({'logs':7})
            self.assertEqual(replay(p),{'logs':7})
            p.read_bytes.return_value += b'\n'
            with self.assertRaises(ValueError):
                replay(p)
