"""The ORCA input pane is the file, and it can be typed in.

Run from the project folder:  python -m unittest discover -s tests -t .

What is tested here is the promise the pane makes: what is in it is what Run
writes, nothing the window draws ever lands on top of it, and the checks that
stop a job that cannot work read his text rather than the form beside it.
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QSettings  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

WATER_XYZ = os.path.join(HERE, "data", "water.xyz")

OPENED = """# a caffeine run
! B3LYP def2-SVP Opt Freq def2/J TightSCF

%pal nprocs 8 end

* xyz 0 1
C   0.00000000   0.00000000   0.00000000
O   0.00000000   0.00000000   1.20000000
*
"""

HIS = """# his own run
! PBE0 def2-TZVP Opt NumFreq VeryTightSCF

* xyz 0 1
O   0.000000   0.000000   0.000000
H   0.000000   0.000000   0.960000
H   0.900000   0.000000   0.000000
*
"""

FREQ_RIJCOSX = """! B3LYP def2-SVP Opt Freq RIJCOSX def2/J

* xyz 0 1
O   0.000000   0.000000   0.000000
H   0.000000   0.000000   0.960000
H   0.900000   0.000000   0.000000
*
"""


class EditableInputTests(unittest.TestCase):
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
        self.window.show_input_dialog = lambda: None  # no modal dialog in tests

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    # -- helpers -------------------------------------------------------
    def load_water(self) -> None:
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        self.assertTrue(self.window.load_xyz_file(target))
        self.app.processEvents()

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def type_into_the_pane(self, text: str) -> None:
        """Put text in the pane the way a person does: through the widget."""
        self.window.input_preview.setPlainText(text)
        self.app.processEvents()

    def start_a_run(self):
        """Run the job against a stand-in executable, and give back the file."""
        self.window._resolve_executable = lambda: ("/bin/true", "")
        self.window.runner.start = lambda *args, **kwargs: False
        _folder, input_path, _log = self.window.job_paths()
        self.window.run_job()
        # The run writes into a folder of its own, so the file is there.
        return os.path.join(self.window.folder, os.path.basename(input_path))

    # -- the pane itself -----------------------------------------------
    def test_the_input_pane_can_be_typed_in(self):
        self.load_water()
        self.assertFalse(self.window.input_preview.isReadOnly())

    def test_what_he_types_is_what_run_writes(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.assertTrue(self.window.preview_edited())
        input_path = self.start_a_run()
        with open(input_path, encoding="utf-8", newline="") as handle:
            self.assertEqual(handle.read(), HIS)
        self.assertIn("your own text, as it stands",
                      self.window.log_view.toPlainText())

    def test_the_generated_input_is_not_written_when_he_has_his_own(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        input_path = self.start_a_run()
        with open(input_path, encoding="utf-8") as handle:
            written = handle.read()
        self.assertNotIn("B3LYP", written)
        self.assertNotIn("# Opt -", written)

    # -- a form change afterwards --------------------------------------
    def test_a_form_change_does_not_write_over_his_text(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.window.method_box.setCurrentText("M06-2X")
        self.app.processEvents()
        self.assertEqual(self.window.input_preview.toPlainText(), HIS)
        self.assertIn("The form has changed since you edited the input",
                      self.window.preview_message.text())
        self.assertTrue(self.window.run_action.isEnabled())

    def test_his_text_still_runs_after_the_form_moved(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.window.method_box.setCurrentText("M06-2X")
        self.app.processEvents()
        # He was asked, and chose to run his text.
        self.window._settle_edited_conflict = lambda: True
        input_path = self.start_a_run()
        with open(input_path, encoding="utf-8", newline="") as handle:
            self.assertEqual(handle.read(), HIS)

    def test_the_disagreement_is_asked_about_before_a_run(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.window.method_box.setCurrentText("M06-2X")
        self.app.processEvents()
        asked = {"n": 0}
        self.window._settle_edited_conflict = lambda: asked.__setitem__(
            "n", asked["n"] + 1) or False
        self.start_a_run()
        self.assertEqual(asked["n"], 1)
        self.assertEqual([name for name in os.listdir(self.folder)
                          if name.endswith(".inp")], [])

    def test_the_question_is_not_asked_when_the_form_did_not_move(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.assertTrue(self.window._settle_edited_conflict())

    # -- going back ----------------------------------------------------
    def test_rebuild_from_the_form_puts_the_form_back(self):
        self.load_water()
        self.type_into_the_pane(HIS)
        self.assertFalse(self.window.rebuild_button.isHidden())
        self.window.rebuild_button.click()
        self.app.processEvents()
        self.assertFalse(self.window.preview_edited())
        self.assertIn("B3LYP", self.window.input_preview.toPlainText())
        self.assertTrue(self.window.rebuild_button.isHidden())
        self.assertEqual(self.window.preview_message.text(), "")

    def opened_state(self) -> str:
        """Which half of the promise broke, for a failure that says so."""
        window = self.window
        was = window.opened_signature or ""
        now = window._signature() or ""
        difference = "the same"
        for line_was, line_now in zip(was.splitlines(), now.splitlines()):
            if line_was != line_now:
                difference = f"{line_was!r} became {line_now!r}"
                break
        else:
            if len(was.splitlines()) != len(now.splitlines()):
                difference = (f"{len(was.splitlines())} lines became "
                              f"{len(now.splitlines())}")
        seen = ""
        if window.form_changed() and not window.preview_edited():
            seen = ("  What he would see: the pane showing the file's own text, "
                    "and Run writing the form's version of it instead.  ")
        return seen + (
            f"opened_input kept: {window.opened_input is not None}; "
            f"form_changed: {window.form_changed()}; "
            f"preview_edited: {window.preview_edited()}; "
            f"source_name: {window.source_name!r}; "
            f"the form's input, first difference: {difference}"
        )

    def test_going_back_to_the_file_after_typing_restores_his_file(self):
        path = self.write("caffeine.inp", OPENED)
        self.window.load_orca_input(path)
        self.app.processEvents()
        self.type_into_the_pane(HIS)
        self.assertFalse(self.window.using_opened_input())
        self.window.restore_opened_input()
        self.app.processEvents()
        self.assertEqual(self.window.input_preview.toPlainText(), OPENED)
        self.assertTrue(self.window.using_opened_input(), self.opened_state())

    def test_typing_in_an_opened_file_runs_his_text_not_the_file(self):
        path = self.write("caffeine.inp", OPENED)
        self.window.load_orca_input(path)
        self.app.processEvents()
        self.type_into_the_pane(OPENED.replace("TightSCF", "VeryTightSCF"))
        input_path = self.start_a_run()
        with open(input_path, encoding="utf-8", newline="") as handle:
            written = handle.read()
        self.assertIn("VeryTightSCF", written)
        self.assertIn("%pal nprocs 8 end", written)

    # -- the checks read his text --------------------------------------
    def test_freq_with_rijcosx_and_no_freq_block_is_refused(self):
        self.load_water()
        self.type_into_the_pane(FREQ_RIJCOSX)
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("Hess2ElFlags", self.window.preview_message.text())
        self.assertEqual(self.window.input_preview.toPlainText(), FREQ_RIJCOSX)

    def test_the_freq_block_he_writes_himself_makes_it_runnable(self):
        self.load_water()
        self.type_into_the_pane(FREQ_RIJCOSX.replace(
            "* xyz 0 1", "%freq\n  Hess2ElFlags 1,2,2,1\nend\n\n* xyz 0 1"))
        self.assertTrue(self.window.run_action.isEnabled())
        self.assertIn("This is your own text",
                      self.window.preview_message.text())

    def test_numfreq_with_rijcosx_is_allowed(self):
        self.load_water()
        self.type_into_the_pane(FREQ_RIJCOSX.replace(" Opt Freq ", " Opt NumFreq "))
        self.assertTrue(self.window.run_action.isEnabled())

    def test_an_empty_pane_says_there_is_nothing_to_run(self):
        self.load_water()
        self.type_into_the_pane("")
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("nothing to run", self.window.preview_message.text())

    def test_text_without_a_coordinate_block_is_refused(self):
        self.load_water()
        self.type_into_the_pane("! B3LYP def2-SVP Opt\n")
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("no coordinate block", self.window.preview_message.text())

    def test_a_non_ascii_character_stops_the_run_and_no_file_is_written(self):
        self.load_water()
        self.type_into_the_pane(HIS.replace("his own run", "his own r\u00fcn"))
        self.assertFalse(self.window.run_action.isEnabled())
        message = self.window.preview_message.text()
        self.assertIn("non-ASCII", message)
        self.assertIn("line 1", message)
        self.start_a_run()
        self.assertEqual([name for name in os.listdir(self.folder)
                          if name.endswith(".inp")], [])

    def test_an_impossible_charge_in_his_coordinate_block_is_refused(self):
        self.load_water()
        self.type_into_the_pane(HIS.replace("* xyz 0 1", "* xyz 0 2"))
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("not possible", self.window.preview_message.text())

    def test_a_refusal_leaves_his_text_alone(self):
        self.load_water()
        broken = FREQ_RIJCOSX
        self.type_into_the_pane(broken)
        self.window.method_box.setCurrentText("PBE0")
        self.app.processEvents()
        self.assertEqual(self.window.input_preview.toPlainText(), broken)

    def test_the_form_refusal_is_not_applied_to_his_own_text(self):
        """The form's job type cannot run; his text can, so his text runs."""
        self.load_water()
        self.window.extra_edit.setText("RIJCOSX def2/J")
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_s0_opt"))
        self.app.processEvents()
        self.assertFalse(self.window.run_action.isEnabled())
        self.type_into_the_pane(HIS)
        self.assertTrue(self.window.run_action.isEnabled())


if __name__ == "__main__":
    unittest.main()
