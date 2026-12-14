"""Baseline, actual DLL selection and first installed-mode reuse guards."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from startup.patterns.verify import actual
from startup.overlap.verify import other_components


class InstalledTests(TestCase):
    def test_per_run_selection(self):
        with TemporaryDirectory() as path:
            t=Path(path)
            old={'a.dll':'base','b.dll':'same'}
            (t/'before.json').write_text(json.dumps({'plugins':old}))
            self.assertEqual(actual(t/'B1')['plugins'],old)
            (t/'compiler-B1').mkdir()
            with patch('compiler.verify.run_proof',return_value={'modules':{'a.dll':'PGO'}}) as proof:
                self.assertEqual(actual(t/'B1')['plugins'],{**old,'a.dll':'PGO'})
                proof.assert_called_once_with(t/'B1')
                self.assertEqual(actual(t/'B2')['plugins'],old)
            with patch('compiler.verify.run_proof',side_effect=ValueError):
                with self.assertRaises(ValueError):actual(t/'B1')

    def test_installed_mode_on_first_launch(self):
        with TemporaryDirectory() as path:
            t=Path(path)/'B1'
            t.mkdir()
            (t/'arrival.json').write_text('{"pid":11,"tid":13}')
            (t/'session.json').write_text('{"game_pid":11}')
            (t/'PGLite.log').write_text('StartupReuse1 pgData\nStartupReuse1 pgFace\n')
            for flag,v in [(True,2),(False,1)]:
                with patch('startup.overlap.verify.parse',side_effect=[{'tid':13},{'tid':14}]) as parse:
                    other_components(t,installed=flag)
                    self.assertEqual([i.args[3] for i in parse.call_args_list],[v,v])
            (t/'arrival.json').write_text('{"pid":12,"tid":13}')
            with self.assertRaises(ValueError):other_components(t,installed=True)
