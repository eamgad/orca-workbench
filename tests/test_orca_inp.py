"""Reading an ORCA .inp back into the form, and what happens when it runs."""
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

from orca_workbench import jobtypes, orca_inp  # noqa: E402
from orca_workbench.geometry import GeometryError  # noqa: E402

INPUT = """# a caffeine run
! B3LYP def2-SVP Opt Freq def2/J TightSCF

%pal nprocs 8 end
%maxcore 3000

* xyz 0 1
C   0.00000000   0.00000000   0.00000000
O   0.00000000   0.00000000   1.20000000
*
"""

EXTERNAL = """! PBE def2-SVP

* xyzfile 0 1 mycoords.xyz
"""


class ParserTests(unittest.TestCase):
    def test_the_simple_line_the_blocks_and_the_coordinates(self):
        data = orca_inp.parse_input(INPUT)
        self.assertEqual(data.keywords,
                         ("B3LYP", "def2-SVP", "Opt", "Freq", "def2/J",
                          "TightSCF"))
        self.assertEqual([name for name, _body in data.blocks], ["pal", "maxcore"])
        self.assertEqual(data.coord.kind, "xyz")
        self.assertEqual(data.coord.charge, 0)
        self.assertEqual(data.coord.multiplicity, 1)
        self.assertEqual(len(data.coord.atoms), 2)
        self.assertEqual(data.comments, ("a caffeine run",))

    def test_a_block_that_closes_on_its_own_line_does_not_swallow_the_file(self):
        data = orca_inp.parse_input("%pal nprocs 8 end\n\n* xyz 0 1\nC 0 0 0\n*\n")
        self.assertEqual([name for name, _body in data.blocks], ["pal"])
        self.assertEqual(len(data.coord.atoms), 1)

    def test_an_external_coordinate_source_is_recognised_and_not_read(self):
        data = orca_inp.parse_input(EXTERNAL)
        self.assertEqual(data.coord.kind, "xyzfile")
        self.assertEqual(data.coord.filename, "mycoords.xyz")
        self.assertFalse(data.coord.inline)

    def test_something_that_is_not_an_input_is_refused(self):
        with self.assertRaises(GeometryError):
            orca_inp.parse_input("just some words\n")


class MappingTests(unittest.TestCase):
    def test_the_form_gets_the_job_the_method_the_basis_and_the_rest(self):
        data = orca_inp.parse_input(INPUT)
        mapping = orca_inp.map_to_form(data, jobtypes.JOB_TYPES)
        self.assertEqual(mapping.job_key, "opt_freq")
        self.assertEqual(mapping.method, "B3LYP")
        self.assertEqual(mapping.basis, "def2-SVP")
        self.assertEqual(mapping.extra, "def2/J TightSCF")
        self.assertEqual(mapping.charge, 0)
        self.assertEqual(mapping.multiplicity, 1)
        self.assertTrue(any("job type: Opt + Freq" in item
                            for item in mapping.recognised))
        self.assertTrue(any("2 atoms" in item for item in mapping.recognised))

    def test_the_blocks_are_listed_as_not_carried(self):
        mapping = orca_inp.map_to_form(orca_inp.parse_input(INPUT),
                                       jobtypes.JOB_TYPES)
        text = " ".join(mapping.not_mapped)
        self.assertIn("%pal", text)
        self.assertIn("%maxcore", text)

    def test_an_unknown_keyword_is_kept_word_for_word(self):
        text = "! B3LYP def2-SVP TightSCF NoTrah KeepDens\n* xyz 0 1\nC 0 0 0\n*\n"
        mapping = orca_inp.map_to_form(orca_inp.parse_input(text),
                                       jobtypes.JOB_TYPES)
        self.assertEqual(mapping.extra, "TightSCF NoTrah KeepDens")

    def test_a_job_the_form_does_not_offer_is_reported_not_guessed(self):
        text = "! XTB2 def2-SVP\n* xyz 0 1\nC 0 0 0\n*\n"
        mapping = orca_inp.map_to_form(orca_inp.parse_input(text),
                                       jobtypes.JOB_TYPES)
        self.assertIsNone(mapping.job_key)
        self.assertTrue(any("not one of the job types" in item
                            for item in mapping.not_mapped))

    def test_an_external_coordinate_source_is_reported(self):
        mapping = orca_inp.map_to_form(orca_inp.parse_input(EXTERNAL),
                                       jobtypes.JOB_TYPES)
        self.assertTrue(any("mycoords.xyz" in item for item in mapping.not_mapped))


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
        self.window.show_input_dialog = lambda: None  # no modal dialog in tests

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_opening_an_input_fills_the_form(self):
        path = self.write("caffeine.inp", INPUT)
        self.assertTrue(self.window.load_orca_input(path))
        self.app.processEvents()
        self.assertEqual(self.window.job_box.currentData(), "opt_freq")
        self.assertEqual(self.window.method_box.currentText(), "B3LYP")
        self.assertEqual(self.window.basis_box.currentText(), "def2-SVP")
        self.assertEqual(self.window.extra_edit.text(), "def2/J TightSCF")
        self.assertEqual(self.window.charge_spin.value(), 0)
        self.assertEqual(self.window.mult_spin.value(), 1)
        self.assertEqual(len(self.window.atoms), 2)
        log = self.window.log_view.toPlainText()
        self.assertIn("recognised: job type: Opt + Freq", log)
        self.assertIn("not carried: the %pal block", log)

    def test_an_untouched_file_is_shown_and_would_run_unchanged(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        self.app.processEvents()
        self.assertTrue(self.window.using_opened_input())
        self.assertEqual(self.window.input_preview.toPlainText(), INPUT)
        self.assertIn("unchanged", self.window.preview_message.text())

    def test_run_writes_his_bytes_out_when_nothing_was_touched(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        self.window._resolve_executable = lambda: ("/bin/true", "")
        self.window.runner.start = lambda *args, **kwargs: False
        # The path is taken before the run: the run writes the input, so asking
        # afterwards would name the next free number instead.
        folder, input_path, _log = self.window.job_paths()
        self.window.run_job()
        input_path = os.path.join(self.window.folder, os.path.basename(input_path))
        with open(input_path, "rb") as handle:
            written = handle.read()
        with open(path, "rb") as handle:
            self.assertEqual(written, handle.read())
        self.assertIn("your file, unchanged", self.window.log_view.toPlainText())

    def test_an_edit_regenerates_and_lists_what_will_not_survive(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        self.app.processEvents()
        self.window.method_box.setCurrentText("PBE0")
        self.app.processEvents()
        self.assertFalse(self.window.using_opened_input())
        message = self.window.preview_message.text()
        self.assertIn("regenerated", message)
        self.assertIn("2 things", message)
        log = self.window.log_view.toPlainText()
        self.assertIn("not carried: the %pal block", log)
        self.assertIn("not carried: the %maxcore block", log)
        self.assertFalse(self.window.restore_button.isHidden())

    def test_the_regenerated_input_keeps_his_keywords_word_for_word(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        self.window.method_box.setCurrentText("PBE0")
        self.window._resolve_executable = lambda: ("/bin/true", "")
        self.window.runner.start = lambda *args, **kwargs: False
        folder, input_path, _log = self.window.job_paths()
        self.window.run_job()
        input_path = os.path.join(self.window.folder, os.path.basename(input_path))
        with open(input_path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("PBE0", text)
        self.assertIn("def2/J TightSCF", text)
        self.assertIn("* xyz 0 1", text)
        # The Cores box writes the parallel block into every input the window
        # writes, so a regenerated input carries its own %pal and %maxcore.
        self.assertIn("%pal", text)
        self.assertIn("nprocs", text)
        self.assertIn("%maxcore", text)

    def test_going_back_to_the_file_makes_it_untouched_again(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        self.window.method_box.setCurrentText("PBE0")
        self.assertFalse(self.window.using_opened_input())
        self.window.restore_opened_input()
        self.app.processEvents()
        self.assertTrue(self.window.using_opened_input())
        self.assertEqual(self.window.method_box.currentText(), "B3LYP")

    def test_loading_another_geometry_forgets_the_opened_input(self):
        path = self.write("caffeine.inp", INPUT)
        self.window.load_orca_input(path)
        other = self.write("water.xyz", "3\nwater\nO 0 0 0.1173\n"
                                        "H 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
        self.window.load_geometry_file(other)
        self.assertIsNone(self.window.opened_input)
        self.assertTrue(self.window.show_input_button.isHidden())


if __name__ == "__main__":
    unittest.main()
