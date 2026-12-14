import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "startup"))
from combo.compare import graphics, shader_counters


class GraphicsChecks(unittest.TestCase):
    LOG = (
        "AsyncShaderStartup 1.0.3 (MIT)\n"
        "configured (AsyncPixelShader=1, NvapiDrsPool=1, D3dCompileCache=0)\n"
        "[AsyncPixelShader] SUMMARY at kDataLoaded: queued 20, compiled 20, failed 0, "
        "syncFallback 1 (backpressure 1), setShaderWaits 0, syncQi 0, drain 0.005 s\n"
        "[NvapiDrsPool] SUMMARY at kDataLoaded: creates 5 (reused 4, fallback 0), "
        "loads 5 (hits 4, real 1 in 0.321 s), destroys 3 (deferred 3), "
        "mutations 0; retained-for-open-refs (openRefs 2)\n"
    )

    def test_counters_with_open_refs(self):
        result = shader_counters(self.LOG)
        self.assertEqual(result["driver"]["hits"], 4)
        self.assertEqual(result["driver"]["openRefs"], 2)
        self.assertEqual(result["pixel"]["drain_s"], 0.005)
        self.assertEqual(result["pixel"]["syncFallback"], 1)

    def test_bad_or_ambiguous_logging(self):
        for before, after in (
            ("failed 0", "failed 1"),
            ("compiled 20", "compiled 18"),
            ("loads 5", "loads 3"),
            ("mutations 0", "mutations 1"),
            ("D3dCompileCache=0", "D3dCompileCache=1"),
            ("[NvapiDrsPool]", "[other]"),
        ):
            with self.subTest(before=before), self.assertRaises(ValueError):
                shader_counters(self.LOG.replace(before, after))
        with self.assertRaises(ValueError):
            shader_counters(self.LOG * 2)

    def test_graphics_midnight_and_reversed_order(self):
        stamps = {
            "mo": "2026-12-12T23:59:40+09:00", "game": "2026-12-12T23:59:50+09:00",
            "skse_fcl": "2026-12-12T23:59:51+09:00", "input": "2026-12-13T00:00:08+09:00",
            "data": "2026-12-13T00:00:10+09:00", "menu": "2026-12-13T00:00:15+09:00",
            "loading_closed": "2026-12-13T00:00:15.002+09:00",
        }
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"FasterCellLookup.log").write_text("[2026-12-12 23:59:54.000] Phase: kPostPostLoad\n")
            (d/"SkyrimUpscaler.log").write_text("[23:59:58.000] Calling original D3D11CreateDeviceAndSwapChain\n")
            (d/"CommunityShaders.log").write_text(
                "[00:00:02.100] loading PBR texture set configs\n[00:00:05.000] Calling original Init3D\n")
            sec = graphics(d, stamps)
            self.assertEqual(sec["d3d_to_input"], 10)
            self.assertEqual(sec["mo_to_loading_closed"], 35.002)
            self.assertEqual(sec["pbr_to_init3d"], 2.9)
            with self.assertRaises(ValueError):
                graphics(d, dict(stamps, input="2026-12-13T00:00:04+09:00"))
