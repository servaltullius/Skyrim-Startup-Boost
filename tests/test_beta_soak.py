import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, PropertyMock, patch

from startup.suite.harness import beta_soak as beta
from startup.suite.harness import installed as a


class BetaSoakTest(unittest.TestCase):
    def setUp(self):
        local = TemporaryDirectory()
        self.addCleanup(local.cleanup)
        t = self.t = object.__new__(beta.BetaTrial)
        t.d = Path(local.name)
        t.clone = t.d / "clone"
        t.src = t.d / "source"
        t.root = t.d
        t.return_to_new_save = False
        for folder in (t.clone, t.src):
            (folder / "saves").mkdir(parents=True)
        t.pid = 73
        t.phase = 0
        t.loading = None
        t.saved = {}
        t.own = Mock()
        t.probe = Mock(return_value={"messageBoxOpen": True})
        t.check_isolated_load = Mock(return_value=a.MISSING)
        t.api = Mock(return_value={"count": 0})

    def test_papyrus_actor_can_send_self_field(self):
        actor = {"form": "0x14"}
        self.t.play_call("papyrus", action="call", self=actor)
        self.t.api.assert_called_once_with("papyrus", action="call", self=actor)
        args = inspect.signature(a.Trial.api).bind(self.t, "papyrus", action="call", self=actor)
        self.assertEqual(args.arguments["body"]["self"], actor)

    def test_save_whitelist_and_both_sides_of_the_pair(self):
        t = self.t
        name = a.SLOT + "_Play_0"
        for invalid in (a.SLOT, name + ".bak", "../slot", a.SLOT + "_Play_3"):
            with self.assertRaises(ValueError):
                t.play_call("game", action="save", name=invalid)
        t.play_call("game", action="save", name=name)
        t.api.assert_called_with("game", action="save", name=name)
        t.api.reset_mock()
        (t.clone / "saves" / (name + ".skse")).touch()
        with self.assertRaises(ValueError):
            t.play_call("game", action="save", name=name)
        t.phase = 3
        name = a.SLOT + "_Play_3"
        (t.src / "saves" / (name + ".ess")).touch()
        with self.assertRaises(ValueError):
            t.play_call("game", action="save", name=name)
        t.api.assert_not_called()

    def test_reload_needs_stable_verified_files(self):
        t = self.t
        slot = a.SLOT + "_Play_0"
        for name in (a.SLOT, slot, "other"):
            with self.assertRaises(ValueError):
                t.play_call("game", action="load", name=name)
        t.api.assert_not_called()
        t.saved[slot] = ["verified", "pair"]
        t.check_save = Mock(return_value=["verified", "changed"])
        with self.assertRaises(ValueError):
            t.play_call("game", action="load", name=slot)
        t.check_save.return_value = t.saved[slot]
        t.play_call("game", action="load", name=slot)
        self.assertEqual(t.loading, slot)

    def test_rejects_ambiguous_list(self):
        row = dict(count=1, returned=1, truncated=False, saves=[dict(name="slot")])
        self.assertTrue(beta.slot_present(row, "slot"))
        for update in (dict(count=2), dict(returned=0), dict(truncated=True), dict(saves=[dict(name="other")])):
            self.assertFalse(beta.slot_present(row | update, "slot"))

    def control(self):
        t = self.t
        t.tag = "T999"
        t.comparison = None
        t.lock = t.d / "lock"
        t.start = Mock()
        t.measure = Mock()
        t.first_load = Mock()
        t.quit = Mock()
        t.recover = Mock()
        beta.record(t.d / "session.json", {"gameProcessId": t.pid})
        plan = dict(pair={}, suite={}, mode="release-off")
        return patch.object(beta, "read", return_value=plan)

    def test_only_the_plugin_may_differ_from_the_reference(self):
        t = self.t
        dll, ini = a.PAIR
        t.run = Mock()
        t.comparison = None
        reference = {dll: a.RC2_DLL, ini: "settings"}
        plan = dict(pair={}, mode="image-trial", image_display="3840x2160")

        def attempt(suite):
            def read(path):
                return {"plan.json": plan | {"suite": suite}, "winner.json": reference}.get(path.name, {})
            (t.d / "route.json").unlink(missing_ok=True)
            with patch.object(beta, "read", side_effect=read), patch.object(a, "was_restored", return_value=True):
                t.exercise(return_to_new_save=True, manager="published")
        for suite in (reference | {dll: "0" * 64}, {dll: a.RC4_DLL, ini: "changed"}):
            with self.assertRaisesRegex(ValueError, "verified RC build"):
                attempt(suite)
        t.run.assert_not_called()
        attempt(reference | {dll: a.RC4_DLL})
        t.run.assert_called_once_with(diagnostic=False, manager="published")

    def test_control_recovery_exception_records_ownership_and_renews(self):
        t = self.t
        with self.control(), patch.object(a, "busy", side_effect=[True, False]), \
                patch.object(a.Trial, "lease", new_callable=PropertyMock, return_value="test"), \
                patch.object(a, "ps", return_value={"renewed": True}) as renew:
            t.recover.side_effect = ValueError("disk changed")
            with self.assertRaisesRegex(ValueError, "disk changed"):
                t.exercise(stress=True)
        t.quit.assert_called_once()
        self.assertEqual(beta.read(t.d / "manual-recovery.json")["gameProcessId"], t.pid)
        renew.assert_called_once_with(t.lock, "renew", "-Id", "test", "-LeaseMinutes", 60)
        t.measure.assert_called_once_with(t.start.return_value, diagnostic=True)

    def test_quit_failure_avoids_recovery_while_process_is_live(self):
        t = self.t
        with self.control(), patch.object(a, "busy", return_value=True):
            t.quit.side_effect = ValueError("busy")
            t.preserve_recovery = Mock()
            with self.assertRaisesRegex(ValueError, "busy"):
                t.exercise()
        t.recover.assert_not_called()
        t.preserve_recovery.assert_called_once()

    @patch.object(a, "missing_plugins")
    def test_return_slot_is_explicit_and_rechecks_the_new_indoor_pair(self, missing):
        t = self.t
        t.phase = 5
        self.assertEqual(t.return_slot(), a.SLOT)
        t.return_to_new_save = True
        new = a.SLOT + "_Play_0"
        with self.assertRaises(ValueError):
            t.return_slot()
        t.saved[new] = ["indoor", "pair"]
        t.check_save = Mock(return_value=t.saved[new])
        missing.return_value = a.MISSING
        with self.assertRaises(ValueError):
            t.return_slot()
        missing.return_value = set()
        for wrong in (a.SLOT, a.SLOT + "_Play_3"):
            with self.assertRaises(ValueError):
                t.play_call("game", action="load", name=wrong)
        t.api.assert_not_called()
        t.play_call("game", action="load", name=new)
        t.api.assert_called_once_with("game", action="load", name=new)
        t.check_save.return_value = ["changed", "pair"]
        with self.assertRaises(ValueError):
            t.play_call("game", action="load", name=new)

    def test_no_unexpected_command(self):
        with self.assertRaises(ValueError):
            self.t.play_call("console", command="coc Riverwood")
        self.t.api.assert_not_called()
        self.t.phase = 6
        self.t.play_call("console", command="coc Riverwood")
        self.t.api.assert_called_once_with("console", command="coc Riverwood")

    def test_rejects_wrong_game_and_unexpected_prompts(self):
        t = self.t
        prompt = dict(messageBoxOpen=True, openMenus=["MessageBoxMenu"])
        for pid, phase, slot in [(54, 5, a.SLOT), (73, 0, a.SLOT), (73, 5, "wrong"), (73, 5, a.SLOT)]:
            t.poll_load = Mock(return_value=({"pid": pid}, prompt))
            t.phase, t.loading = phase, slot
            with self.assertRaises(ValueError):
                t.wait_ready()
        t.api.assert_called_once_with("menu", action="describe")

    @patch.object(beta.time, "sleep")
    def test_single_expected_warning(self, sleep):
        t = self.t
        t.phase, t.loading = 5, a.SLOT
        prompt = dict(messageBoxOpen=True, openMenus=["MessageBoxMenu"])
        t.poll_load = Mock(return_value=({"pid": t.pid}, prompt))
        with patch.object(beta, "exact_warning", return_value=True):
            with self.assertRaises(ValueError):
                t.wait_ready()
        t.api.assert_called_with("menu", action="accept", index=0)
        self.assertEqual(t.api.call_count, 2)
        self.assertIsNone(t.loading)
        self.assertTrue((t.d / "reload-confirmation.json").exists())
