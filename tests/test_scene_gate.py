import unittest
from startup.suite.harness.review_scene import guard, scene


class SceneTrialTests(unittest.TestCase):
    def test_activation_and_counters(self):
        log = (
            "SCENE_REGISTRY enabled NG 2.17.1\n"
            "SCENE_REGISTRY packages=37 inserted=1472 existing=0 invalid=0 outside=0 restored=true"
        )
        self.assertEqual(guard(log, True)["inserted"], 1472)
        self.assertEqual(guard("", False), {})
        for before, after in (
            ("existing=0", "existing=1"),
            ("outside=0", "outside=1"),
            ("invalid=0", "invalid=1"),
            ("true", "false"),
            ("1472", "1471"),
        ):
            with self.assertRaises(ValueError):
                guard(log.replace(before, after), True)
        with self.assertRaises(ValueError):
            guard(log, False)
        with self.assertRaises(ValueError):
            guard("", True)

    def test_reordered_and_incomplete_inputs(self):
        files = [
            f"InitializeScenes: Finished parsing file {i}.{ext}"
            for i in range(37)
            for ext in ("slr", "yaml")
        ]
        suffix = "\nLoaded 37 Packages (1472 scenes | 147916 categories)\nLibrary loaded in 1200.12ms"
        a = "\n".join(files) + suffix
        self.assertEqual(scene(a), scene("\n".join(reversed(files)) + suffix))
        for bad in (a.replace("1472", "1471"), a.split("\n", 1)[1], a + "\nInitializeScenes: Failed"):
            with self.assertRaises(ValueError):
                scene(bad)
