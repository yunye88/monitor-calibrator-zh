# -*- coding: utf-8 -*-
"""插件加载器与简体中文插件的冒烟测试。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from calibrator import plugins  # noqa: E402


class PluginLoaderTests(unittest.TestCase):
    def test_bundled_zh_cn_manifest(self):
        found = {p.name: m for p, m in plugins.iter_plugins()}
        self.assertIn("zh-CN", found)
        manifest = found["zh-CN"]
        self.assertEqual(manifest["id"], "zh-CN")
        self.assertEqual(manifest.get("lang"), "zh-CN")
        self.assertTrue((ROOT / "plugins" / "zh-CN" / manifest.get("entry", "plugin.py")).is_file())

    def test_skips_folders_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "not-a-plugin").mkdir()
            (Path(tmp) / "broken" ).mkdir()
            (Path(tmp) / "broken" / "plugin.json").write_text("{oops", encoding="utf-8")
            self.assertEqual(plugins.iter_plugins(Path(tmp)), [])

    def test_language_switch_returns_english(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]);"
            "from calibrator import plugins; plugins.load_all();"
            "from calibrator.camera import server;"
            "import pathlib; print(server.PAGE, 'Another device' in server.BUSY_PAGE)"
        )
        env = dict(os.environ, MC_LANG="en")
        out = subprocess.run([sys.executable, "-c", code, str(ROOT)], env=env,
                             capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertIn(str(ROOT / "calibrator" / "camera" / "page.html"), out)
        self.assertTrue(out.endswith("True"))


class ZhCnPluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaded = plugins.load_all(ROOT / "plugins")
        cls.mod = [m for m in cls.loaded if m.__name__.endswith("zh_CN")]

    def test_plugin_is_loaded(self):
        self.assertEqual(len(self.mod), 1)

    def test_translations(self):
        zh = sys.modules["mc_plugins.zh_CN.zh"]
        self.assertEqual(zh.tr("Calibrate"), "开始校准")
        self.assertEqual(zh.tr("Ready. 3 calibrations found for DELL E2417H."),
                         "就绪。为 DELL E2417H 找到 3 份可用校准。")
        self.assertEqual(zh.tr("Calibrate"), "开始校准")  # 幂等

    def test_camera_page_switched(self):
        from calibrator.camera import server
        self.assertEqual(Path(server.PAGE), ROOT / "plugins" / "zh-CN" / "page.html")
        page = Path(server.PAGE).read_text(encoding="utf-8")
        self.assertIn("{{DISPLAY}}", page)
        self.assertIn("另一台设备已连接", server.BUSY_PAGE)


if __name__ == "__main__":
    unittest.main()