from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from startup.formpages import direct


class DirectPages(TestCase):
    @staticmethod
    def files():
        return dict(control=dict(direct.ORIGINAL),plugins={'EngineFixes.dll':direct.PIN})

    def test_match_audit_to_artifact_set(self):
        from startup.reference.verify_direct import mesh_reference
        self.assertEqual(mesh_reference(True,True),direct.ROOT/'.local/formPageTrial/B1')
        self.assertEqual(mesh_reference(True),direct.ROOT/'.local/physicalBranchesTrial/B1')
        self.assertIsNone(mesh_reference(False))

    def test_parent_sources(self):
        direct.identity(self.files())
        for section in ('control','plugins'):
            base=self.files()
            base[section]['EngineFixes.dll']='modified'
            with self.assertRaises(ValueError):direct.identity(base)
        for name in direct.ORIGINAL:
            base=self.files()
            del base['control'][name]
            with self.assertRaises(ValueError):direct.identity(base)

    def test_always_enabled_in_direct_trial(self):
        with patch.object(direct,'load',return_value=self.files()),patch.object(direct,'proof') as page:
            direct.run_state(Path('trial/B1'))
            page.assert_called_once_with(Path('trial/B1'),order=(2,)*7)

    def test_never_enabled_in_stock(self):
        with patch.object(direct,'load',return_value=self.files()),patch.object(direct,'read',return_value='StartupFormPages1 start EngineFixes SKSE Load'):
            with self.assertRaises(ValueError):direct.run_state(Path('trial/A1'))
