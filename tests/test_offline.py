"""
Offline unit & integration test suite for MS Paint Agent.
Runs with zero GUI/desktop interaction on Windows (full suite) and Linux (cross-platform math + MCP checks).
"""

import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
EXAMPLES_DIR = REPO_ROOT / "examples"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


class TestCodeHygiene(unittest.TestCase):
    def test_all_python_files_compile_and_have_no_unused_imports(self):
        py_files = sorted(list(SCRIPTS_DIR.glob("*.py")) + list(EXAMPLES_DIR.rglob("*.py")))
        self.assertGreaterEqual(len(py_files), 7)
        for pyf in py_files:
            src = pyf.read_text(encoding="utf-8")
            compile(src, str(pyf), "exec")
            tree = ast.parse(src, filename=str(pyf))
            imports = {}
            used = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        imports[a.asname or a.name.split(".")[0]] = node.lineno
                elif isinstance(node, ast.ImportFrom):
                    for a in node.names:
                        imports[a.asname or a.name] = node.lineno
                elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    used.add(node.id)
            unused = [nm for nm in imports if nm not in used]
            self.assertEqual(unused, [], f"Unused imports in {pyf.name}: {unused}")

    def test_example_pass_plan_json_valid(self):
        plan_path = EXAMPLES_DIR / "custom_sumie_pass_plan.json"
        data = json.loads(plan_path.read_text(encoding="utf-8"))
        self.assertIn("passes", data)
        self.assertGreaterEqual(len(data["passes"]), 3)


class TestPureMathWorlds(unittest.TestCase):
    def test_all_builtin_worlds_render_valid_rgb(self):
        import math_worlds as mw

        self.assertEqual(len(mw.WORLDS), 6)
        for name, fn in mw.WORLDS.items():
            img = fn(128, 72, seed=42)
            self.assertEqual(img.shape, (72, 128, 3), f"Bad shape for {name}")
            self.assertEqual(img.dtype, np.uint8)
            self.assertGreater(float(img.std()), 5.0, f"Blank image for {name}")

    def test_sky_citadel_multilayer_renderer(self):
        import math_worlds as mw

        res = mw.WORLD_LAYER_RENDERERS["sky-citadel"](128, 72, seed=42)
        self.assertEqual(res["target"].shape, (72, 128, 3))
        self.assertEqual(len(res["layers"]), 4)

    def test_metamorphic_stage_synthesizer(self):
        meta_dir = EXAMPLES_DIR / "metamorphic_5stage"
        sys.path.insert(0, str(meta_dir))
        import generate_stages as gs

        img = gs.to_u8(gs.render_stage1_sunset(160, 90, seed=42))
        self.assertEqual(img.shape, (90, 160, 3))
        self.assertEqual(img.dtype, np.uint8)


class TestMCPServer(unittest.TestCase):
    def test_mcp_stdio_handshake_and_list_capabilities(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_capabilities", "arguments": {}}},
        ]
        stdin_text = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "mcp_server.py")],
            input=stdin_text, capture_output=True, text=True, check=True, timeout=15,
        )
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "mspaint-agent")
        tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
        for expected in ("list_capabilities", "calibrate", "simulate", "paint_world", "paint_image", "paint_procedural"):
            self.assertIn(expected, tool_names)
        caps = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertEqual(len(caps["worlds"]), 6)
        self.assertEqual(len(caps["styles"]), 10)


@unittest.skipUnless(sys.platform == "win32", "MSPaintDriver + paint_artwork offline tests run on Windows")
class TestWindowsOfflineEngine(unittest.TestCase):
    def test_driver_calibration_helpers_and_overwrite_guard(self):
        import mspaint_driver as md

        self.assertIn(md.get_windows_theme(), ("light", "dark"))
        self.assertGreaterEqual(md.get_system_dpi_scale(), 0.5)
        self.assertTrue(md._calibration_matches_display(
            {"screen_w": 1920, "screen_h": 1080, "dpi_scale": 1.25, "theme": "light"},
            1920, 1080, 1.25, "light",
        ))
        self.assertFalse(md._calibration_matches_display(
            {"screen_w": 1920, "screen_h": 1080, "dpi_scale": 1.0, "theme": "light"},
            1920, 1080, 1.25, "light",
        ))
        self.assertFalse(md._calibration_matches_display(
            {"screen_w": 1920, "screen_h": 1080, "dpi_scale": 1.25, "theme": "dark"},
            1920, 1080, 1.25, "light",
        ))

        # Verify save_paint_project refuses to overwrite an existing file when overwrite=False
        drv = md.MSPaintDriver(calibration={"screen_w": 1920, "screen_h": 1080}, use_uia=False, use_pen=False)
        with tempfile.TemporaryDirectory() as td:
            existing = Path(td) / "keep_me.paint"
            existing.write_bytes(b"existing-content")
            with self.assertRaises(FileExistsError):
                drv.save_paint_project(str(existing), overwrite=False)
            self.assertEqual(existing.read_bytes(), b"existing-content")
        drv.close()

    def test_simulate_writes_png_and_verifiable_stats_json(self):
        with tempfile.TemporaryDirectory() as td:
            out_png = Path(td) / "sim_test.png"
            subprocess.run(
                [
                    sys.executable, "-B", str(SCRIPTS_DIR / "paint_artwork.py"),
                    "--world", "stormy-lighthouse",
                    "--pass-plan", str(EXAMPLES_DIR / "custom_sumie_pass_plan.json"),
                    "--width", "120", "--height", "68",
                    "--simulate", "--output", str(out_png),
                ],
                capture_output=True, text=True, check=True, timeout=60,
            )
            self.assertTrue(out_png.exists())
            stats_path = Path(td) / "sim_test.stats.json"
            self.assertTrue(stats_path.exists())
            stats = json.loads(stats_path.read_text(encoding="utf-8"))
            self.assertEqual(stats["mode"], "simulate")
            self.assertGreater(stats["total_strokes"], 50)
            self.assertIn("psnr_db", stats)
            self.assertIn("passes", stats)

    def test_simulate_pixel_art_and_cel_shading_stats(self):
        with tempfile.TemporaryDirectory() as td:
            for st in ("pixel-art", "cel-shading"):
                out_png = Path(td) / f"{st}.png"
                subprocess.run(
                    [
                        sys.executable, "-B", str(SCRIPTS_DIR / "paint_artwork.py"),
                        "--world", "stormy-lighthouse", "--style", st,
                        "--width", "96", "--height", "64",
                        "--simulate", "--output", str(out_png),
                    ],
                    capture_output=True, text=True, check=True, timeout=60,
                )
                self.assertTrue(out_png.exists())
                stats = json.loads((Path(td) / f"{st}.stats.json").read_text(encoding="utf-8"))
                self.assertEqual(stats["style"], st)
                self.assertGreater(stats["total_strokes"], 0)


if __name__ == "__main__":
    unittest.main()
