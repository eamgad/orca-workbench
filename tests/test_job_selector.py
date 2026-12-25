"""Tests of the job type selector in the window.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import shutil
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
from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.jobtypes import NOT_GROUNDED, JOB_TYPES  # noqa: E402
from orca_workbench import __version__  # noqa: E402
from orca_workbench.dialogs import portrait_path, portrait_pixmap  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STUB_ORCA = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


class SelectorTestCase(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        self.window = MainWindow(settings)
        self.window.show()
        self.app.processEvents()
        water = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, water)
        self.window.load_xyz_file(water)
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def choose(self, key: str) -> None:
        index = self.window.job_box.findData(key)
        self.assertGreaterEqual(index, 0, key)
        self.window.job_box.setCurrentIndex(index)
        self.app.processEvents()

    def preview(self) -> str:
        return self.window.input_preview.toPlainText()


class SelectorTests(SelectorTestCase):
    def test_every_job_type_is_in_the_list(self):
        labels = [self.window.job_box.itemText(i) for i in range(self.window.job_box.count())]
        self.assertEqual(len(labels), len(JOB_TYPES))
        self.assertIn("Relaxed Scan", labels)

    def test_unavailable_job_types_are_shown_but_cannot_be_picked(self):
        model = self.window.job_box.model()
        for index in range(self.window.job_box.count()):
            key = self.window.job_box.itemData(index)
            job = next(j for j in JOB_TYPES if j.key == key)
            enabled = model.item(index).isEnabled()
            self.assertEqual(enabled, job.status != NOT_GROUNDED, job.label)

    def test_single_point_is_the_default_and_writes_no_keywords(self):
        self.assertEqual(self.window.job_box.currentData(), "single_point")
        self.assertTrue(self.preview().startswith("! B3LYP def2-SVP\n"))
        self.assertNotIn("Opt", self.preview())

    def test_choosing_an_optimisation_changes_the_input_and_the_file_name(self):
        self.choose("optimization")
        self.assertIn("! B3LYP def2-SVP Opt", self.preview())
        folder, input_path, log_path = self.window.job_paths()
        self.assertTrue(input_path.endswith("water_optimization.inp"))
        self.assertTrue(log_path.endswith("water_optimization.out"))

    def test_opt_freq_keeps_both_keywords(self):
        self.choose("opt_freq")
        self.assertIn("! B3LYP def2-SVP Opt Freq", self.preview())

    def test_ts_job_adds_the_hessian_block(self):
        self.choose("optts_freq")
        self.assertIn("%geom", self.preview())
        self.assertIn("Calc_Hess true", self.preview())
        self.assertTrue(self.window._extra_rows["hessian"].isVisible())

    def test_scan_asks_for_the_coordinate_and_refuses_without_it(self):
        self.choose("relaxed_scan")
        self.assertTrue(self.window._extra_rows["scan"].isVisible())
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("coordinate to scan", self.window.preview_message.text())
        self.window.scan_edit.setText("B 0 1 = 1.35, 1.10, 12")
        self.app.processEvents()
        self.assertTrue(self.window.run_action.isEnabled())
        self.assertIn("! B3LYP def2-SVP Opt", self.preview())
        self.assertIn("    B 0 1 = 1.35, 1.10, 12", self.preview())

    def test_irc_asks_for_the_direction(self):
        self.choose("irc")
        self.assertTrue(self.window._extra_rows["irc_direction"].isVisible())
        self.assertNotIn("%irc", self.preview())  # both is the default
        self.window.irc_box.setCurrentText("forward")
        self.app.processEvents()
        self.assertIn("Direction forward", self.preview())

    def test_tddft_asks_for_the_number_of_states(self):
        self.choose("tddft_absorption")
        self.assertTrue(self.window._extra_rows["roots"].isVisible())
        self.window.roots_spin.setValue(8)
        self.app.processEvents()
        self.assertIn("NRoots 8", self.preview())

    def test_nmr_asks_for_the_nuclei(self):
        self.choose("nmr")
        self.assertTrue(self.window._extra_rows["nuclei"].isVisible())
        self.assertIn("Nuclei = all H { shift }", self.preview())

    def test_fields_hide_again_when_the_job_type_does_not_need_them(self):
        self.choose("relaxed_scan")
        self.choose("frequency")
        self.assertFalse(self.window._extra_rows["scan"].isVisible())
        self.assertFalse(self.window._extra_rows["hessian"].isVisible())

    # The stub ORCA is a .py with a shebang; QProcess cannot run one on
    # Windows. The Linux run of the suite covers this one.
    @unittest.skipIf(os.name == "nt", "the stub ORCA needs a POSIX shebang")
    def test_a_run_writes_the_job_types_own_file(self):
        self.choose("frequency")
        self.window.settings.set_orca_path(STUB_ORCA)
        # What the pane showed when he pressed Run. After the run the window
        # follows the geometry the run ended on, so the pane is no longer the
        # file that was written - and that is the point of the next test module.
        expected = self.preview()
        self.window.run_job()
        deadline = time.time() + 60
        while time.time() < deadline and self.window.runner.is_running():
            self.app.processEvents()
            time.sleep(0.01)
        target = os.path.join(self.window.folder, "water_frequency.inp")
        self.assertTrue(os.path.isfile(target), target)
        with open(target, "r", encoding="utf-8") as handle:
            written = handle.read()
        self.assertIn("! B3LYP def2-SVP Freq", written)
        self.assertEqual(written, expected)


class AboutMenuTests(SelectorTestCase):
    def test_about_sits_beside_help(self):
        titles = [action.text().replace("&", "") for action in self.window.menuBar().actions()]
        self.assertIn("About", titles)
        self.assertEqual(titles.index("About"), titles.index("Help") + 1)

    def test_the_about_menu_opens_the_page_in_the_window(self):
        """No entry hands off to a browser: the page is in the program."""
        about = [a for a in self.window.menuBar().actions()
                 if a.text().replace("&", "") == "About"][0]
        entries = [a.text() for a in about.menu().actions()]
        self.assertIn("By Elshafie A.M Gad", entries)
        self.assertFalse(any("eamgad.github.io" in entry for entry in entries), entries)
        self.assertFalse(hasattr(self.window, "WEBSITE"))

    def test_the_about_page_carries_the_running_version(self):
        dialog = self.window.about_dialog()
        self.assertEqual(dialog.version_value.text(), __version__)
        self.assertIn(f"ORCA Workbench {__version__}", dialog.title_label.text())

    def test_the_about_page_names_the_author_and_the_licence(self):
        dialog = self.window.about_dialog()
        self.assertIn("Elshafie", dialog.author_value.text())
        self.assertIn("No licence terms are stated", dialog.licence_value.text())

    def test_the_links_are_copyable_text_and_not_a_hand_off(self):
        dialog = self.window.about_dialog()
        self.assertTrue(dialog.link_edits)
        for edit in dialog.link_edits:
            self.assertTrue(edit.isReadOnly())
            self.assertTrue(edit.text().startswith("https://"))
        dialog.copy_link(dialog.link_edits[0])
        self.assertEqual(
            QApplication.clipboard().text(), dialog.link_edits[0].text()
        )

    def test_the_about_page_shows_his_portrait(self):
        dialog = self.window.about_dialog()
        shown = dialog.portrait_label.pixmap()
        self.assertIsNotNone(shown)
        self.assertFalse(shown.isNull())
        # Small on the page: beside the name, not across the dialog.
        self.assertLessEqual(dialog.portrait_label.width(), 120)

    def test_the_portrait_is_in_the_package_and_built_for_a_high_dpi_screen(self):
        path = portrait_path()
        self.assertTrue(path)
        self.assertTrue(os.path.exists(path))
        self.assertTrue(path.endswith(".jpeg"))
        # Inside the package, so the PyInstaller spec collects it into the exe.
        self.assertIn(os.path.join("orca_workbench", "assets"), path)
        pixmap = portrait_pixmap(2.0)
        self.assertIsNotNone(pixmap)
        self.assertGreaterEqual(pixmap.devicePixelRatio(), 2.0)
        # Drawn smaller than the file the site holds, never upscaled.
        source = QPixmap(path)
        self.assertLessEqual(pixmap.width(), source.width())

    def test_the_about_page_says_which_build_is_running(self):
        dialog = self.window.about_dialog()
        self.assertTrue(dialog.running_value.text())
        self.assertIn("run from source", dialog.build_label.text())


    # On Windows the platform theme re-applies the system font when the first
    # window is created, so QApplication.font() reads Normal here even though
    # the window itself is drawn bold - which is the thing that matters, and
    # which the exe's own selftest checks on that runner with fontweight=700.
    @unittest.skipIf(os.name == "nt", "the Windows platform theme resets the app font")
    def test_the_window_is_bold(self):
        """The weight is set once on the application font and inherited."""
        from PySide6.QtGui import QFont, QFontInfo
        from PySide6.QtWidgets import QApplication
        window = self.window
        bold = QFont.Weight.Bold
        self.assertEqual(QApplication.font().weight(), bold)
        self.assertEqual(window.summary._values["energy_eh"].font().weight(), bold)
        self.assertEqual(window.atoms_table.font().weight(), bold)
        self.assertEqual(window.input_preview.font().weight(), bold)
        self.assertEqual(window.log_view.font().weight(), bold)
        self.assertTrue(QFontInfo(window.summary._values["energy_eh"].font()).bold())

    def test_two_jobs_in_one_window_keep_their_rows(self):
        """The summary is refilled per run; the second run must not lose rows."""
        from orca_workbench import results
        window = self.window
        index = window.job_box.findData("optimization")
        window.job_box.setCurrentIndex(index)
        rows, block, label = results.job_rows("optimization", "THE OPTIMIZATION HAS CONVERGED")
        window.summary.show_job_results(rows, block, label)
        first = window.summary.job_rows()
        index = window.job_box.findData("frequency")
        window.job_box.setCurrentIndex(index)
        rows, block, label = results.job_rows("frequency", "VIBRATIONAL FREQUENCIES\n     6:  100.00 cm**-1\n")
        window.summary.show_job_results(rows, block, label)
        second = window.summary.job_rows()
        self.assertEqual(first[0][0], "Optimisation")
        self.assertEqual(second[0][0], "Frequencies")
        self.assertNotIn("Optimisation", [title for title, _ in second])

if __name__ == "__main__":
    unittest.main(verbosity=2)
