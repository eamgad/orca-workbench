"""The orbitals of a chain record belong to a step, not to the record.

He opened Benzene_esd_chain.txt and pressed for the orbitals. The window looked
for Benzene_esd_chain.gbw, a file no run ever writes, because the record is
assembled from three runs. The step's own .gbw was sitting in the same folder.
"""
from __future__ import annotations

import os
import shutil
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
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import analysis  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

CHAIN = os.path.join(HERE, "data", "benzene_esd_chain.txt")
SPECTRUM = os.path.join(HERE, "data", "benzene_esd_3_spectrum.out")

STEPS = ("Benzene_esd_1_s0_4.out", "Benzene_esd_2_s1_2.out",
         "Benzene_esd_3_spectrum.out")


class ChainOrbitalPathTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.record = os.path.join(self.folder, "Benzene_esd_chain.txt")
        shutil.copy(CHAIN, self.record)
        self.step_paths = []
        for name in STEPS:
            target = os.path.join(self.folder, name)
            shutil.copy(SPECTRUM, target)
            self.step_paths.append(target)
        self.settings = Settings(
            QSettings(os.path.join(self.folder, "s.ini"), QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.assertTrue(self.window.load_output_file(self.record))
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def gbw_beside(self, path: str) -> str:
        target = os.path.splitext(path)[0] + ".gbw"
        with open(target, "wb") as handle:
            handle.write(b"\x00")
        return target

    def test_the_orbital_path_is_a_step_whose_gbw_is_there(self):
        # The path handed on is the step's output; the window derives the .gbw
        # from it, which is how a run's own output and its .gbw stay paired.
        self.gbw_beside(self.step_paths[0])
        self.assertEqual(self.window.orbital_output_path(), self.step_paths[0])

    def test_the_record_itself_is_never_the_orbital_path(self):
        self.assertNotEqual(self.window.orbital_output_path(), self.record)
        self.assertFalse(self.window.orbital_output_path().endswith(".txt"))

    def test_without_any_gbw_the_path_named_is_a_step_not_the_record(self):
        path = self.window.orbital_output_path()
        self.assertEqual(path, self.step_paths[0])
        self.assertFalse(path.endswith("Benzene_esd_chain.gbw"))

    def test_a_step_with_no_gbw_is_skipped_for_one_that_has_it(self):
        self.gbw_beside(self.step_paths[1])
        self.assertEqual(self.window.orbital_output_path(), self.step_paths[1])

    def test_the_orbital_window_is_given_the_step_path(self):
        self.gbw_beside(self.step_paths[0])
        result = self.window._last_result
        dialog = AnalysisDialog(
            analysis.section(analysis.MO_ENERGY, result.output_text), self.window,
            output_path=self.window._output_path,
            orbital_output_path=self.window.orbital_output_path(),
        )
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.orbital_output_path, self.step_paths[0])


if __name__ == "__main__":
    unittest.main()
