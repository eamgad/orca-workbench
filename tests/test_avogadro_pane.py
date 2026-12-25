"""Tests of the 3D pane: the window driving a fake Avogadro over a real socket.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QSettings  # noqa: E402

from fake_avogadro import FakeAvogadro  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STUB_ORCA = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


class PaneTestCase(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.socket_name = f"avo-pane-{os.getpid()}-{id(self)}"
        self.settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        self.settings.set_avogadro_socket(self.socket_name)
        self.window = MainWindow(self.settings)
        self.window.avogadro_bridge.start_timeout = 4.0
        self.window.avogadro_bridge.request_timeout = 2.0
        self.window.show()
        self.app.processEvents()
        self._peers: list[FakeAvogadro] = []

    def tearDown(self):
        for peer in self._peers:
            peer.stop()
        self.window.avogadro_bridge.stop_instance()
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    # -- helpers -------------------------------------------------------
    def peer(self, mode: str = "ok") -> FakeAvogadro:
        peer = FakeAvogadro(self.socket_name, mode=mode).start()
        self._peers.append(peer)
        return peer

    def load_water(self) -> None:
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        self.assertTrue(self.window.load_xyz_file(target))

    def wait_idle(self, timeout: float = 60.0) -> bool:
        end = time.time() + timeout
        started = time.time()
        while time.time() < end:
            self.app.processEvents()
            if not self.window.avogadro_bridge.is_busy() and time.time() - started > 0.15:
                return True
            time.sleep(0.01)
        return False

    def send(self) -> None:
        self.window.avogadro.send_button.click()
        self.assertTrue(self.wait_idle())

    def pull(self) -> None:
        self.window.avogadro.pull_button.click()
        self.assertTrue(self.wait_idle())


class WorkingPaneTests(PaneTestCase):
    def test_send_puts_the_geometry_in_avogadro(self):
        peer = self.peer()
        self.load_water()
        self.send()
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertIn("Sent 3 atoms", self.window.avogadro.status_text())
        self.assertIn("0.1173", peer.molecule)
        self.assertEqual(peer.molecule.splitlines()[0], "3")

    def test_send_draws_the_picture_avogadro_rendered(self):
        self.peer()
        self.load_water()
        self.send()
        self.assertTrue(self.window.avogadro.has_picture())
        render = [r for r in self._peers[0].requests if r["method"] == "renderImage"]
        self.assertEqual(len(render), 1)
        self.assertIn("fileName", render[0]["params"])
        # Native size: asking for another shape makes Avadro pad the picture
        # with bars instead of framing the molecule.
        self.assertNotIn("width", render[0]["params"])

    def test_take_back_refills_the_table_and_the_input(self):
        peer = self.peer()
        self.load_water()
        self.send()
        self.pull()
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertEqual(len(self.window.atoms), 3)
        self.assertAlmostEqual(self.window.atoms[1].y, 0.96, places=6)
        self.assertIn("0.96000000", self.window.input_preview.toPlainText())
        self.assertIn("edited in Avogadro", self.window.file_label.text())
        self.assertIn("taken back from Avogadro", self.window.log_view.toPlainText())

    def test_what_is_pulled_is_what_orca_is_given(self):
        self.peer()
        self.load_water()
        self.settings.set_orca_path(STUB_ORCA)
        self.send()
        self.pull()
        self.window.run_job()
        deadline = time.time() + 30
        while time.time() < deadline and not os.path.isfile(
            os.path.join(self.window.folder, "water_sp.inp")
        ):
            self.app.processEvents()
            time.sleep(0.01)
        with open(os.path.join(self.window.folder, "water_sp.inp"), "r", encoding="utf-8") as fh:
            written = fh.read()
        self.assertIn("0.96000000", written)
        deadline = time.time() + 60
        while time.time() < deadline and self.window.runner.is_running():
            self.app.processEvents()
            time.sleep(0.01)

    def test_open_connects_without_starting_anything(self):
        self.peer()
        self.window.avogadro.open_button.click()
        self.assertTrue(self.wait_idle())
        self.assertIn("2.1.0", self.window.avogadro.status_text())
        self.assertTrue(self.window.avogadro_bridge.is_connected())


class FailureTests(PaneTestCase):
    def test_avogadro_not_installed(self):
        self.settings.set_avogadro_path(os.path.join(self.folder, "nowhere", "avogadro2.exe"))
        self.load_water()
        self.send()
        message = self.window.avogadro.error_text()
        self.assertIn("Avogadro was not found at", message)
        self.assertIn("avogadro2.exe", message)
        self.assertIn("Settings > Avogadro executable", message)
        self.assertFalse(self.window.avogadro.has_picture())

    def test_avogadro_not_running_when_taking_back(self):
        self.load_water()
        self.pull()
        message = self.window.avogadro.error_text()
        self.assertIn("Avogadro is not running", message)
        self.assertIn("Open Avogadro", message)
        self.assertEqual(self.window.atoms[1].y, 0.7572)  # table untouched

    def test_socket_does_not_answer(self):
        self.peer(mode="silent")
        self.load_water()
        self.send()
        message = self.window.avogadro.error_text()
        self.assertIn("did not answer", message)
        self.assertIn(self.socket_name, message)

    def test_avogadro_exits_while_starting(self):
        script = os.path.join(self.folder, "broken-avogadro.sh")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\nexit 3\n")
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
        self.settings.set_avogadro_path(script)
        self.load_water()
        self.send()
        message = self.window.avogadro.error_text()
        self.assertIn("exited while it was starting", message)
        self.assertIn("exit code 3", message)

    def test_version_without_the_calls_we_need(self):
        self.peer(mode="old")
        self.load_water()
        self.send()
        # An older Avogadro can still be sent a geometry; it just cannot
        # confirm or draw it, and the pane says so.
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertIn("older than 2.1", self.window.avogadro.status_text())
        self.assertFalse(self.window.avogadro.has_picture())

    def test_version_without_render(self):
        self.peer(mode="no_render")
        self.load_water()
        self.send()
        self.assertEqual(self.window.avogadro.error_text(), "")
        self.assertIn("cannot render a picture", self.window.avogadro.status_text())
        self.assertFalse(self.window.avogadro.has_picture())

    def test_pull_refused_by_avogadro(self):
        self.peer(mode="no_get")
        self.load_water()
        self.pull()
        self.assertIn("getMolecule", self.window.avogadro.error_text())
        self.assertIn("2.1", self.window.avogadro.error_text())


class AfterJobTests(PaneTestCase):
    def test_finished_job_sends_the_coordinates_orca_reported(self):
        peer = self.peer()
        self.load_water()
        self.settings.set_orca_path(STUB_ORCA)
        self.window.avogadro.open_button.click()
        self.assertTrue(self.wait_idle())
        self.window.run_job()
        deadline = time.time() + 60
        while time.time() < deadline and self.window.summary.status_text() == "Running…":
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(self.wait_idle())
        self.assertIn("coordinates ORCA reported", peer.molecule)
        self.assertIn("0.1173", peer.molecule)


if __name__ == "__main__":
    unittest.main(verbosity=2)
