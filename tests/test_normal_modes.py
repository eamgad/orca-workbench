"""A frequency run's mode vectors, and drawing them on the atoms.

ORCA prints the modes as a matrix of mass-weighted Cartesian displacements under
NORMAL MODES. The app read only the frequencies above it, so a saddle's
imaginary mode was a number in a table and nothing more. These tests cover the
block, the weighting, the drawing, and every way the block can be missing.
"""
from __future__ import annotations

import math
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

from PySide6.QtCore import QSettings  # noqa: E402

from orca_workbench import analysis  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.geometry import atomic_mass  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.runner import RunResult  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

WATER = os.path.join(HERE, "fixtures", "water_optfreq.out")
SADDLE = os.path.join(HERE, "fixtures", "water_ts_synthetic.out")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


def read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


class NormalModeBlockTests(unittest.TestCase):
    def test_a_real_output_gives_every_mode_of_every_atom(self):
        modes = orca_parser.parse_normal_modes(read(WATER))
        self.assertIsNotNone(modes)
        self.assertEqual(modes.atom_count, 3)
        self.assertEqual(sorted(modes.modes), list(range(9)))
        self.assertTrue(modes.complete(6))
        self.assertEqual(modes.displacement(0), ((0.0, 0.0, 0.0),) * 3)

    def test_a_real_mode_is_read_atom_by_atom_in_order(self):
        modes = orca_parser.parse_normal_modes(read(WATER))
        oxygen, first_h, second_h = modes.displacement(6)
        self.assertAlmostEqual(oxygen[2], -0.070218, places=6)
        self.assertAlmostEqual(first_h[1], 0.432446, places=6)
        self.assertAlmostEqual(first_h[2], 0.557248, places=6)
        self.assertAlmostEqual(second_h[1], -0.432446, places=6)

    def test_the_mass_weighting_is_undone_for_a_true_displacement(self):
        modes = orca_parser.parse_normal_modes(read(WATER))
        vectors, exact = orca_parser.cartesian_displacements(modes, 6, ["O", "H", "H"])
        self.assertTrue(exact)
        printed = modes.displacement(6)
        for index, symbol in enumerate(["O", "H", "H"]):
            mass = atomic_mass(symbol)
            for axis in range(3):
                self.assertAlmostEqual(vectors[index][axis],
                                       printed[index][axis] * math.sqrt(mass), places=9)

    def test_an_unknown_mass_leaves_the_vectors_as_printed(self):
        modes = orca_parser.parse_normal_modes(read(WATER))
        vectors, exact = orca_parser.cartesian_displacements(modes, 6, ["O", "H", "Xx"])
        self.assertFalse(exact)
        self.assertEqual(tuple(vectors), modes.displacement(6))

    def test_the_synthetic_saddle_has_its_imaginary_mode_where_orca_puts_it(self):
        text = read(SADDLE)
        frequencies = orca_parser.parse_frequencies(text)
        modes = orca_parser.parse_normal_modes(text)
        self.assertEqual(frequencies.imaginary, (-312.4,))
        self.assertEqual(frequencies.values[6], -312.4)
        self.assertAlmostEqual(modes.displacement(6)[0][2], -0.15, places=6)

    def test_an_output_without_the_block_says_so(self):
        text = read(WATER).split("NORMAL MODES")[0]
        self.assertIsNone(orca_parser.parse_normal_modes(text))

    def test_a_block_that_stops_early_keeps_only_the_modes_it_finished(self):
        text = read(SADDLE)
        block = text[text.index("NORMAL MODES"):]
        lines = block.splitlines()
        truncated = "\n".join(lines[:12])
        modes = orca_parser.parse_normal_modes(truncated)
        self.assertTrue(modes is None or not modes.modes)


class ModeDrawingTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(
            QSettings(os.path.join(self._tmp.name, "s.ini"), QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()
        target = os.path.join(self._tmp.name, "water.xyz")
        with open(WATER_XYZ, encoding="utf-8") as source:
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(source.read())
        self.assertTrue(self.window.load_xyz_file(target))

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def load_output(self, text: str) -> None:
        self.window._last_result = RunResult(
            executable="orca.exe", input_path="water.inp", exit_code=0,
            exit_status="normal exit", stopped_by_user=False,
            elapsed_seconds=1.0, output_text=text, log_path=None,
        )

    def test_the_imaginary_mode_is_drawn_and_called_the_saddles_mode(self):
        self.load_output(read(SADDLE))
        self.window.show_mode_displacements(6)
        arrows = self.window.structure.canvas.arrows
        self.assertEqual(len(arrows), 3)
        self.assertAlmostEqual(arrows[0][2],
                               -0.15 * math.sqrt(atomic_mass("O")), places=6)
        caption = self.window.structure.status_text()
        self.assertIn("imaginary", caption)
        self.assertIn("saddle's reaction coordinate", caption)
        self.assertIn("Cartesian displacements", caption)

    def test_a_real_mode_is_drawn_and_named_by_its_wavenumber(self):
        self.load_output(read(SADDLE))
        self.window.show_mode_displacements(7)
        self.assertIn("1583.12", self.window.structure.status_text())
        self.assertNotIn("imaginary", self.window.structure.status_text())
        self.assertEqual(len(self.window.structure.canvas.arrows), 3)

    def test_an_output_without_the_block_draws_nothing_and_says_why(self):
        self.load_output(read(WATER).split("NORMAL MODES")[0])
        self.window.show_mode_displacements(6)
        self.assertEqual(self.window.structure.canvas.arrows, [])
        self.assertIn("no NORMAL MODES block", self.window.structure.status_text())

    def test_a_mode_the_block_does_not_hold_draws_nothing_and_says_why(self):
        self.load_output(read(SADDLE))
        self.window.show_mode_displacements(42)
        self.assertEqual(self.window.structure.canvas.arrows, [])
        self.assertIn("does not hold mode 42", self.window.structure.status_text())

    def test_a_block_for_another_molecule_draws_nothing_and_says_why(self):
        self.load_output(read(SADDLE))
        self.window.atoms = self.window.atoms[:2]
        self.window.show_mode_displacements(6)
        self.assertEqual(self.window.structure.canvas.arrows, [])
        self.assertIn("3 atoms", self.window.structure.status_text())

    def test_a_new_geometry_clears_the_arrows(self):
        self.load_output(read(SADDLE))
        self.window.show_mode_displacements(6)
        self.assertTrue(self.window.structure.canvas.arrows)
        self.window.structure.set_geometry(self.window.atoms, (), "water.xyz")
        self.assertEqual(self.window.structure.canvas.arrows, [])
        self.assertNotIn("saddle", self.window.structure.status_text())


class ModeSelectionTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def test_picking_a_row_of_the_ir_table_names_that_mode(self):
        section = analysis.section(analysis.IR_RAMAN, read(SADDLE))
        dialog = AnalysisDialog(section)
        try:
            picked = []
            dialog.mode_chosen.connect(picked.append)
            table = dialog.tables[0]
            row = None
            for index in range(table.rowCount()):
                if table.item(index, 0).text() == "6":
                    row = index
                    break
            self.assertIsNotNone(row, "the table lists mode 6")
            table.selectRow(row)
            self.app.processEvents()
            self.assertEqual(picked, [6])
        finally:
            dialog.close()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
