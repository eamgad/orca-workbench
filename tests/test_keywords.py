"""Group headings, empty keywords, and non-ASCII text must never reach ORCA."""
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

from orca_workbench import jobtypes, orca_input  # noqa: E402
from orca_workbench.geometry import Atom  # noqa: E402

WATER = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
         Atom("H", 0.0, -0.7572, -0.4692)]

REJECTED_OUTPUT = """\
                             ****ORCA TERMINATED NORMALLY****
"""

ORCA_REFUSAL = """\
Program Version 7.0.0
Input error
non-ASCII character(s) found in words on line 1
The following words on line 1 contain non-ASCII characters:
! — GGA — — Pople — D4
ORCA finished by error termination in ORCA main
"""


class KeywordGuardTests(unittest.TestCase):
    def test_a_heading_is_refused_as_a_method(self):
        with self.assertRaises(orca_input.InputError) as caught:
            jobtypes.input_text(jobtypes.JOB_TYPES[0], "\u2014 GGA \u2014",
                                "def2-SVP", "", 0, 1, WATER)
        self.assertIn("group heading", str(caught.exception))

    def test_a_heading_is_refused_as_a_basis(self):
        with self.assertRaises(orca_input.InputError) as caught:
            jobtypes.input_text(jobtypes.JOB_TYPES[0], "B3LYP",
                                "\u2014 Pople \u2014", "", 0, 1, WATER)
        self.assertIn("group heading", str(caught.exception))

    def test_an_empty_method_is_refused_and_named(self):
        with self.assertRaises(orca_input.InputError) as caught:
            jobtypes.input_text(jobtypes.JOB_TYPES[0], "  ", "def2-SVP", "", 0, 1,
                                WATER)
        self.assertIn("method is empty", str(caught.exception))

    def test_an_empty_basis_is_refused_and_named(self):
        with self.assertRaises(orca_input.InputError) as caught:
            jobtypes.input_text(jobtypes.JOB_TYPES[0], "B3LYP", "", "", 0, 1, WATER)
        self.assertIn("basis is empty", str(caught.exception))

    def test_a_non_ascii_character_anywhere_is_refused_with_its_line(self):
        with self.assertRaises(orca_input.InputError) as caught:
            jobtypes.input_text(jobtypes.JOB_TYPES[0], "B3LYP", "def2-SVP",
                                "TightSCF \u2014", 0, 1, WATER)
        message = str(caught.exception)
        self.assertIn("non-ASCII", message)
        self.assertIn("line 1", message)
        self.assertIn("U+2014", message)

    def test_a_plain_input_is_still_written(self):
        text = jobtypes.input_text(jobtypes.JOB_TYPES[0], "B3LYP", "def2-SVP",
                                   "RIJCOSX def2/J", 0, 1, WATER)
        self.assertEqual(text.splitlines()[0], "! B3LYP def2-SVP RIJCOSX def2/J")
        self.assertTrue(text.isascii())

    def test_the_helpers_see_a_heading_for_what_it_is(self):
        self.assertTrue(orca_input.looks_like_heading("\u2014 GGA \u2014"))
        self.assertFalse(orca_input.looks_like_heading("B3LYP"))
        self.assertFalse(orca_input.looks_like_heading("\u2014"))
        self.assertEqual(orca_input.first_non_ascii("a\nb\u2014c"), (2, "\u2014"))
        self.assertEqual(orca_input.ascii_only("caf\u00e9"), "caf?")


class WindowTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def setUp(self):
        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        self.window = MainWindow(settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def load_water(self) -> None:
        path = self.write("water.xyz", "3\nwater\nO 0 0 0.1173\n"
                                      "H 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
        self.window.load_geometry_file(path)
        self.app.processEvents()

    def heading_index(self, box) -> int:
        for index in range(box.count()):
            if box.itemText(index).startswith("\u2014"):
                return index
        raise AssertionError("no heading in this list")

    def test_a_heading_cannot_be_selected_in_the_method_list(self):
        box = self.window.method_box
        index = self.heading_index(box)
        item = box.model().item(index)
        self.assertFalse(item.flags() & __import__(
            "PySide6.QtCore", fromlist=["Qt"]).Qt.ItemFlag.ItemIsEnabled)
        box.setCurrentIndex(index)
        self.app.processEvents()
        self.assertFalse(box.currentText().startswith("\u2014"))
        self.assertNotEqual(box.currentIndex(), index)

    def test_a_heading_cannot_be_selected_in_the_basis_list(self):
        box = self.window.basis_box
        index = self.heading_index(box)
        box.setCurrentIndex(index)
        self.app.processEvents()
        self.assertFalse(box.currentText().startswith("\u2014"))

    def test_no_other_list_in_the_window_carries_headings(self):
        from PySide6.QtWidgets import QComboBox

        offenders = []
        for box in self.window.findChildren(QComboBox):
            for index in range(box.count()):
                text = box.itemText(index)
                if text.startswith("\u2014") and text.endswith("\u2014"):
                    if box is not self.window.method_box and box is not self.window.basis_box:
                        offenders.append((box.objectName(), text))
        self.assertEqual(offenders, [])

    def test_a_heading_typed_into_the_method_box_does_not_stick(self):
        self.load_water()
        self.window.method_box.setCurrentText("\u2014 GGA \u2014")
        self.app.processEvents()
        self.assertFalse(self.window.method_box.currentText().startswith("\u2014"))
        self.assertTrue(self.window.run_action.isEnabled())
        self.assertIn("B3LYP", self.window.input_preview.toPlainText())

    def test_a_non_ascii_character_stops_the_run_and_no_file_is_written(self):
        self.load_water()
        self.window.extra_edit.setText("TightSCF \u2014")
        self.app.processEvents()
        self.assertIn("non-ASCII", self.window.preview_message.text())
        self.assertFalse(self.window.run_action.isEnabled())
        self.window.run_job()
        folder, input_path, _log = self.window.job_paths()
        self.assertFalse(os.path.exists(input_path))

    def test_rijcosx_on_an_analytic_hessian_is_refused_before_anything_is_written(self):
        self.load_water()
        for index in range(self.window.job_box.count()):
            if self.window.job_box.itemData(index) == "opt_freq":
                self.window.job_box.setCurrentIndex(index)
        self.window.extra_edit.setText("RIJCOSX def2/J")
        self.app.processEvents()
        message = self.window.preview_message.text()
        self.assertIn("Hess2ElFlags", message)
        self.assertIn("NumFreq", message)
        self.assertFalse(self.window.run_action.isEnabled())
        self.window.run_job()
        folder, input_path, _log = self.window.job_paths()
        self.assertFalse(os.path.exists(input_path))

    def test_a_file_name_with_an_accent_does_not_make_the_input_non_ascii(self):
        path = self.write("caf\u00e9.xyz", "3\nwater\nO 0 0 0.1173\n"
                                          "H 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
        self.window.load_geometry_file(path)
        self.app.processEvents()
        text = self.window.build_input_text()
        self.assertTrue(text.isascii())
        self.assertIn("caf?.xyz", text)

    def test_a_rejected_input_is_reported_as_rejected(self):
        from orca_workbench.runner import RunResult

        self.load_water()
        result = RunResult(
            executable="orca", input_path="/tmp/x.inp", exit_code=50,
            exit_status="normal exit", stopped_by_user=False, elapsed_seconds=1.0,
            output_text=ORCA_REFUSAL, log_path=None,
        )
        self.window._on_finished(result)
        self.app.processEvents()
        banner = self.window.banner.text()
        self.assertIn("rejected the input before it started", banner)
        self.assertIn("line 1", banner)
        status = self.window.summary.status_text()
        self.assertIn("rejected", status)
        self.assertNotIn("did not terminate normally", status)
        self.assertEqual(self.window.state_label.text(), "Input rejected")


class RememberedKeywordTests(unittest.TestCase):
    """A heading saved by an older version must not come back as the method."""

    app = None

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def open_window(self, method=None, basis=None):
        import tempfile

        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import KEY_BASIS, KEY_METHOD, Settings

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ini = os.path.join(folder.name, "settings.ini")
        first = Settings(QSettings(ini, QSettings.IniFormat))
        if method is not None:
            first.set_value(KEY_METHOD, method)
        if basis is not None:
            first.set_value(KEY_BASIS, basis)
        first.sync()
        window = MainWindow(Settings(QSettings(ini, QSettings.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.app.processEvents()
        path = os.path.join(folder.name, "water.xyz")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\n"
                         "H 0 -0.7572 -0.4692\n")
        window.load_geometry_file(path)
        self.app.processEvents()
        return window

    def test_a_stored_heading_falls_back_to_the_default(self):
        window = self.open_window("\u2014 GGA \u2014", "\u2014 Pople \u2014")
        self.assertEqual(window.method_box.currentText(), "B3LYP")
        self.assertEqual(window.basis_box.currentText(), "def2-SVP")
        self.assertEqual(window.input_preview.toPlainText().splitlines()[0],
                         "! B3LYP def2-SVP")
        self.assertTrue(window.run_action.isEnabled())
        self.assertEqual(window.preview_message.text(), "")
        self.assertFalse(window.banner.isVisible())

    def test_a_stored_empty_value_falls_back_to_the_default(self):
        window = self.open_window("", "")
        self.assertEqual(window.method_box.currentText(), "B3LYP")
        self.assertEqual(window.basis_box.currentText(), "def2-SVP")
        self.assertTrue(window.run_action.isEnabled())

    def test_a_stored_keyword_that_is_not_in_the_list_is_kept(self):
        window = self.open_window("wB97X-D4", "def2-TZVPP")
        self.assertEqual(window.method_box.currentText(), "wB97X-D4")
        self.assertEqual(window.basis_box.currentText(), "def2-TZVPP")
        self.assertEqual(window.input_preview.toPlainText().splitlines()[0],
                         "! wB97X-D4 def2-TZVPP")
        self.assertTrue(window.run_action.isEnabled())

    def test_the_ordinary_case_still_builds_an_input(self):
        window = self.open_window()
        first = window.input_preview.toPlainText().splitlines()[0]
        self.assertEqual(first, "! B3LYP def2-SVP")
        self.assertTrue(window.run_action.isEnabled())
        self.assertIn("* xyz 0 1", window.input_preview.toPlainText())


if __name__ == "__main__":
    unittest.main()
