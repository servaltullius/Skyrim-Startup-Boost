import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from startup.suite.harness.materialize import materialize, render, rounds


class SuiteHarnessTests(unittest.TestCase):
    def test_round_modes_and_python_syntax(self):
        self.assertEqual(set(rounds()), set("A7 A8 A9 B17 B18 B19 B20 B21".split()))
        for tag in rounds():
            with self.subTest(round=tag):
                scripts = render(tag)
                for path, content in scripts.items():
                    self.assertNotIn(b"@ROUND@", content)
                    if path.suffix == ".py":
                        compile(content, str(path), "exec")
                self.assertEqual(
                    b"support/launcher.ps1" in scripts[Path("run.ps1")],
                    tag.startswith("B"),
                )
                integrity = scripts[Path("integrity.py")]
                self.assertEqual(b"saved=api(port" in integrity, tag in {"A7", "A8", "A9", "B19"})
                self.assertEqual(b"capture_posture" in integrity, tag == "A9")
                self.assertEqual(
                    b"D73B5FF1B66CF4AB9050C561436EDC0A26B70D82EC886C6B07265BE0B169C213"
                    in scripts[Path("common.ps1")],
                    tag in {"B20", "B21"},
                )

    def test_materialize_preserves_existing_trial(self):
        with tempfile.TemporaryDirectory() as scratch:
            checkout = Path(scratch)
            saved = materialize("A9", checkout)
            self.assertEqual(saved, checkout / ".local" / "opt2p1A9")
            for rel, content in render("A9").items():
                self.assertEqual((saved / rel).read_bytes(), content)
            with self.assertRaises(FileExistsError):
                materialize("A9", checkout)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell parser unavailable")
    def test_powershell_syntax_without_execution(self):
        parser = """
        Get-ChildItem -Recurse -Filter *.ps1 | ForEach-Object {
            $tokens = $errors = $null
            [void][System.Management.Automation.Language.Parser]::ParseFile(
                $_.FullName, [ref]$tokens, [ref]$errors)
            if ($errors.Count) { $errors | Out-String | Write-Output; exit 1 }
        }
        """
        with tempfile.TemporaryDirectory() as scratch:
            for tag in rounds():
                materialize(tag, Path(scratch))
            result = subprocess.run(
                ["pwsh", "-NoProfile", "-Command", parser],
                cwd=scratch, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, f"{result.stdout!r} {result.stderr!r}")
