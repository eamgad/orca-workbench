"""The same pane, against a real Avogadro 2.

These tests are skipped unless ORCA_WORKBENCH_AVOGADRO names an executable that
starts Avogadro 2.1 or newer. On a machine with a display that is just
``avogadro2``. Without one, use tests/run_avogadro_headless.sh, which runs a
real Avogadro under Xvfb with Mesa's software renderer:

    AVOGADRO_BIN=/path/to/AppRun \\
    ORCA_WORKBENCH_AVOGADRO=$PWD/tests/run_avogadro_headless.sh \\
    python -m unittest tests.test_avogadro_real -v
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QSettings  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

AVOGADRO = os.environ.get("ORCA_WORKBENCH_AVOGADRO", "")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


@unittest.skipUnless(AVOGADRO, "set ORCA_WORKBENCH_AVOGADRO to test a real Avogadro")
class RealAvogadroTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.socket_name = f"avo-real-{os.getpid()}"
        settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        settings.set_avogadro_socket(self.socket_name)
        settings.set_avogadro_path(AVOGADRO)
        self.window = MainWindow(settings)
        self.window.avogadro_bridge.start_timeout = 90.0
        self.window.avogadro_bridge.request_timeout = 30.0
        self.window.show()
        self.app.processEvents()
        water = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, water)
        self.assertTrue(self.window.load_xyz_file(water))

    def tearDown(self):
        self.window.avogadro_bridge.stop_instance()
        self.window.close()
        self.app.processEvents()
        if not sys.platform.startswith("win"):
            subprocess.run(
                ["pkill", "-f", self.socket_name], check=False,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        self._tmp.cleanup()

    def wait_idle(self, timeout: float = 120.0) -> bool:
        end = time.time() + timeout
        started = time.time()
        while time.time() < end:
            self.app.processEvents()
            if not self.window.avogadro_bridge.is_busy() and time.time() - started > 0.3:
                return True
            time.sleep(0.02)
        return False

    def test_real_avogadro_round_trip(self):
        self.window.avogadro.open_button.click()
        self.assertTrue(self.wait_idle())
        status = self.window.avogadro.status_text()
        self.assertIn("Connected to Avogadro", status)
        self.assertIn("2.1", status)
        self.assertEqual(self.window.avogadro.error_text(), "")

        self.window.avogadro.send_button.click()
        self.assertTrue(self.wait_idle())
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertTrue(self.window.avogadro.has_picture())

        self.window.avogadro.pull_button.click()
        self.assertTrue(self.wait_idle())
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertEqual(len(self.window.atoms), 3)
        self.assertAlmostEqual(self.window.atoms[0].z, 0.1173, places=4)
        self.assertIn("Took 3 atoms back", self.window.avogadro.status_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
