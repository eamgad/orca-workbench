"""The report he saves: one text file per run, header first, outputs last.

Run from the project folder:  python -m unittest tests.test_report -q
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

from PySide6.QtWidgets import QMessageBox

from orca_workbench import main_window

from tests.test_gui_headless import WindowTestCase, make_stub_executable


class ReportTestCase(WindowTestCase):
    """The harness, plus the two dialogs Save opens, answered for the test."""

    def save_to(self, name: str = "chosen_report.txt", replace: bool = True) -> str:
        path = os.path.join(self.folder, name)
        answer = QMessageBox.Yes if replace else QMessageBox.No
        with mock.patch.object(main_window.QFileDialog, "getSaveFileName",
                               return_value=(path, "Text files (*.txt)")) as chooser, \
                mock.patch.object(main_window.QMessageBox, "question",
                                  return_value=answer):
            self.chooser = chooser
            self.window.save_report()
        return path

    def read(self, path: str) -> str:
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def run_single(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.method_box.setCurrentText("PBE0")
        self.assertTrue(self.run_and_wait())

    def run_logp(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def run_chain(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def outputs(self) -> list[str]:
        """The run's own files: every run writes into a folder of its own."""
        return sorted(name for name in os.listdir(self.window.folder)
                      if name.endswith(".out") or name.endswith(".txt"))


class SaveEnabledTests(ReportTestCase):
    def test_the_button_and_the_menu_entry_wait_for_a_finished_run(self):
        self.assertFalse(self.window.summary.save_button.isEnabled())
        self.assertFalse(self.window.save_report_action.isEnabled())
        self.run_single()
        self.assertTrue(self.window.summary.save_button.isEnabled())
        self.assertTrue(self.window.save_report_action.isEnabled())

    def test_save_does_nothing_at_all_before_a_run(self):
        with mock.patch.object(main_window.QFileDialog, "getSaveFileName",
                               return_value=("", "")) as chooser:
            self.window.save_report()
        chooser.assert_not_called()

    def test_the_button_and_the_menu_entry_do_the_same_thing(self):
        self.run_single()
        self.assertEqual(self.window.summary.save_button.text(), "Save report…")
        # Both reach the one method: the button through its click, the menu
        # entry through its action.
        with mock.patch.object(self.window, "save_report") as handler:
            self.window.summary.save_button.click()
            self.window.save_report_action.trigger()
        self.assertEqual(handler.call_count, 2)


class ReportContentsTests(ReportTestCase):
    def test_the_header_says_what_ran_and_with_which_cores(self):
        self.run_single()
        text = self.read(self.save_to())
        lines = text.splitlines()
        self.assertEqual(lines[0], "ORCA Workbench report")
        body = "\n".join(lines)
        self.assertIn("Job name        water_sp", body)
        self.assertIn("Job type        Single Point", body)
        self.assertIn("Method          PBE0", body)
        self.assertIn("Basis           def2-SVP", body)
        self.assertIn("Extra keywords  none", body)
        cores = self.window.cores_spin.value()
        self.assertIn(f"Cores           {cores}  (%pal nprocs {cores} end, "
                      "%maxcore", body)
        self.assertIn("Written         ", body)

    def test_the_summary_is_the_pane_word_for_word(self):
        self.run_single()
        text = self.read(self.save_to())
        pane = self.window.summary.as_text()
        self.assertIn("Summary, as the window shows it", text)
        self.assertIn(pane, text)
        self.assertIn("Status: Terminated normally", pane)
        self.assertIn("Final energy (Eh):", pane)
        for title, value in self.window.summary.job_rows():
            self.assertIn(f"{title}: {value}", pane)

    def test_every_output_follows_its_own_name_line_with_its_whole_text(self):
        self.run_single()
        text = self.read(self.save_to())
        written = [name for name in self.outputs() if name.endswith(".out")]
        self.assertEqual(len(written), 1, written)
        heading = f"===== {written[0]} ====="
        self.assertIn(heading, text)
        on_disk = self.read(os.path.join(self.window.folder, written[0]))
        after = text.split(heading, 1)[1].lstrip("\n")
        self.assertTrue(after.startswith(on_disk.splitlines()[0]), after[:120])
        self.assertIn(on_disk.strip().splitlines()[-1], after)

    def test_the_logp_report_carries_both_outputs_then_the_text_record(self):
        self.run_logp()
        text = self.read(self.save_to())
        headings = [line for line in text.splitlines()
                    if line.startswith("===== ") and line.endswith(" =====")]
        self.assertEqual(len(headings), 3, headings)
        self.assertIn("logp_1-octanol", headings[0])
        self.assertIn("logp_water", headings[1])
        self.assertIn("logp", headings[2])
        self.assertTrue(headings[2].endswith(".txt ====="), headings[2])
        for heading in headings:
            name = heading.strip("= ").strip()
            self.assertIn(self.read(os.path.join(self.window.folder, name)).splitlines()[0],
                          text)
        # The arithmetic is in the summary part, as it is on screen.
        self.assertIn("logP (computed estimate):", text)
        self.assertIn("What it rests on:", text)

    def test_a_chain_report_carries_every_step_in_step_order(self):
        self.run_chain()
        text = self.read(self.save_to())
        headings = [line.strip("= ").strip() for line in text.splitlines()
                    if line.startswith("===== ") and line.endswith(" =====")]
        outputs = [name for name in headings if name.endswith(".out")]
        self.assertEqual(len(outputs), 3, headings)
        positions = [text.index(f"===== {name} =====") for name in outputs]
        self.assertEqual(positions, sorted(positions), outputs)
        self.assertIn("s0", outputs[0])
        self.assertIn("spectrum", outputs[-1])
        for name in outputs:
            self.assertTrue(self.read(os.path.join(self.window.folder, name)).strip())


class OverwriteTests(ReportTestCase):
    def test_an_existing_file_is_kept_unless_he_says_replace(self):
        self.run_single()
        path = os.path.join(self.folder, "kept.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("what was here before\n")
        self.save_to("kept.txt", replace=False)
        self.assertEqual(self.read(path), "what was here before\n")
        self.save_to("kept.txt", replace=True)
        self.assertIn("ORCA Workbench report", self.read(path))

    def test_the_default_name_is_the_job_name_plus_report(self):
        self.run_single()
        self.save_to()
        start = self.chooser.call_args[0][2]
        self.assertEqual(os.path.basename(start), "water_sp_report.txt")
        self.assertEqual(os.path.dirname(start), self.window.folder)

    def test_the_saved_file_is_named_in_the_log(self):
        self.run_single()
        path = self.save_to()
        self.assertIn(f"report written to: {path}",
                      self.window.log_view.toPlainText())


if __name__ == "__main__":
    unittest.main()
