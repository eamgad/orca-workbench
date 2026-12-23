"""The log name a run writes: one per charge, and never over an old one.

The three states of one molecule used to write the same job_sp.out, so the
neutral, the cation and the anion replaced each other. The log name now carries
the charge, and a name that is already taken is skipped rather than reused.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QSettings  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.geometry import Atom  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

WATER = [Atom("O", 0.0, 0.0, 0.0), Atom("H", 0.0, 0.76, -0.47),
         Atom("H", 0.0, -0.76, -0.47)]


class LogNameTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        settings = Settings(QSettings(os.path.join(self.folder, "s.ini"),
                                      QSettings.IniFormat))
        self.window = MainWindow(settings)
        self.window.show()
        self.window.set_atoms(list(WATER), "aa_opt_freq.xyz")
        self.window.folder = self.folder
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def log_name(self, charge: int) -> str:
        self.window.charge_spin.setValue(charge)
        return os.path.basename(self.window.job_paths()[2])

    def test_the_charge_names_the_log(self):
        self.assertEqual(self.log_name(0), "aa_opt_freq_sp.out")
        self.assertEqual(self.log_name(1), "aa_opt_freq_sp_cat.out")
        self.assertEqual(self.log_name(-1), "aa_opt_freq_sp_an.out")
        self.assertEqual(self.log_name(2), "aa_opt_freq_sp_q+2.out")
        self.assertEqual(self.log_name(-2), "aa_opt_freq_sp_q-2.out")

    def test_the_input_keeps_its_own_name(self):
        for charge in (0, 1, -1):
            self.window.charge_spin.setValue(charge)
            folder, input_path, log_path = self.window.job_paths()
            self.assertEqual(os.path.basename(input_path), "aa_opt_freq_sp.inp")
            self.assertEqual(os.path.dirname(input_path), self.folder)
            self.assertEqual(os.path.dirname(log_path), self.folder)

    def test_an_existing_log_is_never_replaced(self):
        first = self.window.job_paths()[2]
        with open(first, "w", encoding="utf-8") as handle:
            handle.write("a run that must survive")
        self.assertEqual(self.log_name(0), "aa_opt_freq_sp_2.out")
        second = self.window.job_paths()[2]
        with open(second, "w", encoding="utf-8") as handle:
            handle.write("another run")
        self.assertEqual(self.log_name(0), "aa_opt_freq_sp_3.out")
        with open(first, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "a run that must survive")

    def test_the_window_says_why_the_name_changed(self):
        first = self.window.job_paths()[2]
        with open(first, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.window._refresh_preview()
        label = self.window.input_path_label.text()
        self.assertIn("aa_opt_freq_sp_2.out", label)
        self.assertIn("already there", label)

    def test_the_label_shows_the_log_before_anything_runs(self):
        self.window.charge_spin.setValue(1)
        self.window._refresh_preview()
        label = self.window.input_path_label.text()
        self.assertIn("Input file:", label)
        self.assertIn("aa_opt_freq_sp.inp", label)
        self.assertIn("log:", label)
        self.assertIn("aa_opt_freq_sp_cat.out", label)
        self.assertFalse(os.path.exists(
            os.path.join(self.folder, "aa_opt_freq_sp_cat.out")))


if __name__ == "__main__":
    unittest.main()
