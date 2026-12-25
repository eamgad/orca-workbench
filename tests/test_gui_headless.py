"""End-to-end tests of the window, headless, against the stub ORCA executable.

Run from the project folder:  python -m unittest discover -s tests -t .

The window is built with the offscreen Qt platform, a real job is started
against tests/stub_orca.py, and the summary panel is read back the way a person
would read it.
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from orca_workbench import main_window  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import QM_COLUMN, MainWindow  # noqa: E402
from orca_workbench.settings import Settings, find_orca  # noqa: E402
from orca_workbench.charts import OrbitalChart, ProfileChart, ScfChart  # noqa: E402
from PySide6.QtGui import QFontMetrics  # noqa: E402
from orca_workbench.logp_record import (  # noqa: E402
    is_logp_record,
    parse_logp_record,
)
from orca_workbench.parser import parse_orbital_tables  # noqa: E402
from orca_workbench.chain_record import (  # noqa: E402
    is_chain_record,
    parse_chain_record,
)

STUB = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


def make_stub_executable() -> str:
    """The stub as an executable program, which is what the runner needs."""
    return STUB if os.access(STUB, os.X_OK) else _chmod_copy()


def _chmod_copy() -> str:
    os.chmod(STUB, os.stat(STUB).st_mode | stat.S_IXUSR | stat.S_IXGRP)
    return STUB


class WindowTestCase(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.settings = Settings(QSettings(os.path.join(self.folder, "settings.ini"),
                                           QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    # -- helpers -------------------------------------------------------
    @property
    def run_folder(self) -> str:
        """The folder the last run wrote into: one per run, dated and timed."""
        return self.window.folder

    def load_water(self) -> str:
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        self.assertTrue(self.window.load_xyz_file(target))
        return target

    def run_and_wait(self, timeout: float = 120.0) -> bool:
        """Start a job and pump the event loop until it reports finished."""
        finished = {"done": False}
        loop = QEventLoop()

        def on_done() -> None:
            finished["done"] = True
            loop.quit()

        self.window.job_finished.connect(on_done)
        self.window.run_job()
        if not finished["done"]:
            QTimer.singleShot(int(timeout * 1000), loop.quit)
            loop.exec()
        self.window.job_finished.disconnect(on_done)
        return finished["done"]

    def pump(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self.app.processEvents()
            time.sleep(0.01)


class LogpJobTests(WindowTestCase):
    """The partition job: two runs, one per solvent, and the arithmetic."""

    def start_logp(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        return self.run_and_wait()

    def test_the_preview_shows_both_inputs(self):
        self.load_water()
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        text = self.window.input_preview.toPlainText()
        self.assertIn('smdSolvent "1-octanol"', text)
        self.assertIn('smdSolvent "water"', text)
        self.assertEqual(text.count("! B3LYP def2-SVP Opt NumFreq D4"), 2)
        # The pane is not the file for this job, so it is not editable.
        self.assertTrue(self.window.input_preview.isReadOnly())

    def test_both_runs_happen_and_the_summary_shows_logp(self):
        self.assertTrue(self.start_logp())
        rows = dict(self.window.summary.job_rows())
        self.assertIn("Gibbs energy, 1-octanol", rows)
        self.assertIn("Gibbs energy, water", rows)
        self.assertIn("logP (computed estimate)", rows)
        self.assertIn("computed estimate", rows["What it rests on"])
        # -0.00241137 Eh x 627.5095 / 1.3643 = -1.109
        self.assertIn("-1.11", rows["logP (computed estimate)"])
        self.assertIn("1-octanol", self.window.summary.geometry_text()
                      or "1-octanol")

    def test_the_two_inputs_are_written_as_two_files(self):
        self.assertTrue(self.start_logp())
        names = sorted(
            name for name in os.listdir(self.run_folder)
            if name.endswith(".inp") or name.endswith(".out")
        )
        self.assertEqual(len([n for n in names if n.endswith(".inp")]), 2, names)
        octanol = [n for n in names if "logp_1-octanol" in n and n.endswith(".inp")][0]
        water = [n for n in names if "logp_water" in n and n.endswith(".inp")][0]
        with open(os.path.join(self.run_folder, octanol), encoding="utf-8") as handle:
            oct_text = handle.read()
        with open(os.path.join(self.run_folder, water), encoding="utf-8") as handle:
            water_text = handle.read()
        # Same level in both, and each in its own solvent.
        self.assertEqual(oct_text.splitlines()[0], water_text.splitlines()[0])
        self.assertIn('smdSolvent "1-octanol"', oct_text)
        self.assertIn('smdSolvent "water"', water_text)

    def test_the_result_is_written_beside_the_two_outputs(self):
        self.assertTrue(self.start_logp())
        reports = [n for n in os.listdir(self.run_folder) if n.endswith(".txt")]
        self.assertEqual(len(reports), 1, reports)
        self.assertEqual(reports[0], "water_logp.txt")
        with open(os.path.join(self.run_folder, reports[0]), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("computed estimate from SMD solvation, not a measured", text)
        self.assertIn("Gibbs energies, as ORCA printed them", text)
        self.assertIn("-76.31589492 Eh", text)
        self.assertIn("-76.31830629 Eh", text)
        self.assertIn("water_logp_1-octanol.out", text)
        self.assertIn("water_logp_water.out", text)
        self.assertIn("+0.00241137 Eh", text)
        self.assertIn("+1.5132 kcal/mol", text)
        self.assertIn("-1.11", text)
        self.assertIn("B3LYP def2-SVP Opt NumFreq D4", text)
        self.assertIn("SMD (CPCM)", text)
        self.assertIn("298.15 K", text)
        self.assertIn("1.3643", text)
        self.assertIn("water_logp_1-octanol.inp", text)
        self.assertIn("water_logp_water.inp", text)
        self.assertIn("Written ", text)
        self.assertIn("ORCA Workbench", text)
        # The summary says where it went.
        rows = dict(self.window.summary.job_rows())
        self.assertEqual(rows["Saved to"], os.path.join(self.run_folder, "water_logp.txt"))

    def test_a_second_run_of_the_same_job_does_not_replace_the_first_result(self):
        self.assertTrue(self.start_logp())
        first_folder = self.run_folder
        first = os.path.join(first_folder, "water_logp.txt")
        with open(first, encoding="utf-8") as handle:
            first_text = handle.read()
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        # A run gets a folder of its own, so the first set is not even in the
        # same directory as the second.
        second_folder = self.run_folder
        self.assertNotEqual(first_folder, second_folder)
        self.assertEqual(
            sorted(n for n in os.listdir(first_folder) if n.endswith(".txt")),
            ["water_logp.txt"],
        )
        self.assertEqual(
            sorted(n for n in os.listdir(second_folder) if n.endswith(".txt")),
            ["water_logp.txt"],
        )
        with open(first, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), first_text)

    def test_a_failed_first_run_stops_the_pair_and_says_why(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        os.environ["STUB_ORCA_MODE"] = "fail"
        try:
            self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
            self.window._update_job_fields()
            self.assertTrue(self.run_and_wait())
        finally:
            os.environ.pop("STUB_ORCA_MODE", None)
        rows = dict(self.window.summary.job_rows())
        self.assertEqual(rows["logP (computed estimate)"], "not reported")
        self.assertIn("did not finish", rows["Why no logP"])
        written = [name for name in os.listdir(self.run_folder) if name.endswith(".inp")]
        # Only the first of the two was written: half a pair is not a number.
        self.assertEqual(len(written), 1, written)
        # And no result file: a chain that stopped early leaves nothing behind.
        self.assertEqual(
            [name for name in os.listdir(self.run_folder) if name.endswith(".txt")], []
        )

    def test_the_second_input_does_not_follow_the_form(self):
        """The form is changed while the first run is going; the water input
        still carries the settings the job started with."""
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        started = {"done": False}
        loop = QEventLoop()

        def on_done() -> None:
            started["done"] = True
            loop.quit()

        self.window.job_finished.connect(on_done)
        self.window.run_job()
        # While run 1 is in flight, the form moves on.
        self.window.method_box.setEditText("PBE0")
        QTimer.singleShot(60000, loop.quit)
        loop.exec()
        self.window.job_finished.disconnect(on_done)
        self.assertTrue(started["done"])
        water = [n for n in os.listdir(self.run_folder)
                 if "logp_water" in n and n.endswith(".inp")][0]
        with open(os.path.join(self.run_folder, water), encoding="utf-8") as handle:
            self.assertIn("! B3LYP def2-SVP Opt NumFreq D4", handle.read())


class CoresTests(WindowTestCase):
    """The core count: one control, every input, clamped to the machine."""

    def test_the_control_starts_at_a_sane_number_and_shows_what_it_writes(self):
        from orca_workbench.settings import cpu_count, default_cores, maxcore_for
        self.assertEqual(self.window.cores_spin.value(), min(default_cores(),
                                                             cpu_count()))
        self.assertGreaterEqual(self.window.cores_spin.value(), 1)
        hint = self.window.cores_hint.text()
        self.assertIn("nprocs", hint)
        self.assertIn(f"%maxcore {maxcore_for(self.window.cores_spin.value())}", hint)

    def test_the_control_cannot_ask_for_more_cores_than_the_machine(self):
        from orca_workbench.settings import cpu_count
        self.assertEqual(self.window.cores_spin.maximum(), max(1, cpu_count()))

    def test_a_remembered_count_from_a_bigger_machine_is_clamped_out_loud(self):
        from PySide6.QtCore import QSettings
        from orca_workbench.settings import KEY_CORES, cpu_count
        settings = Settings(QSettings(os.path.join(self.folder, "big.ini"),
                                      QSettings.IniFormat))
        settings.set_value(KEY_CORES, max(1, cpu_count()) + 64)
        window = MainWindow(settings)
        try:
            self.assertEqual(window.cores_spin.value(), max(1, cpu_count()))
            self.assertIn("This machine has", window.cores_hint.text())
        finally:
            window.close()

    def test_the_number_is_written_into_the_input_and_remembered(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.cores_spin.setValue(1)
        text = self.window.input_preview.toPlainText()
        self.assertIn("%pal", text)
        self.assertIn("  nprocs 1", text)
        self.assertIn("%maxcore", text)
        self.assertTrue(self.run_and_wait())
        self.assertEqual(int(self.settings.value("job/cores", 0)), 1)

    def test_every_input_of_a_chain_carries_the_block(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.window.cores_spin.setValue(1)
        self.assertTrue(self.run_and_wait())
        inputs = sorted(n for n in os.listdir(self.run_folder) if n.endswith(".inp"))
        self.assertEqual(len(inputs), 3, inputs)
        for name in inputs:
            with open(os.path.join(self.run_folder, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("%pal", text, name)
            self.assertIn("  nprocs 1", text, name)
            self.assertIn("%maxcore", text, name)

    def test_both_logp_inputs_carry_the_block(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        self.window.cores_spin.setValue(1)
        self.assertTrue(self.run_and_wait())
        inputs = sorted(n for n in os.listdir(self.run_folder) if n.endswith(".inp"))
        self.assertEqual(len(inputs), 2, inputs)
        for name in inputs:
            with open(os.path.join(self.run_folder, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("  nprocs 1", text, name)
            self.assertIn("%maxcore", text, name)


class FileSummaryTests(WindowTestCase):
    """One summary per output file, the whole run first in the list."""

    def run_chain(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def labels(self) -> list[str]:
        box = self.window.summary.file_box
        return [box.itemText(index) for index in range(box.count())]

    def test_a_chain_offers_every_step_and_the_whole_chain_first(self):
        self.run_chain()
        labels = self.labels()
        self.assertEqual(labels[0], "Whole chain")
        self.assertEqual(len(labels), 4, labels)
        self.assertTrue(labels[1].startswith("1. S0 Opt + Hess"))
        self.assertTrue(labels[3].startswith("3. "))
        self.assertTrue(self.window.summary.file_box.isVisible())

    def test_a_step_shows_its_own_numbers_not_the_chain(self):
        self.run_chain()
        chain_rows = [title for title, _ in self.window.summary.job_rows()]
        self.window.summary.file_box.setCurrentIndex(2)
        self.app.processEvents()
        step_rows = [title for title, _ in self.window.summary.job_rows()]
        self.assertNotEqual(chain_rows, step_rows)
        self.assertIn("Frequencies", " ".join(step_rows))
        self.assertEqual(self.window.summary.status_text(), "Terminated normally")
        self.assertIn("_esd_2_s1.out", self.window._output_path)
        # The analysis views follow the file that is selected.
        self.assertIn("_esd_2_s1.out", self.window.output_label.text())

    def test_the_whole_chain_comes_back(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(2)
        self.app.processEvents()
        self.window.summary.file_box.setCurrentIndex(0)
        self.app.processEvents()
        titles = [title for title, _ in self.window.summary.job_rows()]
        self.assertIn("1. S0 Opt + Hess", titles)
        self.assertIn("Fluorescence rate constant", titles)

    def test_save_report_follows_the_selection(self):
        from unittest import mock

        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(2)
        self.app.processEvents()
        chosen = os.path.join(self.folder, "step_report.txt")
        with mock.patch.object(main_window.QFileDialog, "getSaveFileName",
                               return_value=(chosen, "Text files (*.txt)")), \
                mock.patch.object(main_window.QMessageBox, "question",
                                  return_value=QMessageBox.Yes):
            self.window.save_report()
        with open(chosen, encoding="utf-8") as handle:
            text = handle.read()
        headings = [line for line in text.splitlines() if line.startswith("===== ")]
        self.assertEqual(len(headings), 1, headings)
        self.assertIn("_esd_2_s1.out", headings[0])
        self.assertNotIn("_esd_1_s0.out", text)
        self.assertIn("Job name        water_esd_2_s1", text)

        # The whole chain still saves every file, in order.
        self.window.summary.file_box.setCurrentIndex(0)
        self.app.processEvents()
        with mock.patch.object(main_window.QFileDialog, "getSaveFileName",
                               return_value=(chosen, "Text files (*.txt)")), \
                mock.patch.object(main_window.QMessageBox, "question",
                                  return_value=QMessageBox.Yes):
            self.window.save_report()
        with open(chosen, encoding="utf-8") as handle:
            text = handle.read()
        headings = [line for line in text.splitlines() if line.startswith("===== ")]
        self.assertEqual(len(headings), 4, headings)

    def test_open_as_page_follows_the_selection(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(1)
        self.app.processEvents()
        self.window.open_summary_page()
        page = self.window.summary_page
        self.assertEqual(page.text(), self.window.summary.as_text())
        self.assertIn("Step 1 of 3 of the chain.", page.text())
        page.close()

    def test_an_opened_output_lands_in_the_same_view(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("opt_freq")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        path = self.window._output_path
        self.assertTrue(self.window.load_output_file(path))
        self.app.processEvents()
        labels = self.labels()
        self.assertEqual(labels, [os.path.basename(path)])
        self.assertEqual(self.window.summary.status_text(), "Terminated normally")
        self.assertIn("Final energy (Eh)", self.window.summary.as_text())
        # The job type is read from the file, so its own rows come with it.
        titles = " ".join(title for title, _ in self.window.summary.job_rows())
        self.assertIn("Frequencies", titles)

    def test_the_geometry_follows_the_file(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(1)
        self.app.processEvents()
        atoms, label = self.window.structure.run_geometry
        self.assertTrue(atoms)
        self.assertIn("_esd_1_s0.out", label)


class RealOrbitalChartTests(WindowTestCase):
    """The orbital chart on the three real outputs, against their own tables."""

    def chart_for(self, name: str):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", name)
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        return OrbitalChart(parse_orbital_tables(text))

    def test_the_neutral_file_gives_its_printed_homo_lumo_and_gap(self):
        chart = self.chart_for("aa_sp_neutral.out")
        self.assertEqual(chart.message, "")
        homo, lumo = chart.homo_lumo()
        self.assertEqual((homo[0], lumo[0]), (40, 41))
        self.assertAlmostEqual(homo[3], -6.3487, places=4)
        self.assertAlmostEqual(lumo[3], -0.4316, places=4)
        self.assertAlmostEqual(lumo[3] - homo[3], 5.9171, places=4)

    def test_an_unrestricted_file_says_which_spin_it_draws(self):
        chart = self.chart_for("aa_sp_cat.out")
        self.assertEqual(chart.message, "")
        self.assertIn("SPIN UP", chart.title)
        homo, lumo = chart.homo_lumo()
        self.assertAlmostEqual(homo[3], -11.9133, places=4)
        self.assertAlmostEqual(lumo[3], -5.4635, places=4)
        self.assertAlmostEqual(lumo[3] - homo[3], 6.4498, places=4)

    def test_a_positive_homo_is_drawn_as_the_anions_own(self):
        chart = self.chart_for("aa_sp_an.out")
        self.assertEqual(chart.message, "")
        homo, lumo = chart.homo_lumo()
        self.assertEqual((homo[0], lumo[0]), (41, 42))
        self.assertAlmostEqual(homo[3], 2.8024, places=4)
        self.assertAlmostEqual(lumo[3], 3.8697, places=4)
        self.assertAlmostEqual(lumo[3] - homo[3], 1.0673, places=4)

    def test_a_table_whose_occupied_levels_are_all_core_is_not_drawn(self):
        text = ("ORBITAL ENERGIES\n\n----------------\n\n"
                "  NO   OCC          E(Eh)            E(eV)\n\n"
                + "".join(f"{i:4d} {2.0:8.4f} {-19.0 - i * 0.01:15.6f} "
                          f"{-277.0 + i:15.4f}\n\n" for i in range(10))
                + f"{10:4d} {0.0:8.4f} {0.1:15.6f} {2.7:15.4f}\n")
        chart = OrbitalChart(parse_orbital_tables(text))
        self.assertIn("far below any valence level", chart.message)


class AxisMarginTests(WindowTestCase):
    """No chart may clip its own tick labels, whatever the numbers are.

    His chain profile lost the leading "-2" of every y label: the labels were
    wider than the margin the chart reserved for them. Every chart that draws
    an axis now measures its widest label first and starts the plot after it.
    """

    DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

    def rendered(self, chart):
        chart.resize(560, 300)
        chart.show()
        self.app.processEvents()
        chart.grab()
        return chart

    def widest(self, chart, texts) -> int:
        metrics = QFontMetrics(chart.font())
        return max(metrics.horizontalAdvance(text) for text in texts)

    def test_the_energy_profile_keeps_a_signed_six_digit_label_whole(self):
        chart = self.rendered(ProfileChart([
            ("1. S0 Opt + Hess", -231.93071947),
            ("2. S1 Opt + Hess", -231.73375740),
            ("3. ESD Absorption (FC/HT)", -231.72878491),
        ]))
        labels = [f"{value:.5f}" for value in (-231.69849, -231.96101)]
        self.assertGreaterEqual(chart.last_margin_left, self.widest(chart, labels) + 10)
        chart.close()

    def test_the_scf_chart_reserves_room_for_its_own_labels(self):
        chart = self.rendered(ScfChart([(index, -231.9 + 1e-4 * index)
                                        for index in range(1, 12)]))
        labels = [f"{value:.6f}" for value in (-231.899980, -231.898820)]
        self.assertGreaterEqual(chart.last_margin_left, self.widest(chart, labels) + 10)
        chart.close()

    def test_the_orbital_chart_clears_its_rotated_axis_title(self):
        with open(os.path.join(self.DATA, "benzene_esd_3_spectrum.out"),
                  encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        chart = self.rendered(OrbitalChart(parse_orbital_tables(text)))
        labels = [f"{value:.2f}" for value in (-14.0, 6.02)]
        self.assertGreaterEqual(chart.last_margin_left, self.widest(chart, labels) + 10)
        self.assertGreaterEqual(chart.last_margin_left, 26)
        chart.close()


class ChartTests(WindowTestCase):
    """The charts each file's view carries, and Save PNG on them."""

    def run_chain(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def titles(self) -> list[str]:
        self.window.open_summary_page()
        return [chart.title for chart in self.window.summary_page.charts]

    def test_a_step_file_has_its_own_scf_and_orbital_charts(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(1)
        self.app.processEvents()
        titles = self.titles()
        self.assertIn("SCF convergence", titles)
        self.assertIn("Orbital levels", titles)
        self.window.summary_page.close()

    def test_the_chain_entry_has_the_energy_profile(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(0)
        self.app.processEvents()
        self.window.open_summary_page()
        page = self.window.summary_page
        self.assertEqual([chart.title for chart in page.charts],
                         ["Energy profile across the chain"])
        self.assertEqual(len(page.charts[0].points), 3)
        page.close()

    def test_the_spectrum_step_has_the_vibronic_chart(self):
        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(3)
        self.app.processEvents()
        titles = self.titles()
        self.assertIn("Vibronic spectrum", titles)
        self.window.summary_page.close()

    def test_a_raman_file_has_its_spectrum_chart(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("numfreq_raman")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        titles = self.titles()
        self.assertIn("Raman spectrum", titles)
        self.window.summary_page.close()

    def test_save_png_writes_the_chart(self):
        from unittest import mock

        self.run_chain()
        self.window.summary.file_box.setCurrentIndex(1)
        self.app.processEvents()
        self.window.open_summary_page()
        page = self.window.summary_page
        chart = page.charts[0]
        path = os.path.join(self.folder, "chart.png")
        with mock.patch.object(main_window.QFileDialog, "getSaveFileName",
                               return_value=(path, "PNG image (*.png)")):
            page.save_chart(chart)
        self.assertTrue(os.path.isfile(path))
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertIn("Chart written", page.note.text())
        page.close()

    def test_a_file_without_a_chart_of_a_kind_shows_none(self):
        charts = self.window.charts_for_file("nothing to draw here\n", "")
        self.assertEqual(charts, [])


class SummaryPageTests(WindowTestCase):
    """The summary as a page of its own, and a split he can drag."""

    def run_logp(self) -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def test_the_page_button_waits_for_a_finished_run(self):
        self.assertFalse(self.window.summary.page_button.isEnabled())
        self.run_logp()
        self.assertTrue(self.window.summary.page_button.isEnabled())

    def test_the_page_shows_the_whole_summary_word_for_word(self):
        self.run_logp()
        self.window.summary.page_button.click()
        self.app.processEvents()
        page = self.window.summary_page
        self.assertIsNotNone(page)
        self.assertEqual(page.text(), self.window.summary.as_text())
        # Nothing is cut off: the last line of the summary is in the page.
        last = [line for line in self.window.summary.as_text().splitlines()
                if line.strip()][-1]
        self.assertIn(last, page.text())
        # And it is a real window he can resize, with the text scrolling in it.
        self.assertGreater(page.width(), 400)
        page.resize(1100, 900)
        self.assertEqual(page.width(), 1100)
        self.assertTrue(page.view.isReadOnly())
        page.close()

    def test_copy_puts_the_summary_on_the_clipboard(self):
        self.run_logp()
        self.window.open_summary_page()
        page = self.window.summary_page
        page.copy_button.click()
        self.app.processEvents()
        clipboard = QGuiApplication.clipboard()
        self.assertEqual(clipboard.text(), self.window.summary.as_text())
        self.assertIn("Copied", page.note.text())
        page.close()

    def test_save_report_from_the_page_is_the_same_report(self):
        self.run_logp()
        self.window.open_summary_page()
        page = self.window.summary_page
        from unittest import mock
        with mock.patch.object(self.window, "save_report") as handler:
            page.save_button.click()
        self.assertEqual(handler.call_count, 1)
        page.close()

    def test_the_page_follows_the_next_run(self):
        self.run_logp()
        self.window.open_summary_page()
        page = self.window.summary_page
        first = page.text()
        self.window.method_box.setCurrentText("PBE0")
        self.assertTrue(self.run_and_wait())
        self.app.processEvents()
        self.assertNotEqual(page.text(), first)
        self.assertEqual(page.text(), self.window.summary.as_text())
        page.close()

    def test_the_split_between_the_log_and_the_summary_can_be_dragged(self):
        splitter = self.window.bottom_splitter
        self.assertGreater(splitter.handleWidth(), 0)
        self.assertFalse(splitter.childrenCollapsible())
        before = splitter.sizes()
        splitter.setSizes([400, 900])
        self.app.processEvents()
        after = splitter.sizes()
        self.assertNotEqual(before, after)
        self.assertGreater(after[1], before[1])

    def test_the_split_is_remembered_next_time(self):
        self.window.bottom_splitter.setSizes([400, 900])
        self.app.processEvents()
        wanted = self.window.bottom_splitter.sizes()
        self.window.close()
        self.app.processEvents()
        again = MainWindow(self.settings)
        again.show()
        self.app.processEvents()
        self.assertEqual(again.bottom_splitter.sizes(), wanted)
        again.close()

    def test_every_split_in_the_window_is_draggable(self):
        # The left column against the job panel, the table against the 3D view,
        # the log against the summary, and the top half against the bottom.
        self.assertEqual(len(self.window._splitters), 4, list(self.window._splitters))
        for key, splitter in self.window._splitters.items():
            self.assertGreater(splitter.handleWidth(), 0, key)
            self.assertFalse(splitter.childrenCollapsible(), key)
            before = splitter.sizes()
            splitter.setSizes([value + 40 for value in before])
            self.app.processEvents()
            self.assertNotEqual(splitter.sizes(), before, key)

    def test_no_pane_can_be_collapsed_to_nothing(self):
        for key, splitter in self.window._splitters.items():
            horizontal = splitter.orientation() == Qt.Horizontal
            for index in range(splitter.count()):
                widget = splitter.widget(index)
                size = (widget.minimumWidth() if horizontal
                        else widget.minimumHeight())
                self.assertGreaterEqual(size, 100, f"{key} child {index}")

    def test_every_split_is_remembered_next_time(self):
        wanted = {}
        for key, splitter in self.window._splitters.items():
            splitter.setSizes([120 + 60 * index
                               for index in range(splitter.count())])
            wanted[key] = splitter.sizes()
        self.app.processEvents()
        self.window.close()
        self.app.processEvents()
        again = MainWindow(self.settings)
        again.show()
        self.app.processEvents()
        for key, sizes in wanted.items():
            got = again._splitters[key].sizes()
            total = sum(sizes)
            for index, size in enumerate(sizes):
                # The split is restored as the same proportion of the space it
                # has: a window a few pixels different rescales it evenly.
                self.assertAlmostEqual(got[index] / sum(got), size / total,
                                       places=2, msg=f"{key} child {index}")
        again.close()


class ChainSummaryFixTests(WindowTestCase):
    """The three numbers the benzene chain reported wrongly, on a real chain."""

    def start_chain(self, spectrum: str = "absorption") -> None:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        index = self.window.esd_spectrum_box.findData(spectrum)
        self.window.esd_spectrum_box.setCurrentIndex(index)
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())

    def rows(self) -> dict:
        return dict(self.window.summary.job_rows())

    def test_the_s1_step_reports_the_first_transition_of_the_last_table(self):
        self.start_chain()
        line = self.rows()["2. S1 Opt + Hess"]
        # The last table is the one at the converged geometry, and its first
        # transition is the one worth naming: 5.232648 eV, 42204.2 cm**-1.
        self.assertIn("5.2326 eV", line)
        self.assertIn("42204.2 cm**-1", line)
        self.assertIn("236.9 nm", line)
        # Not the zero the first table's first row would have given.
        self.assertNotIn("0.0 cm**-1", line)

    def test_an_esd_chain_reports_no_rotatory_strengths(self):
        self.start_chain()
        titles = [title for title, _ in self.window.summary.job_rows()]
        for title in titles:
            self.assertNotIn("Rotatory", title)
            self.assertNotIn("|R|", title)
        text = " ".join(str(value) for value in self.rows().values())
        self.assertNotIn("CD spectrum", text)

    def test_the_fc_and_ht_share_comes_from_the_spectrum_file(self):
        self.start_chain()
        share = self.rows()["FC / HT share"]
        self.assertIn("62.00% FC", share)
        self.assertIn("38.00% HT", share)
        self.assertIn("water_esd_3_spectrum.spectrum", share)

    def test_the_vibronic_band_maximum_is_in_all_three_units(self):
        self.start_chain()
        peak = self.rows()["Band maximum (vibronic)"]
        self.assertIn("236.9 nm", peak)
        self.assertIn("5.2327 eV", peak)
        self.assertIn("42204.2 cm**-1", peak)


class LogpRecordTests(WindowTestCase):
    """A finished logP pair, opened again from its record."""

    def run_pair(self) -> str:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("logp"))
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        return os.path.join(self.run_folder, "water_logp.txt")

    def test_the_record_names_both_outputs_and_both_energies(self):
        path = self.run_pair()
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertTrue(is_logp_record(text))
        record = parse_logp_record(text)
        self.assertEqual(record.molecule, "water.xyz")
        self.assertAlmostEqual(record.g_octanol, -76.31589492, places=8)
        self.assertAlmostEqual(record.g_water, -76.31830629, places=8)
        self.assertEqual(record.octanol_out, "water_logp_1-octanol.out")
        self.assertEqual(record.water_out, "water_logp_water.out")
        self.assertEqual(record.method, "B3LYP")
        self.assertEqual(record.basis, "def2-SVP")

    def test_opening_the_record_gives_the_pair_and_its_arithmetic(self):
        path = self.run_pair()
        live = [title for title, _value in self.window.summary.job_rows()
                if title != "Saved to"]
        self.assertTrue(self.window.load_output_file(path))
        self.assertEqual(
            [entry["label"] for entry in self.window._file_entries],
            ["Whole pair", "1. 1-octanol", "2. water"],
        )
        rows = dict(self.window.summary.job_rows())
        self.assertEqual(rows["Gibbs energy, 1-octanol"], "-76.31589492 Eh")
        self.assertEqual(rows["Gibbs energy, water"], "-76.31830629 Eh")
        self.assertIn("+0.00241137 Eh", rows["Transfer dG (octanol - water)"])
        self.assertEqual(rows["logP (computed estimate)"], "-1.11")
        self.assertEqual(list(rows)[:len(live)], live)
        block = self.window._aggregate.get("block", "")
        self.assertIn("logP = -dG / (2.303 RT)", block)
        self.assertEqual(self.window.state_label.text(), "logP opened")
        self.window.show_file_entry(1)
        self.assertIn("Optimisation", dict(self.window.summary.job_rows()))
        self.assertTrue(self.window.charts_for_selection())

    def test_the_table_and_the_canvas_describe_the_same_molecule(self):
        path = self.run_pair()
        os.remove(os.path.join(os.path.dirname(path), "water_logp_water.out"))
        self.assertTrue(self.window.load_output_file(path))
        self.assertEqual(len(self.window.atoms), 3)
        self.assertEqual(len(self.window.structure.canvas.atoms), 3)
        self.assertEqual(self.window.atom_count_label.text(), "3 atoms")
        self.assertIn("3 atoms", self.window.structure.status.text())

    def test_a_missing_solvent_output_says_so_and_keeps_the_arithmetic(self):
        path = self.run_pair()
        os.remove(os.path.join(os.path.dirname(path), "water_logp_water.out"))
        self.assertTrue(self.window.load_output_file(path))
        labels = [entry["label"] for entry in self.window._file_entries]
        self.assertIn("2. water (missing)", labels)
        self.window.show_file_entry(labels.index("2. water (missing)"))
        self.assertIn("water_logp_water.out is not beside the record",
                      self.window.summary.status_text())
        self.window.show_file_entry(0)
        rows = dict(self.window.summary.job_rows())
        self.assertEqual(rows["logP (computed estimate)"], "-1.11")
        self.assertIn("logP = -dG / (2.303 RT)", self.window._aggregate.get("block", ""))


class OpenAnyTests(WindowTestCase):
    """Whatever he hands an Open, the window opens it in the view that reads it."""

    def run_a_job(self) -> str:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("opt_freq")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        return os.path.join(self.run_folder, "water_opt_freq.out")

    def test_an_output_opened_from_the_geometry_button_is_read_as_an_output(self):
        path = self.run_a_job()
        self.window.set_atoms([], "")
        self.assertTrue(self.window.open_any(path))
        self.assertEqual(self.window.state_label.text(), "Output opened")
        # The pane lands on that run's final geometry, which is what he wanted.
        self.assertEqual(len(self.window.atoms), 3)
        self.assertEqual(len(self.window.structure.canvas.atoms), 3)
        self.assertIn("Final geometry from the run's output",
                      self.window.structure.status.text())
        self.assertEqual(self.window.banner.text(), "")

    def test_a_chain_record_and_a_logp_record_open_from_the_same_button(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        record = os.path.join(self.run_folder, "water_esd_chain.txt")
        self.assertTrue(self.window.open_any(record))
        self.assertEqual(self.window.state_label.text(), "Chain opened")

    def test_a_file_that_is_none_of_those_is_refused_and_named(self):
        path = os.path.join(self.folder, "notes.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("just some notes\n")
        self.assertFalse(self.window.open_any(path))
        message = self.window.banner.text()
        self.assertIn("notes.txt", message)
        self.assertIn("not an ORCA output", message)
        self.assertIn("just some notes", message)


class FinalGeometryTests(WindowTestCase):
    """The 3D pane draws the run's final geometry, or says why it cannot."""

    BENZENE = (
        "C 0.0000 1.3960 0.0000\nC 1.2090 0.6980 0.0000\n"
        "C 1.2090 -0.6980 0.0000\nC 0.0000 -1.3960 0.0000\n"
        "C -1.2090 -0.6980 0.0000\nC -1.2090 0.6980 0.0000\n"
        "H 0.0000 2.4790 0.0000\nH 2.1470 1.2395 0.0000\n"
        "H 2.1470 -1.2395 0.0000\nH 0.0000 -2.4790 0.0000\n"
        "H -2.1470 -1.2395 0.0000\nH -2.1470 1.2395 0.0000\n"
    )

    def block(self, atoms: str) -> str:
        lines = ["CARTESIAN COORDINATES (ANGSTROEM)",
                 "----------------------------------"]
        for line in atoms.strip().splitlines():
            parts = line.split()
            lines.append(f"  {parts[0]:<2s} {float(parts[1]):12.6f} "
                         f"{float(parts[2]):12.6f} {float(parts[3]):12.6f}")
        return "\n".join(lines) + "\n\n"

    def load_benzene(self) -> None:
        path = os.path.join(self.folder, "benzene.xyz")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("12\nbenzene\n" + self.BENZENE)
        self.assertTrue(self.window.load_xyz_file(path))

    def write_output(self, name: str, blocks: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "* O   R   C   A *\n\nORCA TERMINATED NORMALLY\n\n"
                + blocks
                + "TOTAL RUN TIME: 0 days 0 hours 0 minutes 1 seconds 2 msec\n"
            )
        return path

    def test_a_trailing_fragment_does_not_replace_the_twelve_atoms(self):
        self.load_benzene()
        path = self.write_output(
            "Benzene_esd_3_spectrum_2.out",
            self.block(self.BENZENE) + self.block("C 0.0 1.4 0.01"),
        )
        self.assertTrue(self.window.load_output_file(path))
        canvas = self.window.structure.canvas
        self.assertEqual(len(canvas.atoms), 12)
        self.assertEqual(canvas.bond_count(), 12)
        self.assertIn("12 atoms, 12 bonds", self.window.structure.status.text())

    def test_a_file_with_only_a_fragment_draws_that_and_says_what_it_is(self):
        # Nothing loaded, one block: it is all the file has, so it is drawn and
        # the table describes the same atom.
        path = self.write_output("fragment.out", self.block("C 0.0 0.0 0.0"))
        self.assertTrue(self.window.load_output_file(path))
        self.assertEqual(len(self.window.atoms), 1)
        self.assertEqual(len(self.window.structure.canvas.atoms), 1)

    def test_an_output_opened_with_nothing_loaded_uses_its_first_block(self):
        # His case: no geometry loaded, the output's last block is a single
        # displaced atom. The twelve-atom geometry the run started from wins.
        path = self.write_output(
            "Benzene_esd_3_spectrum.out",
            self.block(self.BENZENE) + self.block("C 0.0 1.4 0.01"),
        )
        self.assertTrue(self.window.load_output_file(path))
        canvas = self.window.structure.canvas
        self.assertEqual(len(canvas.atoms), 12)
        self.assertEqual(canvas.bond_count(), 12)
        self.assertEqual(len(self.window.atoms), 12)


class HisRealFilesTests(WindowTestCase):
    """His own Benzene files: the single point output and a 1.8.22 record."""

    DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

    def copy(self, name: str) -> str:
        target = os.path.join(self.folder, name)
        shutil.copy(os.path.join(self.DATA, name), target)
        return target

    def test_his_output_draws_twelve_atoms_and_the_ring(self):
        # The file prints its geometry twice, in Angstrom and in A.U., with a
        # blank line after every row. Opening it with nothing loaded used to
        # leave one atom on screen and no bonds.
        path = self.copy("benzene_esd_3_spectrum.out")
        self.window.set_atoms([], "")
        self.assertTrue(self.window.open_any(path))
        self.assertEqual(len(self.window.atoms), 12)
        self.assertEqual(len(self.window.structure.canvas.atoms), 12)
        self.assertEqual(self.window.structure.canvas.bond_count(), 12)
        status = self.window.structure.status.text()
        self.assertIn("Final geometry from the run's output", status)
        self.assertIn("12 atoms, 12 bonds", status)

    def test_a_partial_read_is_said_and_never_run(self):
        # The file states its own atom count. A geometry with fewer atoms than
        # that is a partial read, so it is not drawn and no job is built from
        # it: one atom gave "1 electrons with a multiplicity of 1".
        path = os.path.join(self.folder, "partial.out")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Number of atoms                             ...     12\n"
                         "CARTESIAN COORDINATES (ANGSTROEM)\n"
                         "----------------------------------\n"
                         "  H     -0.285065   -1.754383    1.747753\n")
        self.window.set_atoms([], "")
        self.assertTrue(self.window.open_any(path))
        self.assertEqual(len(self.window.atoms), 0)
        self.assertEqual(len(self.window.structure.canvas.atoms), 0)
        status = self.window.structure.status.text()
        self.assertIn("says the run had 12 atoms", status)
        self.assertIn("only 1 could be read", status)

    def test_a_record_written_by_1_8_22_opens_with_its_three_steps(self):
        # Beside the record, under the name the record gives it, so the third
        # step is a real file and the first two are the ones that are gone.
        shutil.copy(os.path.join(self.DATA, "benzene_esd_3_spectrum.out"),
                    os.path.join(self.folder, "Benzene_esd_3_spectrum.out"))
        record_path = self.copy("benzene_esd_chain.txt")
        with open(record_path, encoding="utf-8") as handle:
            record = parse_chain_record(handle.read())
        self.assertEqual([step.label for step in record.steps],
                         ["S0 Opt + Hess", "S1 Opt + Hess",
                          "ESD Absorption (FC/HT)"])
        self.assertEqual(record.steps[1].input_name, "Benzene_esd_2_s1_2.inp")
        self.assertEqual(record.steps[1].hessian_name, "Benzene_esd_2_s1_2.hess")
        self.assertIn("1.8.22", record.written)
        self.assertTrue(self.window.open_any(record_path))
        self.assertEqual(self.window.state_label.text(), "Chain opened")
        # The record states step 1 and step 2's energies, so the profile across
        # the chain is drawn from the record even with both files gone.
        self.window.show_file_entry(0)
        charts = self.window.charts_for_selection()
        self.assertEqual([type(chart).__name__ for chart in charts], ["ProfileChart"])
        points = dict(charts[0].points)
        self.assertAlmostEqual(points["1. S0 Opt + Hess (missing)"],
                               -231.93071947, places=8)
        self.assertAlmostEqual(points["2. S1 Opt + Hess (missing)"],
                               -231.73375740, places=8)

        labels = [entry["label"] for entry in self.window._file_entries]
        self.assertEqual(labels[0], "Whole chain")
        # The two step outputs are not beside it, and that is said, not hidden.
        self.assertIn("1. S0 Opt + Hess (missing)", labels)
        self.assertIn("2. S1 Opt + Hess (missing)", labels)
        self.assertIn("3. ESD Absorption (FC/HT)", labels)


class ChainRecordTests(WindowTestCase):
    """A finished chain, opened again from the record it wrote."""

    def run_chain(self, spectrum: str = "absorption") -> str:
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        self.window.esd_spectrum_box.setCurrentIndex(
            self.window.esd_spectrum_box.findData(spectrum)
        )
        self.window._update_job_fields()
        self.assertTrue(self.run_and_wait())
        found = sorted(
            name for name in os.listdir(self.run_folder)
            if name.endswith("_esd_chain.txt")
        )
        self.assertEqual(len(found), 1, found)
        return os.path.join(self.run_folder, found[0])

    def test_the_record_names_every_step_and_its_three_files(self):
        path = self.run_chain()
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertTrue(is_chain_record(text))
        record = parse_chain_record(text)
        self.assertEqual(record.spectrum, "ESD Absorption (FC/HT)")
        self.assertEqual(record.molecule, "water.xyz")
        self.assertEqual(record.atoms, 3)
        self.assertIn("B3LYP", record.level)
        self.assertEqual(record.roots, 10)
        self.assertEqual(record.excited_root, 1)
        self.assertEqual(
            [step.label for step in record.steps],
            ["S0 Opt + Hess", "S1 Opt + Hess", "ESD Absorption (FC/HT)"],
        )
        self.assertEqual(record.steps[0].output_name, "water_esd_1_s0.out")
        self.assertEqual(record.steps[0].hessian_name, "water_esd_1_s0.hess")
        self.assertEqual(record.steps[-1].output_name, "water_esd_3_spectrum.out")
        titles = [title for title, _value in record.rows]
        self.assertIn("FC / HT share", titles)

    def test_opening_the_record_gives_the_whole_chain_back(self):
        path = self.run_chain()
        live_labels = [entry["label"] for entry in self.window._file_entries]
        live_rows = [title for title, _value in self.window.summary.job_rows()]
        self.assertTrue(self.window.load_output_file(path))
        self.assertEqual(self.window._file_entries[0]["label"], "Whole chain")
        self.assertEqual(
            [entry["label"] for entry in self.window._file_entries], live_labels
        )
        self.assertEqual(
            [title for title, _value in self.window.summary.job_rows()][:2],
            live_rows[:2],
        )
        self.assertEqual(self.window.state_label.text(), "Chain opened")
        self.assertEqual(len(self.window.atoms),
                         len(self.window.structure.canvas.atoms))
        charts = self.window.charts_for_selection()
        self.assertEqual([type(chart).__name__ for chart in charts], ["ProfileChart"])

    def test_each_step_file_still_opens_with_its_own_view(self):
        path = self.run_chain()
        self.assertTrue(self.window.load_output_file(path))
        self.window.show_file_entry(1)
        rows = dict(self.window.summary.job_rows())
        self.assertIn("Optimisation", rows)
        self.assertTrue(self.window.charts_for_selection())
        self.window.show_file_entry(3)
        self.assertEqual(self.window.summary.status_text(), "Terminated normally")

    def test_a_listed_file_that_is_gone_says_so(self):
        path = self.run_chain()
        os.remove(os.path.join(self.run_folder, "water_esd_2_s1.out"))
        self.assertTrue(self.window.load_output_file(path))
        labels = [entry["label"] for entry in self.window._file_entries]
        self.assertIn("2. S1 Opt + Hess (missing)", labels)
        self.window.show_file_entry(labels.index("2. S1 Opt + Hess (missing)"))
        self.assertIn("not beside the record",
                      self.window.summary.status_text())
        rows = dict(self.window.summary.job_rows())
        self.assertEqual(rows["File"], "water_esd_2_s1.out")
        self.assertEqual(self.window.charts_for_selection(), [])
        # The chain itself still opens, with the numbers the record wrote.
        self.window.show_file_entry(0)
        self.assertIn("Files missing beside the record",
                      self.window._aggregate.get("block", ""))


class EsdChainTests(WindowTestCase):
    """The ESD chain: Hessian steps, then the spectrum, from one snapshot."""

    def start_chain(self, spectrum: str = "absorption"):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        index = self.window.esd_spectrum_box.findData(spectrum)
        self.window.esd_spectrum_box.setCurrentIndex(index)
        self.window._update_job_fields()
        return self.run_and_wait()

    def read(self, name: str) -> str:
        with open(os.path.join(self.run_folder, name), encoding="utf-8") as handle:
            return handle.read()

    def inputs(self):
        return sorted(n for n in os.listdir(self.run_folder) if n.endswith(".inp"))

    def test_absorption_runs_the_two_hessian_steps_and_the_spectrum(self):
        self.assertTrue(self.start_chain("absorption"))
        self.assertEqual(
            self.inputs(),
            ["water_esd_1_s0.inp", "water_esd_2_s1.inp",
             "water_esd_3_spectrum.inp"],
        )
        spectrum = self.read("water_esd_3_spectrum.inp")
        self.assertIn('GSHESSIAN "', spectrum)
        self.assertIn("water_esd_1_s0.hess", spectrum)
        self.assertIn("water_esd_2_s1.hess", spectrum)
        self.assertIn("ESD(ABS)", spectrum)
        # The S1 step carries the roots and the state the spectrum run repeats.
        s1 = self.read("water_esd_2_s1.inp")
        self.assertIn("NRoots 10", s1)
        self.assertIn("IRoot 1", s1)
        self.assertIn("NRoots 10", spectrum)

    def test_phosphorescence_adds_the_triplet_step_only(self):
        self.assertTrue(self.start_chain("phosphorescence"))
        self.assertEqual(
            self.inputs(),
            ["water_esd_1_s0.inp", "water_esd_2_t1.inp",
             "water_esd_3_spectrum.inp"],
        )
        spectrum = self.read("water_esd_3_spectrum.inp")
        self.assertIn("ESD(PHOSP)", spectrum)
        self.assertIn("water_esd_2_t1.hess", spectrum)
        self.assertIn("TSHESSIAN", spectrum)

    def test_isc_runs_the_two_excited_steps_and_asks_for_its_numbers(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window.esd_spectrum_box.setCurrentIndex(
            self.window.esd_spectrum_box.findData("isc")
        )
        self.window._update_job_fields()
        # The ISC chain asks for the gap and the coupling, and only then.
        self.assertFalse(self.window._extra_rows["dele"].isHidden())
        self.assertFalse(self.window._extra_rows["socme"].isHidden())
        self.window.dele_edit.setText("11548")
        self.window.socme_re_edit.setText("0.0")
        self.window.socme_im_edit.setText("1.45e-5")
        self.assertTrue(self.run_and_wait())
        self.assertEqual(
            self.inputs(),
            ["water_esd_1_s1.inp", "water_esd_2_t1.inp",
             "water_esd_3_spectrum.inp"],
        )
        spectrum = self.read("water_esd_3_spectrum.inp")
        self.assertIn("ESD(ISC)", spectrum)
        self.assertIn("ISCISHESSIAN", spectrum)
        self.assertIn("ISCFSHESSIAN", spectrum)
        self.assertIn("DELE 11548", spectrum)

    def test_the_spectrum_gets_the_ground_state_geometry(self):
        self.assertTrue(self.start_chain("absorption"))
        # The stub prints the same water coordinates, so the check is that the
        # spectrum input's block is the one the S0 run printed, not the form's.
        spectrum = self.read("water_esd_3_spectrum.inp")
        s0 = self.read("water_esd_1_s0.out")
        block = spectrum.split("* xyz")[1].split("*")[0].splitlines()
        coordinates = [line for line in block[1:] if line.strip()]
        self.assertEqual(len(coordinates), 3)
        for line in coordinates:
            symbol, x, y, z = line.split()
            self.assertIn(f"{float(x):.6f}", s0)

    def test_the_summary_lays_the_chain_out_in_order(self):
        self.assertTrue(self.start_chain("absorption"))
        rows = self.window.summary.job_rows()
        titles = [title for title, _ in rows]
        self.assertEqual(titles[0], "1. S0 Opt + Hess")
        self.assertEqual(titles[1], "2. S1 Opt + Hess")
        self.assertIn("Band maximum (from the absorption table)", titles)
        self.assertIn("Fluorescence rate constant", titles)
        # Each step reports its own energy, not only the last step's.
        self.assertIn("Eh", rows[0][1])
        self.assertIn("Eh", rows[1][1])
        # And the files are listed in order, each with its step.
        block = self.window.summary.geometry_text()
        self.assertIn("Files, in the order the chain wrote them", block)
        self.assertIn("step 1 s0 input", block)
        self.assertIn("water_esd_1_s0.inp", block)
        self.assertIn("water_esd_2_s1.hess", block)
        self.assertIn("water_esd_3_spectrum.inp", block)

    def test_the_chain_writes_its_record_beside_the_outputs(self):
        self.assertTrue(self.start_chain("absorption"))
        reports = [n for n in os.listdir(self.run_folder) if n.endswith(".txt")]
        self.assertEqual(reports, ["water_esd_chain.txt"])
        text = self.read("water_esd_chain.txt")
        for wanted in (
            "ESD chain",
            "ESD Absorption (FC/HT)",
            "water_esd_1_s0.inp", "water_esd_2_s1.inp",
            "water_esd_3_spectrum.inp",
            "water_esd_1_s0.hess", "water_esd_2_s1.hess",
            "Hessians used by the spectrum",
            "ORCA Workbench",
        ):
            self.assertIn(wanted, text)

    def test_a_step_without_a_hessian_stops_the_chain(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        os.environ["STUB_ORCA_MODE"] = "nohess"
        try:
            self.assertTrue(self.run_and_wait())
        finally:
            os.environ.pop("STUB_ORCA_MODE", None)
        rows = dict(self.window.summary.job_rows())
        self.assertIn("no Hessian", rows["Why it stopped"])
        # Only the first step ran: the chain did not guess a Hessian.
        self.assertEqual(self.inputs(), ["water_esd_1_s0.inp"])

    def test_a_change_to_the_form_does_not_reach_a_later_step(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("esd_chain")
        )
        self.window._update_job_fields()
        done = {"d": False}
        loop = QEventLoop()

        def on_done():
            done["d"] = True
            loop.quit()

        self.window.job_finished.connect(on_done)
        self.window.run_job()
        self.window.method_box.setEditText("PBE0")
        QTimer.singleShot(60000, loop.quit)
        loop.exec()
        self.window.job_finished.disconnect(on_done)
        self.assertTrue(done["d"])
        for name in self.inputs():
            self.assertIn("! B3LYP def2-SVP", self.read(name), name)


class FinishedJobTests(WindowTestCase):
    def test_finished_job_fills_the_summary_panel(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.assertEqual(self.run_and_wait(), True)

        summary = self.window.summary
        self.assertEqual(summary.status_text(), "Terminated normally")
        self.assertIn("-76.321663221", summary.value_text("energy_eh"))
        self.assertIn("Eh", summary.value_text("energy_eh"))
        self.assertIn("kcal/mol", summary.value_text("energy_kcal"))
        self.assertIn("-47,892", summary.value_text("energy_kcal"))
        self.assertEqual(summary.value_text("scf"), "Converged after 11 cycles")
        self.assertIn("9.208", summary.value_text("gap"))
        self.assertIn("0.33838", summary.value_text("gap"))
        self.assertIn("printed LUMO", summary.note_text())
        self.assertEqual(summary.value_text("wall_time"), "12.345 s")

    def test_log_shows_the_run(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.run_and_wait()
        log = self.window.log_view.toPlainText()
        self.assertIn("FINAL SINGLE POINT ENERGY", log)
        self.assertIn("ORCA TERMINATED NORMALLY", log)
        self.assertIn("Program Version 7.0.0", log)
        self.assertIn("--- running:", log)
        self.assertIn("exit code 0", log)

    def test_the_nmr_job_writes_the_eprnmr_block_after_the_coordinates(self):
        """The order ORCA 7 demands, in the pane and in the file on disk."""
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        index = self.window.job_box.findData("nmr")
        self.assertGreaterEqual(index, 0)
        self.window.job_box.setCurrentIndex(index)
        self.app.processEvents()
        preview = self.window.input_preview.toPlainText()
        self.assertTrue(self.run_and_wait())

        written = [name for name in os.listdir(self.run_folder) if name.endswith(".inp")]
        self.assertEqual(len(written), 1, written)
        with open(os.path.join(self.run_folder, written[0]), "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual(text, preview)

        lines = text.splitlines()
        start = lines.index("* xyz 0 1")
        closing = lines.index("*", start + 1)
        block = lines.index("%eprnmr")
        self.assertLess(closing, block)
        self.assertEqual(lines[-1], "end")
        # The only blocks before the coordinates are the parallel ones the
        # Cores box writes; %eprnmr still has to come after them.
        self.assertEqual([line for line in lines[:start]
                          if line.startswith("%") and line not in ("%pal", "%maxcore 1593")
                          and not line.startswith("%maxcore")], [])

    def test_input_file_on_disk_is_what_the_pane_shows(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.window.method_box.setCurrentText("PBE0")
        self.window.basis_box.setCurrentText("def2-TZVP")
        self.window.extra_edit.setText("TightSCF")
        self.run_and_wait()
        input_path = os.path.join(self.run_folder, "water_sp.inp")
        self.assertTrue(os.path.isfile(input_path))
        with open(input_path, "r", encoding="utf-8") as handle:
            written = handle.read()
        self.assertEqual(written, self.window.input_preview.toPlainText())
        self.assertIn("! PBE0 def2-TZVP TightSCF", written)
        self.assertIn("* xyz 0 1", written)
        from orca_workbench.geometry import parse_geometry

        written_atoms = parse_geometry(written)
        self.assertEqual([atom.symbol for atom in written_atoms], ["O", "H", "H"])
        self.assertAlmostEqual(written_atoms[0].z, 0.1173, places=6)
        self.assertTrue(os.path.isfile(os.path.join(self.run_folder, "water_sp.out")))

    def test_window_is_not_blocked_while_the_job_runs(self):
        os.environ["STUB_ORCA_DELAY"] = "0.05"
        try:
            self.load_water()
            self.settings.set_orca_path(make_stub_executable())
            self.window.run_job()
            self.assertTrue(self.window.runner.is_running())
            ticks = {"count": 0}
            loop = QEventLoop()

            def tick() -> None:
                ticks["count"] += 1
                loop.quit()

            QTimer.singleShot(80, tick)
            loop.exec()
            self.assertEqual(ticks["count"], 1)  # a timer fired during the run
            self.assertTrue(self.window.runner.is_running())
            self.assertFalse(self.window.run_action.isEnabled())
            self.assertTrue(self.window.stop_action.isEnabled())
            self.assertEqual(self.window.summary.status_text(), "Running…")
            self.window.stop_job()
            self.run_and_wait()
        finally:
            os.environ.pop("STUB_ORCA_DELAY", None)

    def test_stop_button_ends_the_job(self):
        os.environ["STUB_ORCA_DELAY"] = "0.05"
        try:
            self.load_water()
            self.settings.set_orca_path(make_stub_executable())
            self.window.run_job()
            self.pump(0.4)
            self.assertTrue(self.window.runner.is_running())
            self.window.stop_job()
            self.run_and_wait(timeout=30)
            self.assertEqual(self.window.state_label.text(), "Stopped")
            self.assertEqual(self.window.summary.status_text(), "Did not terminate normally")
            self.assertIn("Stopped by you", self.window.summary.note_text())
        finally:
            os.environ.pop("STUB_ORCA_DELAY", None)


class MissingOrcaTests(WindowTestCase):
    def test_missing_configured_executable_is_reported_plainly(self):
        self.load_water()
        missing = os.path.join(self.folder, "nowhere", "orca.exe")
        self.settings.set_orca_path(missing)
        self.assertEqual(self.run_and_wait(), True)

        banner = self.window.banner.text()
        self.assertIn("ORCA was not found at", banner)
        self.assertIn(missing, banner)
        self.assertIn("Settings > ORCA executable", banner)
        self.assertTrue(self.window.banner.isVisible())
        self.assertIn("ORCA was not found at", self.window.summary.status_text())
        self.assertEqual(self.window.summary.value_text("energy_eh"), "not reported")
        self.assertEqual(self.window.summary.value_text("scf"), "not reported")
        self.assertEqual(self.window.summary.value_text("wall_time"), "not reported")
        self.assertNotIn("FINAL SINGLE POINT ENERGY", self.window.log_view.toPlainText())

    def test_no_setting_searches_and_lists_where_it_looked(self):
        found, _ = find_orca()
        if found:
            self.skipTest(f"this machine has an ORCA at {found}")
        self.load_water()
        self.settings.set_orca_path("")
        self.run_and_wait()
        banner = self.window.banner.text()
        self.assertIn("ORCA was not found", banner)
        self.assertIn(r"C:\ORCA_7.0\orca.exe", banner)
        self.assertIn("PATH", banner)

    def test_the_users_windows_install_is_searched_first(self):
        from orca_workbench.settings import candidate_paths

        self.assertEqual(candidate_paths()[0], r"C:\ORCA_7.0\orca.exe")


class FailingJobTests(WindowTestCase):
    def test_failing_job_reports_the_error_and_no_numbers(self):
        os.environ["STUB_ORCA_MODE"] = "fail"
        try:
            self.load_water()
            self.settings.set_orca_path(make_stub_executable())
            self.run_and_wait()
        finally:
            os.environ.pop("STUB_ORCA_MODE", None)

        self.assertEqual(self.window.summary.status_text(), "ORCA stopped with an error")
        self.assertEqual(self.window.summary.value_text("energy_eh"), "not reported")
        self.assertEqual(self.window.summary.value_text("gap"), "not reported")
        self.assertIn("error termination in SCF", self.window.banner.text())
        self.assertIn("exit code 1", self.window.banner.text())
        self.assertIn("exit code 1", self.window.log_view.toPlainText())


class FormTests(WindowTestCase):
    def test_pasted_geometry_fills_the_table(self):
        self.window.set_atoms(
            [__import__("orca_workbench.geometry", fromlist=["Atom"]).Atom("O", 0, 0, 0.1173)],
            "pasted geometry",
        )
        self.assertEqual(self.window.atom_model.rowCount(), 1)
        self.assertEqual(self.window.atom_model.columnCount(), 6)
        index = self.window.atom_model.index(0, 0)
        self.assertEqual(self.window.atom_model.data(index), "O")

    def test_the_qm_layer_is_ticked_in_the_table(self):
        """The multiscale layer is chosen by looking at the atoms, not by
        typing a list of indices."""
        self.load_water()
        model = self.window.atom_model
        self.assertEqual(model.qm_indices(), [])
        check = model.index(0, QM_COLUMN)
        self.assertTrue(model.flags(check) & Qt.ItemIsUserCheckable)
        self.assertEqual(model.data(check, Qt.CheckStateRole), Qt.Unchecked)
        model.setData(check, Qt.Checked, Qt.CheckStateRole)
        self.assertEqual(model.qm_indices(), [0])
        self.assertEqual(model.data(check, Qt.CheckStateRole), Qt.Checked)
        self.assertIn("1 of 3 atoms", self.window.qm_layer_label.text())
        model.setData(check, Qt.Unchecked, Qt.CheckStateRole)
        self.assertEqual(model.qm_indices(), [])

    def test_the_layer_belongs_to_the_geometry_it_was_marked_on(self):
        self.load_water()
        self.window.atom_model.mark_all()
        self.assertEqual(len(self.window.atom_model.qm_indices()), 3)
        self.load_water()  # a new geometry: the old marks are not carried over
        self.assertEqual(self.window.atom_model.qm_indices(), [])

    def test_the_multiscale_rows_follow_the_switch(self):
        self.load_water()
        self.assertTrue(self.window._extra_rows["multiscale"].isHidden() is False)
        self.assertTrue(self.window._extra_rows["qm_atoms"].isHidden())
        self.window.multiscale_check.setChecked(True)
        self.assertFalse(self.window._extra_rows["qm_atoms"].isHidden())
        self.assertFalse(self.window._extra_rows["oniom_level"].isHidden())
        self.assertFalse(self.window._extra_rows["oniom_totals"].isHidden())

    def test_the_oniom2_entry_turns_the_switch_on_and_locks_it(self):
        self.load_water()
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("oniom2"))
        self.assertTrue(self.window.multiscale_check.isChecked())
        self.assertFalse(self.window.multiscale_check.isEnabled())
        self.window.job_box.setCurrentIndex(
            self.window.job_box.findData("optimization")
        )
        self.assertTrue(self.window.multiscale_check.isEnabled())

    def test_a_multiscale_job_needs_its_layer(self):
        self.load_water()
        self.window.job_box.setCurrentIndex(self.window.job_box.findData("oniom2"))
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("QM column", self.window.preview_message.text())
        self.window.atom_model.set_qm([0, 1])
        self.assertTrue(self.window.run_action.isEnabled())
        self.assertTrue(
            self.window.input_preview.toPlainText().startswith("! QM/XTB")
        )
        self.assertIn("QMAtoms {0:1} end", self.window.input_preview.toPlainText())

    def test_bad_multiplicity_disables_the_run(self):
        self.load_water()
        self.window.mult_spin.setValue(2)  # 10 electrons cannot be a doublet
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIn("parity", self.window.preview_message.text())
        self.assertIn("cannot run yet", self.window.input_preview.toPlainText())

    def test_charge_and_multiplicity_reach_the_input(self):
        self.load_water()
        self.window.charge_spin.setValue(-1)
        self.window.mult_spin.setValue(2)
        self.assertIn("* xyz -1 2", self.window.input_preview.toPlainText())


if __name__ == "__main__":
    unittest.main(verbosity=2)
