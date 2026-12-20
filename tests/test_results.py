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
        rows, geometry = results.job_rows("single_point", REAL)
        self.assertEqual(rows, [])
        self.assertEqual(geometry, "")

    def test_optimisation_reports_convergence_and_geometry(self):
        rows, geometry = results.job_rows("optimization", REAL)
        self.assertEqual(rows[0][0], "Optimisation")
        self.assertEqual(rows[0][1], "Converged")
        self.assertEqual(len(geometry.splitlines()), 3)
        self.assertTrue(geometry.startswith("O "))

    def test_frequency_reports_modes_and_thermochemistry(self):
        rows, geometry = results.job_rows("frequency", REAL)
        titles = [title for title, _ in rows]
        self.assertEqual(titles[0], "Frequencies")
        self.assertIn("Zero point energy", titles)
        self.assertIn("Final Gibbs free energy", titles)
        self.assertEqual(geometry, "")
        values = dict(rows)
        self.assertIn("3 mode(s) above zero", values["Frequencies"])
        self.assertEqual(values["Final Gibbs free energy"], "-76.31830629 Eh")

    def test_frequency_job_without_thermochemistry_says_not_reported(self):
        rows, _ = results.job_rows("frequency", "VIBRATIONAL FREQUENCIES\n     6:  100.00 cm**-1\n")
        values = dict(rows)
        self.assertIsNone(values["Final Gibbs free energy"])
        self.assertIsNone(values["Zero point energy"])

    def test_irc_and_scan_report_printed_geometries(self):
        rows, geometry = results.job_rows("irc", REAL)
        self.assertEqual(rows[0][0], "Geometries printed")
        self.assertIn("start:", geometry)
        self.assertIn("end:", geometry)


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
        rows, geometry = results.job_rows("optimization", self.run_stub("B3LYP def2-SVP Opt"))
        self.assertEqual(rows[0], ("Optimisation", "Converged"))
        self.assertEqual(len(geometry.splitlines()), 3)

    def test_stub_frequency(self):
        rows, _ = results.job_rows("frequency", self.run_stub("B3LYP def2-SVP Freq"))
        values = dict(rows)
        self.assertIn("3 mode(s) above zero", values["Frequencies"])
        self.assertEqual(values["Total enthalpy"], "-76.29686222 Eh")

    def test_stub_opt_freq_reports_both(self):
        rows, _ = results.job_rows(
            "opt_freq", self.run_stub("B3LYP def2-SVP Opt Freq")
        )
        titles = [title for title, _ in rows]
        self.assertEqual(titles[0], "Optimisation")
        self.assertIn("Frequencies", titles)


if __name__ == "__main__":
    unittest.main()
