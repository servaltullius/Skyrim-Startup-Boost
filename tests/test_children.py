import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "startup"))
from children.compare import parse, oar_end_marker, data_listeners


class RegistrationTests(unittest.TestCase):
    def log(self, mode="fast", **fields):
        values = dict(
            calls=800,
            player=516,
            zero=2,
            checks=0 if mode == "base" else 513,
            present=1,
            added=513,
            direct=257 if mode == "fast" else 0,
            mismatches=0,
            foreign=0,
            disabled="false",
            engine_ns=33,
            search_ns=0 if mode == "base" else 15,
            player_ns=54,
            total_ns=65,
            length=513,
            tid=123,
        )
        values.update(fields)
        return (
            f"[I] CHILD1 456 {('base', 'audit', 'fast').index(mode)}\n"
            "[I] CHILDEND1 " + " ".join(map(str, values.values())) + "\n"
        )

    def test_three_paths(self):
        for mode in ("base", "audit", "fast"):
            data = parse(self.log(mode), 456, mode)
            self.assertEqual(data["direct"], 257 if mode == "fast" else 0)
            self.assertEqual(data["added"], 513)

    def test_wrong_session_or_missing_comparison(self):
        for log, pid in [
            (self.log("audit"), 456),
            (self.log(), 457),
            (self.log() * 2, 456),
            (self.log().splitlines()[0], 456),
            (self.log() + "CHILDEND1\n", 456),
        ]:
            with self.subTest(pid=pid, log=log), self.assertRaises(ValueError):
                parse(log, pid, "fast")

    def test_no_reordered_or_partial_records(self):
        start, end = self.log().splitlines()
        for bad in [end + "\n" + start, start + "suffix\n" + end, start + "\n" + end + " 0"]:
            with self.assertRaises(ValueError):
                parse(bad, 456, "fast")
        with self.assertRaises(ValueError):
            parse(self.log() + "CHILDSAVE1 false 2579x", 456, "fast", True)

    def test_inconsistent_results(self):
        for field, value in dict(
            calls=0,
            checks=512,
            present=0,
            direct=258,
            mismatches=1,
            foreign=1,
            disabled="true",
            engine_ns=-1,
            search_ns=0,
            player_ns=47,
            total_ns=52,
            length=514,
            tid=0,
        ).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                parse(self.log(**{field: value}), 456, "fast")

    def test_stopped_by_save(self):
        save = self.log() + "[I] CHILDSAVE1 false 257\n"
        self.assertEqual(parse(save, 456, "fast", True)["direct"], 257)
        for log in [
            self.log(),
            save.replace("false 257", "true 257"),
            save.replace("false 257", "false 258"),
        ]:
            with self.assertRaises(ValueError):
                parse(log, 456, "fast", True)
        with self.assertRaises(ValueError):
            parse(save, 456, "fast")


class MenuBoundaryTests(unittest.TestCase):
    def test_ignore_save_animation_work_after_menu(self):
        t = datetime.fromisoformat("2026-12-12T23:59:55+09:00")
        marks = dict(game=t, data=t + timedelta(seconds=1), menu=t + timedelta(seconds=8))
        first = "[23:59:58.000]   Total: 25ms\n[23:59:59.032]   Total: 5ms\n"
        last = "[00:00:01.777]   Total: 7ms\n"
        save = "[00:00:03.000]   Total: 0ms\n[00:00:25.000]   Total: 1ms\n"
        self.assertEqual(oar_end_marker(first + last + save, marks), t + timedelta(milliseconds=6777))
        for log in [first + save, last + first, first + last + last]:
            with self.assertRaises(ValueError):
                oar_end_marker(log, marks)


class ListenerRoutingTests(unittest.TestCase):
    def test_callback_order_comes_from_delivery_log(self):
        names = [
            "FasterCellLookup",
            "Extra",
            "OpenAnimationReplacer",
            "po3_KeywordItemDistributor",
            "SkyPatcher",
            "wheeler",
        ]
        plugins = "".join(
            f"plugin {name}.DLL (v1) loaded correctly (handle {i})\n"
            for i, name in reversed(list(enumerate(names, 1)))
        )
        messages = [f"sending message type 8 to plugin {n}\n" for n in range(1, 7)]
        log = plugins + "".join(messages)
        self.assertEqual(data_listeners(log)["fcl_to_oar_exclusive"], 1)
        for broken in [
            log + messages[0],
            log.replace(messages[4], ""),
            log.replace(messages[0], messages[0].replace("plugin 1", "plugin 9")),
            plugins + "".join(reversed(messages)),
        ]:
            with self.assertRaises(ValueError):
                data_listeners(broken)
