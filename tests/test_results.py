"""The parsers and rows behind the summary panel, per job type."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench import results  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "water_optfreq.out")
STUB = os.path.join(HERE, "stub_orca.py")

# A real ORCA 5 output for water: B3LYP optimisation followed by a frequency
# calculation, taken from the published example output at
# https://vibyverse.com/vibe-viewer/docs/_downloads/6c48a42215d9b17e92d56031709e79a7/water.out
with open(FIXTURE, "r", encoding="utf-8", errors="replace") as handle:
    REAL = handle.read()


class OptimisationTests(unittest.TestCase):
    def test_real_output_converged(self):
        info = orca_parser.parse_optimization(REAL)
        self.assertTrue(info.converged)
        self.assertTrue(info.run_done)
        self.assertEqual(info.detail, "Converged")

    def test_not_converged(self):
        text = "The optimization has not yet converged - more geometry cycles are needed"
        info = orca_parser.parse_optimization(text)
        self.assertFalse(info.converged)
        self.assertEqual(info.detail, "Not converged")

    def test_single_point_reports_nothing(self):
        info = orca_parser.parse_optimization("no geometry section here")
        self.assertIsNone(info.converged)
        self.assertIn("not reported", info.detail)


class FrequencyTests(unittest.TestCase):
    def test_real_frequencies(self):
        frequencies = orca_parser.parse_frequencies(REAL)
        self.assertIsNotNone(frequencies)
        self.assertEqual(len(frequencies.values), 9)
        self.assertEqual(len(frequencies.real_modes), 3)
        self.assertEqual(frequencies.imaginary, ())
        self.assertAlmostEqual(min(frequencies.real_modes), 1637.67)
        self.assertAlmostEqual(max(frequencies.real_modes), 3881.99)

    def test_imaginary_mode_is_negative(self):
        text = (
            "VIBRATIONAL FREQUENCIES\n\n"
            "     0:       0.00 cm**-1\n"
            "     6:    -412.31 cm**-1\n"
            "     7:    1200.00 cm**-1\n"
            "------------\nNORMAL MODES\n"
        )
        frequencies = orca_parser.parse_frequencies(text)
        self.assertEqual(len(frequencies.imaginary), 1)
        self.assertAlmostEqual(frequencies.imaginary[0], -412.31)

    def test_no_frequency_block(self):
        self.assertIsNone(orca_parser.parse_frequencies("! SP\n"))


class ThermochemistryTests(unittest.TestCase):
    def test_real_values(self):
        thermo = orca_parser.parse_thermochemistry(REAL)
        self.assertTrue(thermo.any_value)
        self.assertAlmostEqual(thermo.electronic, -76.32184396)
        self.assertAlmostEqual(thermo.zpe, 0.02120222)
        self.assertAlmostEqual(thermo.thermal_correction, 0.00283530)
        self.assertAlmostEqual(thermo.enthalpy, -76.29686222)
        self.assertAlmostEqual(thermo.entropy, -0.02144406)
        self.assertAlmostEqual(thermo.gibbs, -76.31830629)

    def test_missing_values_stay_none(self):
        thermo = orca_parser.parse_thermochemistry("nothing thermochemical here")
        self.assertFalse(thermo.any_value)
        self.assertIsNone(thermo.gibbs)


class GeometryTests(unittest.TestCase):
    def test_all_blocks_in_order(self):
        blocks = orca_parser.parse_all_cartesian_coordinates(REAL)
        self.assertGreater(len(blocks), 2)
        self.assertEqual(len(blocks[0]), 3)
        self.assertEqual(blocks[0][0].symbol, "O")


class JobRowTests(unittest.TestCase):
    def test_single_point_has_no_job_rows(self):
        rows, geometry, _ = results.job_rows("single_point", REAL)
        self.assertEqual(rows, [])
        self.assertEqual(geometry, "")

    def test_optimisation_reports_convergence_and_geometry(self):
        rows, geometry, _ = results.job_rows("optimization", REAL)
        self.assertEqual(rows[0][0], "Optimisation")
        self.assertEqual(rows[0][1], "Converged")
        self.assertEqual(len(geometry.splitlines()), 3)
        self.assertTrue(geometry.startswith("O "))

    def test_frequency_reports_modes_and_thermochemistry(self):
        rows, geometry, _ = results.job_rows("frequency", REAL)
        titles = [title for title, _ in rows]
        self.assertEqual(titles[0], "Frequencies")
        self.assertIn("Zero point energy", titles)
        self.assertIn("Final Gibbs free energy", titles)
        self.assertEqual(geometry, "")
        values = dict(rows)
        self.assertIn("3 mode(s)", values["Frequencies"])
        self.assertEqual(values["Final Gibbs free energy"], "-76.31830629 Eh")

    def test_frequency_job_without_thermochemistry_says_not_reported(self):
        rows, _, _ = results.job_rows("frequency", "VIBRATIONAL FREQUENCIES\n     6:  100.00 cm**-1\n")
        values = dict(rows)
        self.assertIsNone(values["Final Gibbs free energy"])
        self.assertIsNone(values["Zero point energy"])

    def test_irc_and_scan_report_printed_geometries(self):
        rows, geometry, _ = results.job_rows("irc", REAL)
        self.assertEqual(rows[0][0], "Geometries printed")
        self.assertIn("start:", geometry)
        self.assertIn("end:", geometry)


NMR_FIXTURE = os.path.join(HERE, "fixtures", "formaldehyde_nmr.out")
with open(NMR_FIXTURE, "r", encoding="utf-8", errors="replace") as handle:
    REAL_NMR = handle.read()

# The absorption table as ORCA prints it, from the ORCA 7.0 manual, "Excited
# States via RPA, CIS, TD-DFT and SF-TDA":
# https://www.faccts.de/docs/orca/7.0/manual/contents/spectroscopyproperties/tddft.html
TDDFT_EXAMPLE = """-----------------------------------------------------------------------------
ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
-----------------------------------------------------------------------------
State   Energy    Wavelength   fosc         T2          TX        TY        TZ
        (cm-1)      (nm)                  (au**2)      (au)      (au)      (au)
-----------------------------------------------------------------------------
   0   16964.7    589.5   0.000083715     0.00162    0.02872   -0.02828   -0.00022
   1   19477.4    513.4   0.001269789     0.02146   -0.09723   -0.10958    0.00035
   2   25753.4    388.3   1.245683315    15.92387    2.92682   -2.71234   -0.02807
   3   26309.7    380.1   1.402883697    17.55424    2.84893    3.07209   -0.01073
"""

# ORCA's CD spectrum table, which it prints beside the absorption table. The
# first row is the one the ORCA 6.0 manual prints for its MR-CI example; the
# second is written in the same column layout, so the parser is tested on a
# layer that is not symmetry-forbidden:
# https://www.faccts.de/docs/orca/6.0/manual/contents/typical/mrci.html
CD_EXAMPLE = """-----------------------------------------------------------------------------
                     CD SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
-----------------------------------------------------------------------------
Transition      Energy     Energy  Wavelength    R        MX       MY       MZ
                  (eV)      (cm-1)      (nm)  (1e40*cgs)  (au)     (au)     (au)
-----------------------------------------------------------------------------
0-1A1 -> 0-1A2  4.040866  32591.8   306.8   -0.00000  -0.00000 -0.00000  0.59348
0-1A1 -> 1-1B2  5.123456  41325.0   242.0   12.34567   0.10000  0.20000 -0.30000
-----------------------------------------------------------------------------
"""

# The end of an ESD(FLUOR) run, from the ORCA 6.0 manual, "Rates and Examples":
# https://www.faccts.de/docs/orca/6.0/manual/contents/typical/esd.html
ESD_EXAMPLE = """Calculating correlation function: ...done
Last element of the correlation function: 0.000000,-0.000000
Computing the Fourier Transform: ...done
The calculated fluorescence rate constant is 1.688355e+06 s-1*
with 0.00% from FC and 100.00% from HT
*The rate is multiplied by the square of the refractive index
The fluorescence spectrum was saved in water.spectrum
"""


class NmrTests(unittest.TestCase):
    def test_real_formaldehyde_output(self):
        shieldings = orca_parser.parse_nmr_shieldings(REAL_NMR)
        self.assertIsNotNone(shieldings)
        self.assertEqual(len(shieldings), 3)
        first = shieldings[0]
        self.assertEqual((first.index, first.element), (0, "C"))
        self.assertAlmostEqual(first.isotropic, 6.464)
        self.assertAlmostEqual(first.anisotropy, 153.283)
        self.assertEqual([row.element for row in shieldings], ["C", "H", "H"])

    def test_no_nmr_block(self):
        self.assertIsNone(orca_parser.parse_nmr_shieldings("! SP\n"))

    def test_job_rows_for_nmr(self):
        rows, block, label = results.job_rows("nmr", REAL_NMR)
        values = dict(rows)
        self.assertEqual(values["Shieldings"], "3 nuclei")
        self.assertEqual(values["Isotropic range"], "6.464 to 21.895 ppm")
        self.assertEqual(label, "Shieldings")
        self.assertIn("C0", block)


class LogpTests(unittest.TestCase):
    """logP from the two Gibbs energies, with the arithmetic checked by hand."""

    def test_a_molecule_that_prefers_octanol_has_a_positive_logp(self):
        result = results.logp_from_gibbs(-400.10000000, -400.09800000)
        # dG = -0.002 Eh = -1.2550 kcal/mol, so logP = +0.92
        self.assertAlmostEqual(result.delta_eh, -0.002, places=9)
        self.assertAlmostEqual(result.delta_kcal, -1.255019, places=5)
        self.assertAlmostEqual(result.logp, 0.919899, places=5)

    def test_a_molecule_that_prefers_water_has_a_negative_logp(self):
        result = results.logp_from_gibbs(-400.09800000, -400.10000000)
        self.assertAlmostEqual(result.logp, -0.919899, places=5)

    def test_the_constants_are_the_ones_on_screen(self):
        self.assertEqual(results.LOGP_KCAL_PER_EH, 627.5095)
        self.assertEqual(results.LOGP_2_303_RT, 1.3643)
        self.assertEqual(results.LOGP_TEMPERATURE_K, 298.15)

    def test_a_missing_gibbs_is_not_reported_and_says_why(self):
        result = results.logp_from_gibbs(-400.1, None)
        self.assertIsNone(result.logp)
        self.assertIn("water run", result.reason)

    def test_the_rows_show_both_energies_the_gap_and_the_arithmetic(self):
        octanol = "Final Gibbs free energy         ...    -400.10000000 Eh\n"
        water = "Final Gibbs free energy         ...    -400.09800000 Eh\n"
        rows, block, label = results.logp_rows(octanol, water, "B3LYP", "def2-SVP")
        values = dict(rows)
        self.assertEqual(values["Gibbs energy, 1-octanol"], "-400.10000000 Eh")
        self.assertEqual(values["Gibbs energy, water"], "-400.09800000 Eh")
        self.assertIn("-0.00200000 Eh", values["Transfer dG (octanol - water)"])
        self.assertIn("-1.2550 kcal/mol", values["Transfer dG (octanol - water)"])
        self.assertEqual(values["logP (computed estimate)"], "+0.92")
        self.assertIn("not a measured", values["What it rests on"])
        self.assertIn("627.5095", block)
        self.assertIn("1.3643", block)
        self.assertIn("298.15", block)


class LogpReportTests(unittest.TestCase):
    """The plain-text result that goes beside the two .out files."""

    def text(self, **kwargs):
        return results.logp_report_text(
            -400.10000000, -400.09800000,
            "mol_logp_1-octanol.out", "mol_logp_water.out",
            "mol_logp_1-octanol.inp", "mol_logp_water.inp",
            method="B3LYP", basis="def2-SVP", molecule="mol.xyz", atoms=13,
            written="2026-12-24 16:20", version="1.8.19", **kwargs
        )

    def test_it_carries_everything_the_number_rests_on(self):
        text = self.text()
        for wanted in (
            "computed estimate from SMD solvation, not a measured",
            "mol.xyz (13 atoms)",
            "B3LYP def2-SVP Opt NumFreq D4",
            "SMD (CPCM), 1-octanol and water",
            "298.15 K",
            "1.3643 kcal/mol",
            "627.5095",
            "-400.10000000 Eh",
            "-400.09800000 Eh",
            "mol_logp_1-octanol.out",
            "mol_logp_water.out",
            "-0.00200000 Eh",
            "-1.2550 kcal/mol",
            "+0.92",
            "mol_logp_1-octanol.inp",
            "mol_logp_water.inp",
            "Written 2026-12-24 16:20 by ORCA Workbench 1.8.19.",
        ):
            self.assertIn(wanted, text)

    def test_it_is_plain_ascii_so_it_pastes_anywhere(self):
        self.assertTrue(self.text().isascii())


class TddftTests(unittest.TestCase):
    def test_manual_absorption_table(self):
        states = orca_parser.parse_tddft_states(TDDFT_EXAMPLE)
        self.assertIsNotNone(states)
        self.assertEqual(len(states), 4)
        self.assertEqual(states[2].state, 2)
        self.assertAlmostEqual(states[2].energy_cm, 25753.4)
        self.assertAlmostEqual(states[2].wavelength_nm, 388.3)
        self.assertAlmostEqual(states[2].fosc, 1.245683315)

    def test_no_absorption_table(self):
        self.assertIsNone(orca_parser.parse_tddft_states("! SP\n"))

    # An S1 optimisation prints a table at every geometry it tries. One of his
    # printed a first row of zeros, and the chain record then said "lowest
    # excitation 0.0 cm**-1 (0.1 nm)" for a state 5.36 eV above the ground
    # state. A transition is a positive energy, and its units agree.
    ZERO_ROW = TDDFT_EXAMPLE.replace(
        "   0   16964.7    589.5   0.000083715",
        "   0       0.0      0.1   0.000000000",
    )
    ONLY_ZEROS = ("ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS\n"
                  "-----------------------------------------------------------\n"
                  "   0       0.0      0.1   0.000000000\n")

    def test_a_zero_energy_row_is_not_a_transition(self):
        states = orca_parser.parse_tddft_states(self.ZERO_ROW)
        self.assertEqual([round(state.energy_cm) for state in states],
                         [19477, 25753, 26310])

    def test_a_table_of_nothing_but_zeros_is_no_table(self):
        self.assertIsNone(orca_parser.parse_tddft_states(self.ONLY_ZEROS))

    def test_cd_table_is_read(self):
        rows = orca_parser.parse_cd_spectrum(CD_EXAMPLE)
        self.assertIsNotNone(rows)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1].transition, "0-1A1 -> 1-1B2")
        self.assertAlmostEqual(rows[1].energy_ev, 5.123456)
        self.assertAlmostEqual(rows[1].energy_cm, 41325.0)
        self.assertAlmostEqual(rows[1].wavelength_nm, 242.0)
        self.assertAlmostEqual(rows[1].rotatory, 12.34567)

    def test_no_cd_table(self):
        self.assertIsNone(orca_parser.parse_cd_spectrum(TDDFT_EXAMPLE))

    def test_tddft_without_a_cd_table_says_not_reported(self):
        rows, _, _ = results.job_rows("tddft_absorption", TDDFT_EXAMPLE)
        self.assertIsNone(dict(rows)["Rotatory strengths"])

    def test_tddft_with_a_cd_table_reports_the_rotatory_strengths(self):
        # R is the number an ECD run is read for, so a TD-DFT job keeps it
        # whenever ORCA printed the table, whether or not a CD keyword was set.
        rows, _block, label = results.job_rows(
            "tddft_absorption", TDDFT_EXAMPLE + CD_EXAMPLE
        )
        values = dict(rows)
        self.assertEqual(values["Rotatory strengths"], "2 in the CD spectrum")
        self.assertIn("12.34567", values["Largest |R|"])
        self.assertIn("242.0 nm", values["Largest |R|"])
        self.assertIn("CD spectrum", label)

    def test_an_esd_job_shows_no_rotatory_strengths(self):
        # ORCA prints a CD table in its ESD runs too, and an ESD spectrum is
        # not a CD spectrum: R is left out there.
        rows, _block, label = results.job_rows(
            "esd_absorption", ESD_EXAMPLE + TDDFT_EXAMPLE + CD_EXAMPLE
        )
        titles = [title for title, _ in rows]
        self.assertFalse([title for title in titles if "Rotatory" in title
                          or "|R|" in title], titles)
        self.assertNotIn("CD spectrum", label)

    def test_a_cd_row_lands_on_the_state_it_belongs_to(self):
        # The two tables print the same transitions, so a row at the same
        # wavelength carries its R into the listing of that state.
        cd = CD_EXAMPLE.replace("306.8", "589.5").replace("242.0", "388.3")
        rows, block, _ = results.job_rows("tddft_absorption", TDDFT_EXAMPLE + cd)
        self.assertIn("589.5 nm  f = 0.000084  R = -0.00000", block)
        self.assertIn("388.3 nm  f = 1.245683  R = 12.34567", block)

    def test_job_rows_for_tddft(self):
        rows, block, label = results.job_rows("tddft_absorption", TDDFT_EXAMPLE)
        values = dict(rows)
        self.assertEqual(values["Excited states"], "4 in the absorption table")
        self.assertIn("state 3", values["Strongest transition"])
        self.assertIn("1.402884", values["Strongest transition"])
        self.assertEqual(label, "Absorption table")
        self.assertEqual(len(block.splitlines()), 4)


class ChainStepSummaryTests(unittest.TestCase):
    """The one line each chain step contributes to the record."""

    def test_an_impossible_excitation_is_left_out_of_the_line(self):
        # Better no number than a number that cannot be true.
        text = "FINAL SINGLE POINT ENERGY      -231.733757\n" + TddftTests.ONLY_ZEROS
        line = results._step_summary("s1", text) or ""
        self.assertIn("E = -231.73375700 Eh", line)
        self.assertNotIn("excitation", line)

    def test_a_real_excitation_is_reported_in_three_units(self):
        text = "FINAL SINGLE POINT ENERGY      -231.733757\n" + TDDFT_EXAMPLE
        line = results._step_summary("s1", text) or ""
        self.assertIn("lowest excitation 2.1034 eV, 16964.7 cm**-1, 589.5 nm", line)

    def test_an_optimisation_step_that_is_not_excited_reports_no_excitation(self):
        text = "FINAL SINGLE POINT ENERGY      -231.930719\n" + TDDFT_EXAMPLE
        self.assertNotIn("excitation", results._step_summary("s0", text) or "")


class EsdTests(unittest.TestCase):
    def test_manual_fluorescence_example(self):
        esd = orca_parser.parse_esd(ESD_EXAMPLE)
        self.assertEqual(esd.kind, "fluorescence")
        self.assertAlmostEqual(esd.rate, 1.688355e06)
        self.assertAlmostEqual(esd.fc_percent, 0.0)
        self.assertAlmostEqual(esd.ht_percent, 100.0)
        self.assertIn("water.spectrum", esd.spectrum)

    def test_nothing_reported(self):
        esd = orca_parser.parse_esd("no ESD output here")
        self.assertIsNone(esd.rate)
        self.assertIsNone(esd.kind)

    def test_job_rows_show_the_rate(self):
        rows, _, _ = results.job_rows("esd_fluorescence", ESD_EXAMPLE)
        values = dict(rows)
        self.assertIn("rate constant", " ".join(values).lower())
        self.assertEqual(values["FC / HT share"], "0.00% FC, 100.00% HT")


# The Raman table as the ORCA 7.0 manual prints it, 5.19.4 Raman Spectra:
# https://www.faccts.de/docs/orca/7.0/manual/contents/spectroscopyproperties/vibrations.html
RAMAN_EXAMPLE = """ --------------
RAMAN SPECTRUM
--------------
 Mode   freq (cm**-1)   Activity   Depolarization
--------------------------------------------------------------------
  6:      1278.48      0.007372     0.750000
  7:      1397.34      3.043255     0.750000
  8:      1767.09     16.391016     0.707257
  9:      2099.22      6.705945     0.075596
"""


class RamanTests(unittest.TestCase):
    def test_manual_table(self):
        modes = orca_parser.parse_raman_spectrum(RAMAN_EXAMPLE)
        self.assertIsNotNone(modes)
        self.assertEqual(len(modes), 4)
        self.assertEqual(modes[2].mode, 8)
        self.assertAlmostEqual(modes[2].frequency, 1767.09)
        self.assertAlmostEqual(modes[2].activity, 16.391016)
        self.assertAlmostEqual(modes[2].depolarization, 0.707257)

    def test_no_raman_block(self):
        self.assertIsNone(orca_parser.parse_raman_spectrum("! Freq\n"))

    def test_job_rows(self):
        rows, block, label = results.job_rows("numfreq_raman", RAMAN_EXAMPLE)
        values = dict(rows)
        self.assertEqual(values["Raman modes"], "4")
        self.assertIn("mode 8", values["Strongest Raman line"])
        self.assertEqual(label, "Raman spectrum")
        self.assertEqual(len(block.splitlines()), 4)


class StubTests(unittest.TestCase):
    """The stand-in ORCA prints what these parsers read."""

    def run_stub(self, keywords: str) -> str:
        folder = tempfile.mkdtemp(prefix="stub-results-")
        path = os.path.join(folder, "water.inp")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                f"! {keywords}\n\n* xyz 0 1\n"
                "O 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n*\n"
            )
        env = dict(os.environ, STUB_ORCA_DELAY="0")
        return subprocess.run(
            [sys.executable, STUB, path], capture_output=True, text=True, env=env
        ).stdout

    def test_stub_optimisation(self):
        rows, geometry, _ = results.job_rows("optimization", self.run_stub("B3LYP def2-SVP Opt"))
        self.assertEqual(rows[0], ("Optimisation", "Converged"))
        self.assertEqual(len(geometry.splitlines()), 3)

    def test_stub_frequency(self):
        rows, _, _ = results.job_rows("frequency", self.run_stub("B3LYP def2-SVP Freq"))
        values = dict(rows)
        self.assertIn("3 mode(s)", values["Frequencies"])
        self.assertEqual(values["Total enthalpy"], "-76.29686222 Eh")

    def test_stub_raman(self):
        rows, block, label = results.job_rows(
            "numfreq_raman", self.run_stub("B3LYP def2-SVP NumFreq Raman")
        )
        self.assertEqual(dict(rows)["Raman modes"], "6")
        self.assertEqual(label, "Raman spectrum")

    def test_stub_esd_shows_the_rate(self):
        rows, _, _ = results.job_rows(
            "esd_fluorescence", self.run_stub("B3LYP def2-SVP ESD(FLUOR)")
        )
        values = dict(rows)
        self.assertIn("rate constant", " ".join(values).lower())
        # Without the spectrum file read, the split is not in the log and the
        # row says so rather than inventing a number.
        self.assertIsNone(values["FC / HT share"])

    def test_stub_nmr(self):
        rows, block, label = results.job_rows("nmr", self.run_stub("B3LYP def2-SVP NMR"))
        values = dict(rows)
        self.assertEqual(values["Shieldings"], "3 nuclei")
        self.assertEqual(label, "Shieldings")
        self.assertEqual(len(block.splitlines()), 3)

    def test_stub_tddft(self):
        rows, _, label = results.job_rows(
            "tddft_absorption", self.run_stub("B3LYP def2-SVP TightSCF")
        )
        self.assertEqual(dict(rows)["Excited states"], None)
        rows, block, label = results.job_rows(
            "tddft_absorption", self.run_stub("B3LYP def2-SVP TDDFT NROOTS 8")
        )
        self.assertEqual(dict(rows)["Excited states"], "8 in the absorption table")
        self.assertEqual(label, "Absorption table")

    def test_stub_opt_freq_reports_both(self):
        rows, _, _ = results.job_rows(
            "opt_freq", self.run_stub("B3LYP def2-SVP Opt Freq")
        )
        titles = [title for title, _ in rows]
        self.assertEqual(titles[0], "Optimisation")
        self.assertIn("Frequencies", titles)


if __name__ == "__main__":
    unittest.main()


class EsdSpectrumFileTests(unittest.TestCase):
    """The FC/HT shares and the band maximum come from ORCA's own file."""

    def make(self, unit: str = "cm**-1"):
        columns = [[10800.0, 42000.0, 42204.2, 43000.0, 173000.0],
                   [0.0, 0.5e-3, 1.0e-3, 0.5e-3, 0.0],
                   [0.0, 0.31e-3, 0.62e-3, 0.31e-3, 0.0],
                   [0.0, 0.19e-3, 0.38e-3, 0.19e-3, 0.0]]
        return orca_parser.EsdSpectrum(
            path="/tmp/benzene.spectrum",
            header=("Energy(cm-1)", "TotalSpectrum", "IntensityFC", "IntensityHT"),
            unit=unit, columns=columns,
            labels=("Energy(cm-1)", "TotalSpectrum", "IntensityFC", "IntensityHT"),
        )

    def test_the_shares_are_of_the_total_intensity(self):
        parts = results._esd_spectrum_parts(self.make())
        self.assertAlmostEqual(parts["shares"][0], 62.0, places=6)
        self.assertAlmostEqual(parts["shares"][1], 38.0, places=6)

    def test_the_band_maximum_is_the_largest_total(self):
        parts = results._esd_spectrum_parts(self.make())
        self.assertAlmostEqual(parts["cm"], 42204.2)
        self.assertAlmostEqual(parts["nm"], 1.0e7 / 42204.2, places=6)
        self.assertAlmostEqual(parts["ev"], 42204.2 / orca_parser.CM_PER_EV, places=6)
        self.assertEqual(parts["name"], "benzene.spectrum")

    def test_a_file_in_nanometres_is_turned_round(self):
        data = self.make("nm")
        data.columns[0] = [1.0e7 / value if value else 0.0 for value in data.columns[0]]
        parts = results._esd_spectrum_parts(data)
        self.assertAlmostEqual(parts["cm"], 42204.2, places=3)

    def test_columns_without_a_header_are_taken_in_order(self):
        data = self.make()
        data.labels = ("column 1", "column 2", "column 3", "column 4")
        parts = results._esd_spectrum_parts(data)
        self.assertAlmostEqual(parts["shares"][0], 62.0, places=6)
