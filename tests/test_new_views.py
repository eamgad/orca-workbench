"""The new analysis views: mass spectrum, conformers, Fukui, ESD vibronic.

Run from the project folder:  python -m unittest discover -s tests -t .

The ORCA outputs here are synthetic, built from the formats the ORCA 7 manual
prints: the GOAT final ensemble table (manual 4.11.3), the Mulliken charges
table (the layout the water fixture carries) and the "spectrum was saved in"
line the ESD chapter shows. The water output in tests/fixtures is a real one and
is used wherever it is enough.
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

from orca_workbench import analysis, massspec  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    WATER_OUT = handle.read()

# The GOAT final ensemble table as the ORCA 7 manual prints it (4.11.3), with
# that example's numbers, cut to six conformers and its summary lines.
GOAT_OUT = """
                # Final ensemble info #
                Conformer     Energy     Degen.   % total   % cumul.
                              (kcal/mol)
                ------------------------------------------------------
                        0     0.000          1      37.96      37.96
                        1     0.503          1      16.25      54.20
                        2     0.914          1       8.11      62.32
                        3     1.159          1       5.37      67.68
                        4     1.297          2       8.50      76.03
                        5     1.320          1       4.09      76.03

Conformers below 3 kcal/mol: 5
Lowest energy conformer    : -34.346656 Eh
Sconf at 298.15 K          :  4.54 cal/(molK)
Gconf at 298.15 K          : -0.56 kcal/mol
Writing final ensemble to HIS.finalensemble.xyz
"""


def charges_table(rows) -> str:
    """A MULLIKEN ATOMIC CHARGES table in ORCA's own layout."""
    lines = ["MULLIKEN ATOMIC CHARGES", "------------------------"]
    for index, (symbol, charge) in enumerate(rows):
        lines.append(f"  {index:3d} {symbol} : {charge:10.6f}")
    lines.append(f"Sum of atomic charges: {sum(c for _s, c in rows):10.7f}")
    lines.append("")
    return "\n".join(lines)


def open_shell_charges_table(rows) -> str:
    """The open-shell table, as ORCA prints it: charge then spin population.

    Taken from real ORCA output: the header is "MULLIKEN ATOMIC CHARGES AND
    SPIN POPULATIONS", every row carries two numbers, and the sum lines name
    charges and spin populations separately.
    """
    lines = ["--------------------------------------------",
             "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS",
             "--------------------------------------------"]
    for index, (symbol, charge, spin) in enumerate(rows):
        lines.append(f"  {index:3d} {symbol} : {charge:10.6f}  {spin:10.6f}")
    lines.append(f"Sum of atomic charges         : {sum(c for _s, c, _p in rows):10.7f}")
    lines.append(f"Sum of atomic spin populations: {sum(p for _s, _c, p in rows):10.7f}")
    lines.append("")
    return "\n".join(lines)


def open_shell_output(rows) -> str:
    """A small open-shell output: coordinates, then the spin-bearing table."""
    return ("CARTESIAN COORDINATES (ANGSTROEM)\n"
            "---------------------------------\n" + "\n".join(
                f"  {symbol}   0.000000   0.000000   {0.1 * index:.6f}"
                for index, (symbol, _charge, _spin) in enumerate(rows)) + "\n\n"
            + open_shell_charges_table(rows))


def output_with_charges(rows) -> str:
    """A small output holding just enough for the charge readers."""
    return ("CARTESIAN COORDINATES (ANGSTROEM)\n"
            "---------------------------------\n" + "\n".join(
                f"  {symbol}   0.000000   0.000000   {0.1 * index:.6f}"
                for index, (symbol, _charge) in enumerate(rows)) + "\n\n"
            + charges_table(rows))


NEUTRAL = [("O", -0.293606), ("H", 0.146803), ("H", 0.146803)]
CATION = [("O", -0.143606), ("H", 0.071803), ("H", 0.071803)]
ANION = [("O", -0.433606), ("H", 0.216803), ("H", 0.216803)]

# The same water, open shell: a doublet cation and a doublet anion, each row
# carrying a charge and a spin population. The spins are deliberately nothing
# like the charges, so a reader that takes the wrong column cannot pass.
REAL_NEUTRAL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "aa_sp_neutral.out")
REAL_CATION = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "data", "aa_sp_cat.out")
REAL_ANION = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "data", "aa_sp_an.out")

CATION_OPEN = [("O", 0.020000, 0.900000), ("H", 0.490000, 0.050000),
               ("H", 0.490000, 0.050000)]
ANION_OPEN = [("O", -0.620000, 0.850000), ("H", -0.190000, 0.075000),
              ("H", -0.190000, 0.075000)]


class MassSpectrumTests(unittest.TestCase):
    """The isotope pattern, which ORCA does not print and this program builds."""

    def test_water_from_the_real_output(self):
        section = analysis.section(analysis.MASS_SPEC, WATER_OUT)
        self.assertTrue(section.present)
        rows = {row[0]: row for row in section.rows}
        self.assertIn("M", rows)
        self.assertEqual(rows["M"][1], "18.010565")
        self.assertAlmostEqual(float(rows["M"][2]), 99.73, places=1)
        # Water's M+2 is 18O, about 0.2 per cent.
        self.assertAlmostEqual(float(rows["M+2"][2]), 0.205, places=2)

    def test_a_chlorine_pattern_has_an_m_plus_2_of_about_a_third(self):
        # The classic giveaway: 37Cl is 24.22 per cent of chlorine, so the M+2
        # peak of a monochloro compound is about a third of M.
        pattern = massspec.pattern({"C": 6, "H": 5, "Cl": 1})
        peaks = {peak.label: peak for peak in pattern.peaks}
        self.assertAlmostEqual(peaks["M+2"].relative / peaks["M"].relative,
                               0.33, delta=0.02)
        self.assertAlmostEqual(peaks["M"].abundance * 100, 71.0, delta=0.5)

    def test_a_bromine_pattern_has_two_peaks_of_about_equal_height(self):
        pattern = massspec.pattern({"C": 2, "H": 5, "Br": 1})
        peaks = {peak.label: peak for peak in pattern.peaks}
        self.assertAlmostEqual(peaks["M+2"].relative / peaks["M"].relative,
                               0.97, delta=0.05)

    def test_the_masses_are_exact_not_integers(self):
        pattern = massspec.pattern({"C": 2, "H": 6, "O": 1})
        self.assertAlmostEqual(pattern.monoisotopic, 46.041865, places=5)
        self.assertAlmostEqual(pattern.average, 46.069, places=3)
        peaks = {peak.label: peak for peak in pattern.peaks}
        # M+1 is one neutron heavier, 1.00335 u, not 1.000.
        self.assertAlmostEqual(peaks["M+1"].mass - peaks["M"].mass, 1.003355,
                               places=5)

    def test_an_unknown_element_is_refused_not_guessed(self):
        pattern = massspec.pattern({"C": 1, "Xx": 1})
        self.assertEqual(pattern.peaks, [])
        self.assertIn("No isotope data", pattern.note)

    def test_the_view_says_it_is_computed(self):
        section = analysis.section(analysis.MASS_SPEC, WATER_OUT)
        self.assertIn("ORCA prints no mass spectrum", section.note)
        self.assertIn("computed here", section.spectrum_payload.caption)

    def test_no_coordinates_means_no_view(self):
        section = analysis.section(analysis.MASS_SPEC, "nothing here")
        self.assertFalse(section.present)
        self.assertIn("CARTESIAN COORDINATES", section.missing)


class ConformerTests(unittest.TestCase):
    """The GOAT ensemble table, and the two sets of populations."""

    def test_the_ensemble_is_read(self):
        ensemble = orca_parser.parse_goat_ensemble(GOAT_OUT)
        self.assertIsNotNone(ensemble)
        self.assertEqual(len(ensemble.conformers), 6)
        self.assertAlmostEqual(ensemble.conformers[1].relative_kcal, 0.503)
        self.assertEqual(ensemble.conformers[4].degeneracy, 2)
        self.assertAlmostEqual(ensemble.temperature, 298.15)
        self.assertAlmostEqual(ensemble.sconf, 4.54)
        self.assertAlmostEqual(ensemble.gconf, -0.56)
        self.assertEqual(ensemble.ensemble_file, "HIS.finalensemble.xyz")

    def test_the_populations_sum_to_one_hundred(self):
        shares = analysis.boltzmann_populations([0.0, 0.503, 0.914, 1.159, 1.297],
                                                [1, 1, 1, 1, 2])
        self.assertAlmostEqual(sum(shares), 100.0, places=6)
        # A degenerate conformer weighs twice as much as one at the same energy.
        self.assertAlmostEqual(shares[4], 2.0 * shares[0] * 2.718281828 ** (
            -(1.297 - 0.0) / (1.98720425864083e-3 * 298.15)), places=4)

    def test_a_hotter_ensemble_is_flatter(self):
        cold = analysis.boltzmann_populations([0.0, 1.0], [1, 1], 100.0)
        warm = analysis.boltzmann_populations([0.0, 1.0], [1, 1], 1000.0)
        self.assertGreater(cold[0], warm[0])
        self.assertAlmostEqual(sum(warm), 100.0, places=6)

    def test_the_section_shows_orcas_share_and_ours(self):
        section = analysis.section(analysis.CONFORMERS, GOAT_OUT)
        self.assertTrue(section.present)
        self.assertEqual(len(section.rows), 6)
        self.assertEqual(section.rows[0][3], "37.96")     # ORCA's own
        self.assertAlmostEqual(float(section.rows[0][5]) +
                               float(section.rows[1][5]) +
                               float(section.rows[2][5]) +
                               float(section.rows[3][5]) +
                               float(section.rows[4][5]) +
                               float(section.rows[5][5]), 100.0, places=1)
        self.assertIn("Boltzmann", section.note)
        self.assertIn("finalensemble.xyz", section.note)

    def test_the_temperature_is_in_the_header(self):
        section = analysis.conformers(GOAT_OUT, temperature=350.0)
        self.assertIn("350 K", section.headers[-1])

    def test_the_temperature_box_recomputes_the_column(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import AnalysisDialog

        build_app([])
        QApplication.instance() or QApplication([])
        section = analysis.section(analysis.CONFORMERS, GOAT_OUT)
        dialog = AnalysisDialog(section, output_text=GOAT_OUT)
        self.assertIsNotNone(dialog.temperature_spin)
        self.assertAlmostEqual(dialog.temperature_spin.value(), 298.15)
        cold = float(dialog.tables[0].item(0, 5).text())
        dialog.temperature_spin.setValue(1000.0)
        warm = float(dialog.tables[0].item(0, 5).text())
        # Hotter means flatter: the lowest conformer holds less of the ensemble.
        self.assertLess(warm, cold)
        self.assertIn("1000 K", dialog.tables[0].horizontalHeaderItem(5).text())
        self.assertIn("1000 K", dialog.note_label.text())
        # And the plot that the button draws carries the new temperature too.
        self.assertIn("1000 K", dialog.spectrum_payload.caption)
        dialog.close()

    def test_no_goat_table_says_which_job_makes_one(self):
        section = analysis.section(analysis.CONFORMERS, WATER_OUT)
        self.assertFalse(section.present)
        self.assertIn("GOAT", section.missing)


class FukuiTests(unittest.TestCase):
    """The arithmetic, by hand, and the refusal when the atoms do not match."""

    def test_the_charges_are_read_from_the_last_table(self):
        charges = orca_parser.parse_mulliken_charges(WATER_OUT)
        self.assertEqual(len(charges), 3)
        self.assertEqual(charges[0].symbol, "O")
        self.assertAlmostEqual(charges[0].charge, -0.293606, places=6)

    def test_the_indices_follow_the_definition(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import FukuiDialog

        build_app([])
        QApplication.instance() or QApplication([])
        dialog = FukuiDialog(output_with_charges(NEUTRAL), None)
        dialog.cation_text = output_with_charges(CATION)
        dialog.anion_text = output_with_charges(ANION)
        dialog.cation_label = "cation.out"
        dialog.anion_label = "anion.out"
        dialog.update_table()
        # f- = q(N) - q(N-1): -0.293606 - (-0.143606) = -0.150000
        # f+ = q(N+1) - q(N): -0.433606 - (-0.293606) = -0.140000
        self.assertEqual(dialog.table.item(0, 5).text(), "-0.150000")
        self.assertEqual(dialog.table.item(0, 6).text(), "-0.140000")
        # f0 = (f+ + f-)/2: (-0.150000 + -0.140000)/2 = -0.145000
        self.assertEqual(dialog.table.columnCount(), 8)
        self.assertEqual(dialog.table.horizontalHeaderItem(7).text(), "f0")
        self.assertEqual(dialog.table.item(0, 7).text(), "-0.145000")
        # The largest f- is a hydrogen (0.075000, against -0.150000 on the
        # oxygen), so the hydrogens' cells are the marked ones. The window's
        # font is bold throughout, so the mark is a background colour.
        marked = dialog.table.item(1, 5).background().color().name()
        plain = dialog.table.item(0, 5).background().color().name()
        self.assertNotEqual(marked, plain)
        # Both hydrogens are tied at the top, so both are marked.
        self.assertEqual(dialog.table.item(2, 5).background().color().name(), marked)
        dialog.close()

    def test_three_different_molecules_are_refused(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import FukuiDialog

        build_app([])
        QApplication.instance() or QApplication([])
        dialog = FukuiDialog(output_with_charges(NEUTRAL), None)
        dialog.cation_text = output_with_charges([("O", -0.1), ("H", 0.1)])
        dialog.anion_text = output_with_charges(ANION)
        dialog.update_table()
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("same atoms", dialog.state_label.text())
        dialog.close()

    def test_without_charges_the_view_says_so(self):
        section = analysis.section(analysis.FUKUI, "nothing here")
        self.assertFalse(section.present)
        self.assertIn("MULLIKEN ATOMIC CHARGES", section.missing)


class OpenShellChargeTests(unittest.TestCase):
    """A doublet cation and a doublet anion print the spin-bearing table.

    ORCA heads it "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS" and puts the
    charge first and the spin population second on every row. Reading that
    table as if it were the closed-shell one is what refused both states.
    """

    def test_the_charge_column_is_read_and_the_spin_column_ignored(self):
        charges = orca_parser.parse_mulliken_charges(
            open_shell_output(CATION_OPEN))
        self.assertIsNotNone(charges)
        self.assertEqual([charge.symbol for charge in charges], ["O", "H", "H"])
        self.assertAlmostEqual(charges[0].charge, 0.020000, places=6)
        # 0.900000 is the spin population on the oxygen, not its charge.
        self.assertAlmostEqual(charges[1].charge, 0.490000, places=6)

    def test_the_closed_shell_table_still_reads(self):
        charges = orca_parser.parse_mulliken_charges(output_with_charges(NEUTRAL))
        self.assertAlmostEqual(charges[0].charge, -0.293606, places=6)

    def test_both_open_shell_pickers_are_accepted(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import FukuiDialog

        build_app([])
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        cation_path = os.path.join(folder.name, "water_cat.out")
        anion_path = os.path.join(folder.name, "water_an.out")
        for path, rows in ((cation_path, CATION_OPEN), (anion_path, ANION_OPEN)):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(open_shell_output(rows))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), None)
        self.assertTrue(dialog.load_state("cation", cation_path))
        self.assertTrue(dialog.load_state("anion", anion_path))
        self.assertNotIn("no Mulliken charges", dialog.state_label.text())
        dialog.update_table()
        # f- = q(N) - q(N-1): -0.293606 - 0.020000 = -0.313606
        # f+ = q(N+1) - q(N): -0.620000 - (-0.293606) = -0.326394
        self.assertEqual(dialog.table.rowCount(), 3)
        self.assertEqual(dialog.table.item(0, 5).text(), "-0.313606")
        self.assertEqual(dialog.table.item(0, 6).text(), "-0.326394")
        self.assertEqual(dialog.table.item(0, 7).text(), "-0.320000")
        dialog.close()

    def test_a_different_molecule_is_still_refused(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import FukuiDialog

        build_app([])
        QApplication.instance() or QApplication([])
        dialog = FukuiDialog(output_with_charges(NEUTRAL), None)
        dialog.cation_text = open_shell_output(CATION_OPEN[:2])
        dialog.anion_text = open_shell_output(ANION_OPEN)
        dialog.update_table()
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("same atoms", dialog.state_label.text())
        dialog.close()

    def test_the_reduced_orbital_table_is_not_mistaken_for_the_atomic_one(self):
        text = (open_shell_output(CATION_OPEN)
                + "-----------------------------------------------------\n"
                "MULLIKEN REDUCED ORBITAL CHARGES AND SPIN POPULATIONS\n"
                "-----------------------------------------------------\n"
                "CHARGE\n  0 O s       :     3.900000  s :     3.900000\n")
        charges = orca_parser.parse_mulliken_charges(text)
        self.assertEqual(len(charges), 3)
        self.assertAlmostEqual(charges[0].charge, 0.020000, places=6)


class RealOpenShellFukuiTests(unittest.TestCase):
    """His own three runs, through the window: the neutral, a doublet cation
    and a doublet anion, the last two printing the spin-population table."""

    def test_the_three_real_files_load_and_compute(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.analysis_view import FukuiDialog

        build_app([])
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        neutral_path = os.path.join(folder.name, "aa_sp.out")
        cation_path = os.path.join(folder.name, "aa_sp_cat.out")
        anion_path = os.path.join(folder.name, "aa_sp_an.out")
        for source, path in ((REAL_NEUTRAL, neutral_path),
                             (REAL_CATION, cation_path),
                             (REAL_ANION, anion_path)):
            with open(source, "rb") as handle, open(path, "wb") as copy:
                copy.write(handle.read())
        with open(neutral_path, encoding="utf-8", errors="replace") as handle:
            neutral_text = handle.read()
        dialog = FukuiDialog(neutral_text, neutral_path)
        self.assertTrue(dialog.load_state("cation", cation_path))
        self.assertTrue(dialog.load_state("anion", anion_path))
        self.assertNotIn("no Mulliken charges", dialog.state_label.text())
        dialog.update_table()
        self.assertEqual(dialog.table.rowCount(), 20)
        # f- = q(N) - q(N-1) on the nitrogen:
        # -0.482176 - (-0.362745) = -0.119431
        # f+ = q(N+1) - q(N): -0.407352 - (-0.482176) = 0.074824
        self.assertEqual(dialog.table.item(0, 1).text(), "N")
        self.assertEqual(dialog.table.item(0, 5).text(), "-0.119431")
        self.assertEqual(dialog.table.item(0, 6).text(), "0.074824")
        self.assertEqual(dialog.table.item(0, 7).text(), "-0.022304")
        dialog.close()


class FukuiButtonTests(unittest.TestCase):
    """The Calculate button: nothing computes until it is pressed, and three
    states that cannot give an answer are refused instead of shown as zeros."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, text):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def dialog(self, cation_name="cation.out", anion_name="anion.out",
               cation_text=None, anion_text=None):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("neutral.out", output_with_charges(NEUTRAL))
        cation_path = self.write(cation_name, cation_text or output_with_charges(CATION))
        anion_path = self.write(anion_name, anion_text or output_with_charges(ANION))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), neutral_path)
        dialog.cation_text = cation_text or output_with_charges(CATION)
        dialog.cation_label = os.path.basename(cation_path)
        dialog.cation_path = cation_path
        dialog.anion_text = anion_text or output_with_charges(ANION)
        dialog.anion_label = os.path.basename(anion_path)
        dialog.anion_path = anion_path
        dialog.calculate_button.setEnabled(True)
        return dialog

    def test_the_button_starts_disabled(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("neutral.out", output_with_charges(NEUTRAL))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), neutral_path)
        self.assertFalse(dialog.calculate_button.isEnabled())
        dialog.calculate()
        self.assertIn("Choose both", dialog.state_label.text())
        self.assertEqual(dialog.table.rowCount(), 0)
        dialog.close()

    def test_choosing_a_file_does_not_fill_the_table(self):
        dialog = self.dialog()
        # Both states are chosen, and nothing has been computed: the table is
        # empty until Calculate is pressed.
        self.assertEqual(dialog.table.rowCount(), 0)
        dialog.close()

    def test_the_button_fills_the_table_and_marks_the_ties(self):
        dialog = self.dialog()
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 3)
        self.assertEqual(dialog.table.item(0, 5).text(), "-0.150000")
        self.assertEqual(dialog.table.item(0, 7).text(), "-0.145000")
        self.assertIn("Calculated from three states", dialog.state_label.text())
        # The yellow tie marking is still there.
        marked = dialog.table.item(1, 5).background().color().name()
        plain = dialog.table.item(0, 5).background().color().name()
        self.assertNotEqual(marked, plain)
        dialog.close()

    def test_the_cation_and_the_anion_cannot_be_the_same_file(self):
        dialog = self.dialog(cation_name="same.out", anion_name="same.out")
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 0)
        text = dialog.state_label.text()
        self.assertIn("same file", text)
        self.assertIn("zero", text)
        dialog.close()

    def test_the_cation_cannot_be_the_neutral_run(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("neutral.out", output_with_charges(NEUTRAL))
        anion_path = self.write("anion.out", output_with_charges(ANION))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), neutral_path)
        dialog.cation_text = output_with_charges(NEUTRAL)
        dialog.cation_label = "neutral.out"
        dialog.cation_path = neutral_path
        dialog.anion_text = output_with_charges(ANION)
        dialog.anion_label = "anion.out"
        dialog.anion_path = anion_path
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("already open in the window", dialog.state_label.text())
        dialog.close()

    def test_two_files_with_the_same_charges_are_refused(self):
        # A different file that prints the same charges as the neutral run is
        # still the neutral state, and every index would be zero.
        same_charges = ("# a rerun of the neutral job\n"
                        + output_with_charges(NEUTRAL))
        dialog = self.dialog(cation_text=same_charges)
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("same Mulliken charges", dialog.state_label.text())
        dialog.close()


def output_with_state(rows, charge, multiplicity):
    """A small output that states its charge and multiplicity, as ORCA does."""
    return (output_with_charges(rows)
            + f" Total Charge           Charge          ....    {charge}\n"
              f" Multiplicity           Mult            ....    {multiplicity}\n")


class ChargeTests(unittest.TestCase):
    """The charge and multiplicity ORCA prints, and where it prints them."""

    def test_the_scf_settings_block_is_read(self):
        charge, multiplicity = orca_parser.parse_charge_multiplicity(WATER_OUT)
        self.assertEqual((charge, multiplicity), (0, 1))

    def test_the_last_block_wins(self):
        text = (" Total Charge           Charge          ....    0\n"
                " Multiplicity           Mult            ....    1\n"
                " Total Charge           Charge          ....    1\n"
                " Multiplicity           Mult            ....    2\n")
        self.assertEqual(orca_parser.parse_charge_multiplicity(text), (1, 2))

    def test_the_echoed_input_is_the_fallback(self):
        text = "|  8> * xyz -1 2\n|  9> O 0 0 0\n"
        self.assertEqual(orca_parser.parse_charge_multiplicity(text), (-1, 2))

    def test_a_file_that_states_neither_gives_nothing(self):
        self.assertIsNone(orca_parser.parse_charge_multiplicity("nothing here"))


class FukuiFolderTests(unittest.TestCase):
    """The other two states are found beside the neutral run, not guessed."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, text):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def dialog(self, neutral_charge=0, cation_charge=1, anion_charge=-1,
               cation_rows=None, anion_rows=None):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write(
            "aa_opt_freq.out",
            output_with_state(NEUTRAL, neutral_charge, 1 if neutral_charge == 0 else 2))
        if cation_charge is not None:
            self.write("aa_cation.out",
                       output_with_state(cation_rows or CATION, cation_charge, 2))
        if anion_charge is not None:
            self.write("aa_anion.out",
                       output_with_state(anion_rows or ANION, anion_charge, 2))
        return FukuiDialog(
            output_with_state(NEUTRAL, neutral_charge, 1 if neutral_charge == 0 else 2),
            neutral_path)

    def test_one_candidate_each_is_filled_in_automatically(self):
        dialog = self.dialog()
        self.assertTrue(dialog.cation_path.endswith("aa_cation.out"))
        self.assertTrue(dialog.anion_path.endswith("aa_anion.out"))
        self.assertIn("charge +1", dialog.state_label.text())
        self.assertIn("charge -1", dialog.state_label.text())
        self.assertIn("multiplicity 2", dialog.state_label.text())
        self.assertTrue(dialog.calculate_button.isEnabled())
        self.assertIn("Found both other states", dialog.scan_message.text())
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 3)
        dialog.close()

    def test_a_different_molecule_in_the_folder_is_not_a_candidate(self):
        # The +1 file holds another molecule, so it is not a cation for this
        # neutral run; only the anion is found, and it is not filled in on its
        # own because the pair is incomplete.
        other = [("O", -0.1), ("H", 0.05)]
        dialog = self.dialog(cation_rows=other)
        self.assertEqual(dialog.cation_path, "")
        self.assertEqual(dialog.anion_path, "")
        self.assertIn("1 anion candidate", dialog.scan_message.text())
        self.assertFalse(dialog.anion_box.isHidden())
        self.assertEqual(dialog.anion_box.count(), 1)
        dialog.close()

    def test_several_candidates_are_offered_rather_than_guessed(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("aa_opt_freq.out", output_with_state(NEUTRAL, 0, 1))
        self.write("a_cation.out", output_with_state(CATION, 1, 2))
        self.write("b_cation.out", output_with_state(CATION, 1, 2))
        self.write("aa_anion.out", output_with_state(ANION, -1, 2))
        dialog = FukuiDialog(output_with_state(NEUTRAL, 0, 1), neutral_path)
        self.assertEqual(dialog.cation_path, "")
        self.assertFalse(dialog.cation_box.isHidden())
        self.assertEqual(dialog.cation_box.count(), 2)
        self.assertIn("2 cation candidate", dialog.scan_message.text())
        # Choosing one from the list fills that state.
        dialog.choose_candidate("cation", 0)
        self.assertTrue(dialog.cation_path.endswith("a_cation.out"))
        dialog.close()

    def test_a_wrongly_charged_cation_is_refused_with_what_it_found(self):
        from orca_workbench.analysis_view import FukuiDialog

        # A file with charge 0 chosen by hand as the cation: the scan will not
        # offer it, but nothing stops it being picked, so Calculate must refuse.
        neutral_path = self.write("aa_opt_freq.out", output_with_state(NEUTRAL, 0, 1))
        wrong = self.write("not_a_cation.out", output_with_state(CATION, 0, 1))
        anion_path = self.write("anion.out", output_with_state(ANION, -1, 2))
        dialog = FukuiDialog(output_with_state(NEUTRAL, 0, 1), neutral_path)
        dialog.load_state("cation", wrong)
        dialog.load_state("anion", anion_path)
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("reads charge +0", dialog.state_label.text())
        dialog.close()

    def test_a_file_that_does_not_state_its_charge_is_not_refused(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("aa_opt_freq.out", output_with_charges(NEUTRAL))
        cation_path = self.write("cation.out", output_with_charges(CATION))
        anion_path = self.write("anion.out", output_with_charges(ANION))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), neutral_path)
        dialog.load_state("cation", cation_path)
        dialog.load_state("anion", anion_path)
        self.assertIn("charge not stated", dialog.state_label.text())
        dialog.calculate()
        self.assertEqual(dialog.table.rowCount(), 3)
        dialog.close()

    def test_nothing_found_leaves_the_pickers_by_hand(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral_path = self.write("aa_opt_freq.out", output_with_state(NEUTRAL, 0, 1))
        dialog = FukuiDialog(output_with_state(NEUTRAL, 0, 1), neutral_path)
        self.assertEqual(dialog.cation_path, "")
        self.assertEqual(dialog.anion_path, "")
        self.assertIn("chosen by hand", dialog.scan_message.text())
        self.assertFalse(dialog.calculate_button.isEnabled())
        dialog.close()


class MissingChargesTests(unittest.TestCase):
    """A file with no Mulliken table says why, from its own last lines."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        self.folder = tempfile.TemporaryDirectory()
        self.warnings = []

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, text):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def dialog(self):
        from orca_workbench.analysis_view import FukuiDialog

        neutral = self.write("aa_sp.out", output_with_charges(NEUTRAL))
        dialog = FukuiDialog(output_with_charges(NEUTRAL), neutral)
        return dialog

    def load_with_warning_capture(self, dialog, which, path):
        from orca_workbench import analysis_view

        original = analysis_view.QMessageBox.warning
        analysis_view.QMessageBox.warning = (
            lambda parent, title, text: self.warnings.append((title, text)))
        try:
            return dialog.load_state(which, path)
        finally:
            analysis_view.QMessageBox.warning = original

    def test_an_scf_failure_is_named(self):
        dialog = self.dialog()
        path = self.write("cat.out",
                          "some header\n"
                          "[ERROR] Error termination : SCF NOT CONVERGED\n"
                          "ORCA finished by error termination\n")
        self.assertFalse(self.load_with_warning_capture(dialog, "cation", path))
        self.assertTrue(self.warnings)
        text = self.warnings[-1][1]
        self.assertIn("no MULLIKEN ATOMIC CHARGES table", text)
        self.assertIn("SCF NOT CONVERGED", text)
        self.assertIn("SCF NOT CONVERGED", dialog.state_label.text())
        dialog.close()

    def test_a_normal_end_without_the_table_says_so(self):
        dialog = self.dialog()
        path = self.write("cat.out",
                          "some header\nORCA TERMINATED NORMALLY\n")
        self.assertFalse(self.load_with_warning_capture(dialog, "cation", path))
        text = self.warnings[-1][1]
        self.assertIn("terminated normally", text)
        self.assertIn("population analysis", text)
        dialog.close()

    def test_an_empty_file_says_it_is_empty(self):
        dialog = self.dialog()
        path = self.write("cat.out", "")
        self.assertFalse(self.load_with_warning_capture(dialog, "cation", path))
        self.assertIn("empty", self.warnings[-1][1])
        dialog.close()


class VibronicTests(unittest.TestCase):
    """ORCA writes the vibronic spectrum to a file; the view reads that file."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "water.spectrum")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("# energy (cm-1)  total  FC  HT\n")
            for step in range(21):
                energy = 30000 + step * 500
                total = 1.0 / (1.0 + abs(energy - 35000) / 500.0)
                handle.write(f"{energy:10.1f} {total:10.6f} {0.8 * total:10.6f} "
                             f"{0.2 * total:10.6f}\n")

    def tearDown(self):
        self.folder.cleanup()

    def test_the_file_is_read_as_columns(self):
        data = orca_parser.read_esd_spectrum(self.path)
        self.assertIsNotNone(data)
        self.assertEqual(len(data.columns), 4)
        self.assertEqual(len(data.columns[0]), 21)
        self.assertAlmostEqual(data.columns[0][0], 30000.0)
        self.assertIn("cm", data.unit)

    def test_the_output_names_the_file(self):
        text = ("The fluorescence spectrum was saved in\t\twater.spectrum\n")
        reference = orca_parser.parse_esd_spectrum_reference(text)
        self.assertEqual(reference, ("fluorescence", "water.spectrum"))

    def test_the_view_plots_that_file(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.analysis_view import AnalysisDialog
        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        text = ("The fluorescence spectrum was saved in\t\twater.spectrum\n")
        section = analysis.section(analysis.VIBRONIC, text)
        self.assertEqual(section.file_kind, "esd_spectrum")
        dialog = AnalysisDialog(section, output_path=os.path.join(
            self.folder.name, "water.out"), output_text=text)
        window = dialog.make_spectrum_file_window()
        self.assertIsNotNone(window)
        self.assertEqual(len(window.plot.xs), 21)
        self.assertFalse(window.fwhm_spin.isEnabled())
        self.assertEqual(window.plot.draw_sticks, False)
        window.close()
        dialog.close()

    def test_a_missing_file_says_so(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.analysis_view import AnalysisDialog
        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        text = "The absorption spectrum was saved in\t\tgone.spectrum\n"
        section = analysis.section(analysis.VIBRONIC, text)
        dialog = AnalysisDialog(section, output_path=os.path.join(
            self.folder.name, "gone.out"), output_text=text)
        self.assertIsNone(dialog.make_spectrum_file_window())
        self.assertIn("could not be read", dialog.spectrum_file_message.text())
        dialog.close()

    def test_without_an_esd_run_the_view_says_which_job(self):
        section = analysis.section(analysis.VIBRONIC, WATER_OUT)
        self.assertFalse(section.present)
        self.assertIn("ESD", section.missing)


class MassPlotTests(unittest.TestCase):
    """The mass spectrum and the populations are sticks, not broadened curves."""

    def test_the_mass_spectrum_plot_is_sticks_without_a_width(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.analysis_view import AnalysisDialog
        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        section = analysis.section(analysis.MASS_SPEC, WATER_OUT)
        dialog = AnalysisDialog(section, output_text=WATER_OUT)
        window = dialog.make_spectrum_window()
        self.assertIsNotNone(window)
        self.assertTrue(window.plot.draw_sticks)
        self.assertFalse(window.fwhm_spin.isEnabled())
        self.assertFalse(window.function_box.isEnabled())
        self.assertEqual(window.spectrum.title, "Mass spectrum (computed)")
        window.close()
        dialog.close()

    def test_the_conformer_plot_is_sticks(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.analysis_view import AnalysisDialog
        from orca_workbench.app import build_app

        build_app([])
        QApplication.instance() or QApplication([])
        section = analysis.section(analysis.CONFORMERS, GOAT_OUT)
        dialog = AnalysisDialog(section, output_text=GOAT_OUT)
        window = dialog.make_spectrum_window()
        self.assertIsNotNone(window)
        self.assertTrue(window.plot.draw_sticks)
        self.assertIn("Conformer", window.spectrum.x_label)
        window.close()
        dialog.close()


if __name__ == "__main__":
    unittest.main()
