"""The molfile and SD file reader, and loading one in the window."""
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

from orca_workbench import molfiles  # noqa: E402
from orca_workbench.geometry import GeometryError  # noqa: E402

WATER = """water
  Mrv 1221

  3  2  0  0  0  0            999 V2000
    0.0000    0.0000    0.1173 O   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000    0.7572   -0.4692 H   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000   -0.7572   -0.4692 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  1  3  1  0  0  0  0
M  END
"""

ACETATE = """acetate
  Mrv 1221

  4  3  0  0  0  0            999 V2000
   -0.7085    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    0.6394    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.3283    1.1688    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
    1.3283   -1.1688    0.0000 O   0  5  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  2  0  0  0  0
  2  4  1  0  0  0  0
M  CHG  1   4  -1
M  END
"""

BENZENE_V3000 = """benzene
  Mrv 1221

  0  0  0  0  0  0            999 V3000
M  V30 BEGIN CTAB
M  V30 COUNTS 6 6 0 0 0
M  V30 BEGIN ATOM
M  V30 1 C 1.2134 0.7006 0.0000 0
M  V30 2 C 1.2134 -0.7006 0.0000 0
M  V30 3 C 0.0000 -1.4012 0.0000 0
M  V30 4 C -1.2134 -0.7006 0.0000 0
M  V30 5 C -1.2134 0.7006 0.0000 0
M  V30 6 C 0.0000 1.4012 0.0000 0
M  V30 END ATOM
M  V30 BEGIN BOND
M  V30 1 4 1 2
M  V30 2 4 2 3
M  V30 3 4 3 4
M  V30 4 4 4 5
M  V30 5 4 5 6
M  V30 6 4 6 1
M  V30 END BOND
M  V30 END CTAB
M  END
"""

FLAT_BENZENE = """benzene 2D
  Mrv 1221

  6  6  0  0  0  0            999 V2000
    1.2134    0.7006    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2134   -0.7006    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000   -1.4012    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   -1.2134   -0.7006    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
   -1.2134    0.7006    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000    1.4012    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  4  0  0  0  0
  2  3  4  0  0  0  0
  3  4  4  0  0  0  0
  4  5  4  0  0  0  0
  5  6  4  0  0  0  0
  6  1  4  0  0  0  0
M  END
"""

THREE_RECORDS = "\n".join([
    WATER + "$$$$",
    BENZENE_V3000 + "$$$$",
    ACETATE + "$$$$",
]) + "\n"


class ReaderTests(unittest.TestCase):
    def test_a_v2000_molfile(self):
        records = molfiles.parse_molfile(WATER)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.title, "water")
        self.assertEqual(record.atom_count, 3)
        self.assertEqual(record.bonds, 2)
        self.assertEqual(record.version, "V2000")
        self.assertIsNone(record.charge)
        self.assertEqual([atom.symbol for atom in record.atoms], ["O", "H", "H"])
        self.assertAlmostEqual(record.atoms[1].y, 0.7572, places=4)
        self.assertFalse(record.flat)

    def test_the_charge_code_in_the_atom_block_is_read(self):
        record = molfiles.parse_molfile(ACETATE)[0]
        self.assertEqual(record.charge, -1)

    def test_an_m_chg_line_is_read(self):
        text = ACETATE.replace("M  CHG  1   4  -1", "M  CHG  2   3  -1   4  -1")
        record = molfiles.parse_molfile(text)[0]
        self.assertEqual(record.charge, -2)

    def test_a_v3000_molfile_with_aromatic_bonds(self):
        record = molfiles.parse_molfile(BENZENE_V3000)[0]
        self.assertEqual(record.version, "V3000")
        self.assertEqual(record.atom_count, 6)
        self.assertEqual(record.bonds, 6)
        self.assertAlmostEqual(record.atoms[0].x, 1.2134, places=4)

    def test_an_sd_file_holds_several_records(self):
        records = molfiles.parse_molfile(THREE_RECORDS)
        self.assertEqual(len(records), 3)
        self.assertEqual([record.title for record in records],
                         ["water", "benzene", "acetate"])
        self.assertEqual(records[2].charge, -1)

    def test_the_counts_line_is_checked(self):
        text = WATER.replace("  3  2  0  0  0  0", "  4  2  0  0  0  0")
        with self.assertRaises(GeometryError) as caught:
            molfiles.parse_molfile(text)
        self.assertIn("is not an atom line", str(caught.exception))
        self.assertIn("counts line", str(caught.exception))

    def test_a_bond_order_that_is_not_a_bond_order_is_reported(self):
        text = WATER.replace("  1  2  1  0  0  0  0", "  1  2  5  0  0  0  0")
        with self.assertRaises(GeometryError) as caught:
            molfiles.parse_molfile(text)
        self.assertIn("bond order of 5", str(caught.exception))

    def test_a_bond_to_an_atom_that_does_not_exist_is_reported(self):
        text = WATER.replace("  1  3  1  0  0  0  0", "  1  9  1  0  0  0  0")
        with self.assertRaises(GeometryError) as caught:
            molfiles.parse_molfile(text)
        self.assertIn("atom 9", str(caught.exception))

    def test_a_flat_drawing_is_flagged(self):
        record = molfiles.parse_molfile(FLAT_BENZENE)[0]
        self.assertTrue(record.flat)
        self.assertEqual(record.atom_count, 6)

    def test_the_description_names_the_molecule_and_its_size(self):
        record = molfiles.parse_molfile(ACETATE)[0]
        text = record.describe()
        self.assertIn("acetate", text)
        self.assertIn("4 atoms", text)
        self.assertIn("charge -1", text)

    def test_empty_text_is_refused(self):
        with self.assertRaises(GeometryError):
            molfiles.parse_molfile("   \n\n")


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

    def test_a_molfile_loads_into_the_table_with_its_charge(self):
        path = self.write("acetate.mol", ACETATE)
        self.assertTrue(self.window.load_geometry_file(path))
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 4)
        self.assertEqual([atom.symbol for atom in self.window.atoms],
                         ["C", "C", "O", "O"])
        self.assertEqual(self.window.charge_spin.value(), -1)
        log = self.window.log_view.toPlainText()
        self.assertIn("charge -1 taken from the file", log)
        self.assertIn("multiplicity box is", log)

    def test_a_flat_drawing_loads_and_says_it_is_a_drawing(self):
        path = self.write("benzene2d.mol", FLAT_BENZENE)
        self.assertTrue(self.window.load_geometry_file(path))
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 6)
        self.assertIn("flat drawing", self.window.banner.text())

    def test_an_sd_file_asks_which_molecule(self):
        from PySide6.QtWidgets import QInputDialog

        path = self.write("three.sdf", THREE_RECORDS)
        asked = {}

        def fake_get_item(parent, title, label, items, current, editable):
            asked["items"] = list(items)
            return items[1], True  # benzene

        original = QInputDialog.getItem
        QInputDialog.getItem = staticmethod(fake_get_item)
        try:
            self.assertTrue(self.window.load_geometry_file(path))
        finally:
            QInputDialog.getItem = original
        self.app.processEvents()
        self.assertEqual(len(asked["items"]), 3)
        self.assertIn("benzene", asked["items"][1])
        self.assertEqual(len(self.window.atoms), 6)
        self.assertIn("record 2 of 3", self.window.log_view.toPlainText())

    def test_cancelling_the_choice_loads_nothing(self):
        from PySide6.QtWidgets import QInputDialog

        path = self.write("three.sdf", THREE_RECORDS)
        original = QInputDialog.getItem
        QInputDialog.getItem = staticmethod(
            lambda parent, title, label, items, current, editable: (items[0], False)
        )
        try:
            self.assertFalse(self.window.load_geometry_file(path))
        finally:
            QInputDialog.getItem = original
        self.assertEqual(len(self.window.atoms), 0)

    def test_an_xyz_file_still_loads(self):
        path = self.write("water.xyz", "3\nwater\nO 0.0 0.0 0.1173\n"
                                      "H 0.0 0.7572 -0.4692\n"
                                      "H 0.0 -0.7572 -0.4692\n")
        self.assertTrue(self.window.load_geometry_file(path))
        self.assertEqual(len(self.window.atoms), 3)


if __name__ == "__main__":
    unittest.main()
