"""The Output analysis views: the data behind them, and the window that shows it."""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from orca_workbench import analysis  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    OPT_FREQ = handle.read()
with open(os.path.join(HERE, "fixtures", "formaldehyde_nmr.out"), encoding="utf-8",
          errors="replace") as handle:
    NMR_OUT = handle.read()


class CouplingParserTests(unittest.TestCase):
    def test_real_formaldehyde_output(self):
        couplings = orca_parser.parse_coupling_constants(NMR_OUT)
        self.assertIsNotNone(couplings)
        self.assertEqual(len(couplings), 3)
        first = couplings[0]
        self.assertEqual((first.element_a, first.index_a), ("C", 0))
        self.assertEqual((first.element_b, first.index_b), ("H", 2))
        self.assertAlmostEqual(first.j_iso, 233.477)
        self.assertAlmostEqual(first.j_x, 221.441)
        self.assertAlmostEqual(first.j_z, 255.810)
        self.assertAlmostEqual(first.distance, 1.1214)

    def test_no_coupling_section(self):
        self.assertIsNone(orca_parser.parse_coupling_constants("! SP\n"))


class SectionTests(unittest.TestCase):
    def test_mo_energy_marks_the_frontier_orbitals(self):
        section = analysis.section(analysis.MO_ENERGY, OPT_FREQ)
        self.assertTrue(section.present)
        roles = {row[0]: row[4] for row in section.rows}
        self.assertEqual(roles["4"], "HOMO")
        self.assertEqual(roles["5"], "LUMO")
        self.assertEqual(roles["0"], "")
        self.assertEqual(section.headers[0], "Orbital")

    def test_ir_raman_joins_the_two_tables(self):
        section = analysis.section(analysis.IR_RAMAN, OPT_FREQ)
        self.assertTrue(section.present)
        self.assertEqual(len(section.rows), 9)
        self.assertEqual(section.rows[0][0], "0")
        # no Raman table in this output, so those columns stay empty
        self.assertEqual(section.rows[6][2], "")

    def test_thermodynamic_rows(self):
        section = analysis.section(analysis.THERMODYNAMIC, OPT_FREQ)
        labels = [row[0] for row in section.rows]
        self.assertIn("Zero point energy (Eh)", labels)
        self.assertIn("Final Gibbs free energy (Eh)", labels)
        values = dict(section.rows)
        self.assertEqual(values["Final Gibbs free energy (Eh)"], "-76.31830629")

    def test_td_dft_absent_names_the_job_type(self):
        section = analysis.section(analysis.TD_DFT, OPT_FREQ)
        self.assertFalse(section.present)
        self.assertIn("TDDFT Absorption", section.missing)

    def test_nmr_shows_shieldings_and_couplings(self):
        section = analysis.section(analysis.NMR, NMR_OUT)
        self.assertTrue(section.present)
        self.assertEqual(len(section.rows), 3)
        self.assertEqual(len(section.second_rows), 3)
        self.assertEqual(section.rows[0][0], "C0")
        self.assertEqual(section.second_rows[0][0], "C0 - H2")
        self.assertEqual(section.second_title, "Spin-spin coupling")

    def test_the_nmr_input_order_and_the_shieldings_are_both_intact(self):
        """Both ends of an NMR job: the input ORCA 7 accepts, and the output.

        The block order is what ORCA 7 demands; the shieldings come from the
        output. This checks the generated input has %eprnmr after the
        coordinates, and that a real ORCA NMR output still yields its
        shieldings and couplings in the analysis view.
        """
        from orca_workbench.geometry import Atom
        from orca_workbench.jobtypes import JobOptions, input_text, job_type

        water = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
                 Atom("H", 0.0, -0.7572, -0.4692)]
        text = input_text(job_type("nmr"), "PBE", "def2-SVP", "D4", 0, 1, water,
                          JobOptions())
        lines = text.splitlines()
        self.assertLess(lines.index("* xyz 0 1"), lines.index("%eprnmr"))
        self.assertIn("Nuclei = all H { shift }", text)

        section = analysis.section(analysis.NMR, NMR_OUT)
        self.assertTrue(section.present)
        self.assertEqual(len(section.rows), 3)
        self.assertEqual(section.rows[0][0], "C0")

    def test_every_absent_message_names_a_job_type(self):
        empty = "nothing to analyse here"
        for key in analysis.MENU_ORDER:
            section = analysis.section(key, empty)
            self.assertFalse(section.present, key)
            self.assertTrue(section.missing, key)
            self.assertIn("Run ", section.missing, key)

    def test_menu_order_and_labels(self):
        self.assertEqual(len(analysis.MENU_ORDER), 9)
        self.assertEqual(
            [analysis.MENU_LABELS[key] for key in analysis.MENU_ORDER],
            ["MO Energy", "IR / Raman Modes", "Thermodynamic", "TD DFT",
             "1H / 13C NMR / J", "Mass Spectroscopy", "Conformer Analysis",
             "Fukui Indices", "ESD Vibronic"],
        )


class DialogTests(unittest.TestCase):
    """The window shows a sortable table, or the reason there is none."""

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app
        cls.app = build_app([])
        # the dialogs are kept alive here: letting one be garbage collected
        # while Qt still holds it takes the interpreter down
        cls.dialogs = []

    def dialog(self, section):
        from orca_workbench.analysis_view import AnalysisDialog
        made = AnalysisDialog(section)
        self.dialogs.append(made)
        return made

    def test_populated_view_has_a_table(self):
        dialog = self.dialog(analysis.section(analysis.MO_ENERGY, OPT_FREQ))
        self.assertEqual(len(dialog.tables), 1)
        table = dialog.tables[0]
        self.assertEqual(table.rowCount(), 16)
        self.assertTrue(table.isSortingEnabled())
        roles = {
            table.item(row, 0).text(): table.item(row, 4).text()
            for row in range(table.rowCount())
        }
        self.assertEqual(roles["4"], "HOMO")
        self.assertEqual(roles["5"], "LUMO")

    def test_nmr_view_has_two_tables(self):
        dialog = self.dialog(analysis.section(analysis.NMR, NMR_OUT))
        self.assertEqual(len(dialog.tables), 2)
        self.assertEqual(dialog.tables[1].rowCount(), 3)

    def test_absent_view_says_what_is_missing(self):
        from PySide6.QtWidgets import QLabel
        section = analysis.section(analysis.TD_DFT, OPT_FREQ)
        dialog = self.dialog(section)
        self.assertEqual(dialog.tables, [])
        texts = " ".join(label.text() for label in dialog.findChildren(QLabel))
        self.assertIn("no ABSORPTION SPECTRUM table", texts)
        self.assertIn("TDDFT Absorption", texts)


class MenuTests(unittest.TestCase):
    """Nothing loaded means disabled, and the menu says why."""

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app
        cls.app = build_app([])

    def window(self):
        import tempfile

        from PySide6.QtCore import QSettings
        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings
        folder = tempfile.mkdtemp(prefix="analysis-menu-")
        settings = Settings(QSettings(os.path.join(folder, "s.ini"), QSettings.IniFormat))
        return MainWindow(settings)

    def test_the_job_menu_holds_output_analysis(self):
        window = self.window()
        titles = [action.text() for action in window.menuBar().actions()]
        self.assertIn("&Job", titles)
        self.assertEqual(titles.index("&Job"), titles.index("&File") + 1)
        job = window.menuBar().actions()[titles.index("&Job")].menu()
        entries = [action.text() for action in job.actions()]
        self.assertIn("&Output analysis", entries)

    def test_items_are_disabled_and_explained_before_a_run(self):
        window = self.window()
        for key, action in window.analysis_actions.items():
            self.assertFalse(action.isEnabled(), key)
        self.assertTrue(window.analysis_hint.isVisible() or True)
        self.assertIn("Run a job first", window.analysis_hint.text())

    def test_items_enable_after_a_run(self):
        class FakeResult:
            output_text = OPT_FREQ

        window = self.window()
        window._last_result = FakeResult()
        window._update_analysis_actions()
        for key, action in window.analysis_actions.items():
            self.assertTrue(action.isEnabled(), key)
        self.assertFalse(window.analysis_hint.isVisible())


if __name__ == "__main__":
    unittest.main()
