"""The PDB reader: elements, alternate locations, models, bonds, waters.

The files here are written by the test itself, in the fixed columns the PDB
format defines, so every case is exact: one file with the element columns
filled, one without them, a two-model file, a file with CONECT and one
without, a file with waters, and a peptide whose residues have to reach the
stereochemistry page.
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

from orca_workbench import pdb  # noqa: E402
from orca_workbench.geometry import GeometryError  # noqa: E402


def atom_line(serial, name, residue="ALA", chain="A", number=1, x=0.0, y=0.0,
              z=0.0, element="", alt=" ", record="ATOM"):
    """One ATOM line in the format's own columns."""
    return (f"{record:<6}{serial:>5} {name:<4}{alt:1}{residue:>3} "
            f"{chain:1}{number:>4}    {x:>8.3f}{y:>8.3f}{z:>8.3f}"
            f"{1.0:>6.2f}{0.0:>6.2f}          {element:>2}")


def conect_line(serial, others):
    text = f"CONECT{serial:>5}"
    for other in others:
        text += f"{other:>5}"
    return text


ALANINE_WITH_ELEMENTS = "\n".join([
    "TITLE     L-alanine",
    atom_line(1, "N", x=1.0, y=0.0, z=0.0, element="N"),
    atom_line(2, "CA", x=0.0, y=0.0, z=0.0, element="C"),
    atom_line(3, "C", x=-1.0, y=1.0, z=0.0, element="C"),
    atom_line(4, "O", x=-2.0, y=1.0, z=0.0, element="O"),
    atom_line(5, "CB", x=0.5, y=-1.5, z=0.0, element="C"),
    "END",
])

ALANINE_WITHOUT_ELEMENTS = "\n".join([
    atom_line(1, "N", x=1.0, y=0.0, z=0.0),
    atom_line(2, "CA", x=0.0, y=0.0, z=0.0),
    atom_line(3, "C", x=-1.0, y=1.0, z=0.0),
    atom_line(4, "O", x=-2.0, y=1.0, z=0.0),
    atom_line(5, "CB", x=0.5, y=-1.5, z=0.0),
    "END",
])


class ElementTests(unittest.TestCase):
    def test_the_element_columns_are_used_when_filled(self):
        model = pdb.parse_pdb(ALANINE_WITH_ELEMENTS)[0]
        self.assertEqual([atom.symbol for atom in model.atoms],
                         ["N", "C", "C", "O", "C"])

    def test_the_atom_name_is_used_when_the_columns_are_empty(self):
        model = pdb.parse_pdb(ALANINE_WITHOUT_ELEMENTS)[0]
        self.assertEqual([atom.symbol for atom in model.atoms],
                         ["N", "C", "C", "O", "C"])
        # CA in an amino acid is a carbon alpha, never a calcium.
        self.assertEqual(model.labels[1].name, "CA")
        self.assertEqual(model.atoms[1].symbol, "C")

    def test_a_calcium_ion_outside_a_standard_residue_is_calcium(self):
        line = atom_line(1, "CA", residue="CA", record="HETATM", x=0.0)
        model = pdb.parse_pdb(line)[0]
        self.assertEqual(model.atoms[0].symbol, "Ca")

    def test_a_bad_element_in_the_columns_is_refused(self):
        line = atom_line(1, "C1", element="Xx")
        with self.assertRaises(GeometryError):
            pdb.parse_pdb(line)

    def test_a_line_without_coordinates_is_refused(self):
        line = atom_line(1, "C1", element="C")[:30] + "   bad   " + " " * 30
        with self.assertRaises(GeometryError):
            pdb.parse_pdb(line)


class AlternateLocationTests(unittest.TestCase):
    def test_only_the_a_conformer_is_kept_and_the_rest_are_named(self):
        text = "\n".join([
            atom_line(1, "CB", alt=" ", x=0.0, element="C"),
            atom_line(2, "CB", alt="A", x=0.1, element="C"),
            atom_line(3, "CB", alt="B", x=-0.1, element="C"),
            atom_line(4, "CG", alt="B", x=-0.2, element="C"),
        ])
        model = pdb.parse_pdb(text)[0]
        self.assertEqual(model.atom_count, 2)
        self.assertEqual(model.dropped_alt_locations, ("B",))
        self.assertTrue(any("B (2 atoms)" in note for note in model.notes))


class ModelTests(unittest.TestCase):
    def test_a_two_model_file_gives_two_models(self):
        text = "\n".join([
            "MODEL        1",
            atom_line(1, "CA", x=0.0, element="C"),
            "ENDMDL",
            "MODEL        2",
            atom_line(1, "CA", x=1.0, element="C"),
            atom_line(2, "CB", x=2.0, element="C"),
            "ENDMDL",
            "END",
        ])
        models = pdb.parse_pdb(text)
        self.assertEqual(len(models), 2)
        self.assertEqual(models[0].atom_count, 1)
        self.assertEqual(models[1].atom_count, 2)
        self.assertAlmostEqual(models[1].atoms[0].x, 1.0)
        self.assertIn("model 2", models[1].title)


class BondTests(unittest.TestCase):
    def test_conect_gives_the_bonds(self):
        text = ALANINE_WITH_ELEMENTS + "\n" + "\n".join([
            conect_line(1, [2]),
            conect_line(2, [1, 3, 5]),
            conect_line(3, [2, 4]),
            conect_line(4, [3]),
            conect_line(5, [2]),
        ])
        model = pdb.parse_pdb(text)[0]
        self.assertTrue(model.from_conect)
        self.assertEqual(len(model.bond_list), 4)
        self.assertIn((0, 1, 1), model.bond_list)

    def test_without_conect_the_bonds_are_said_to_be_perceived(self):
        model = pdb.parse_pdb(ALANINE_WITH_ELEMENTS)[0]
        self.assertFalse(model.from_conect)
        self.assertEqual(model.bond_list, ())
        self.assertTrue(any("perceived from the coordinates" in note
                            for note in model.notes))

    def test_conect_naming_another_model_is_not_used(self):
        text = "\n".join([
            "MODEL        1",
            atom_line(1, "CA", element="C"),
            "ENDMDL",
            "MODEL        2",
            atom_line(1, "CA", element="C"),
            "ENDMDL",
            conect_line(1, [9]),
        ])
        models = pdb.parse_pdb(text)
        self.assertEqual(models[0].bond_list, ())
        self.assertTrue(any("not used" in note for note in models[0].notes))


class WaterTests(unittest.TestCase):
    def setUp(self):
        self.text = "\n".join([
            atom_line(1, "CA", residue="ALA", x=0.0, element="C"),
            atom_line(2, "O", residue="HOH", number=2, x=3.0, element="O"),
            atom_line(3, "H1", residue="HOH", number=2, x=3.8, element="H"),
        ])

    def test_waters_and_hydrogens_are_kept_by_default(self):
        model = pdb.parse_pdb(self.text)[0]
        self.assertEqual(model.atom_count, 3)
        self.assertEqual(model.waters, 2)
        self.assertEqual([atom.symbol for atom in model.atoms], ["C", "O", "H"])

    def test_skipping_waters_is_a_choice_that_is_off_by_default(self):
        model = pdb.parse_pdb(self.text, skip_waters=True)[0]
        self.assertEqual(model.atom_count, 1)
        self.assertEqual(model.atoms[0].symbol, "C")
        self.assertTrue(any("water atoms were skipped" in note
                            for note in model.notes))


class ResidueLabelTests(unittest.TestCase):
    def test_the_label_keeps_the_chain_the_residue_and_the_atom_name(self):
        model = pdb.parse_pdb(ALANINE_WITH_ELEMENTS)[0]
        label = model.labels[1]
        self.assertEqual(label.name, "CA")
        self.assertEqual(label.residue, "ALA")
        self.assertEqual(label.number, "1")
        self.assertEqual(label.chain, "A")
        self.assertEqual(label.residue_text, "ALA 1 A")
        self.assertEqual(label.describe(), "CA of ALA 1 A")


class ReadFileTests(unittest.TestCase):
    def test_a_file_is_read_and_an_empty_one_is_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "alanine.pdb")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(ALANINE_WITH_ELEMENTS)
            self.assertEqual(len(pdb.read_pdb_file(path)[0].atoms), 5)
            empty = os.path.join(folder, "empty.pdb")
            with open(empty, "w", encoding="utf-8") as handle:
                handle.write("HEADER    nothing here\nEND\n")
            self.assertEqual(pdb.read_pdb_file(empty), [])

    def test_a_missing_file_names_itself(self):
        with self.assertRaises(GeometryError):
            pdb.read_pdb_file("/downloads/does-not-exist.pdb")


class PeptideStereoTests(unittest.TestCase):
    """The point of keeping the labels: the stereo page names the residue."""

    def peptide_text(self):
        from rdkit import Chem
        from rdkit.Chem import AllChem

        molecule = Chem.AddHs(Chem.MolFromSmiles(
            "C[C@H](N)C(=O)N[C@@H](C)C(=O)O"))
        params = AllChem.ETKDGv3()
        params.randomSeed = 0xC0FFEE
        self.assertEqual(AllChem.EmbedMolecule(molecule, params), 0)
        AllChem.MMFFOptimizeMolecule(molecule)
        conformer = molecule.GetConformer()
        lines = []
        for atom in molecule.GetAtoms():
            index = atom.GetIdx()
            point = conformer.GetAtomPosition(index)
            lines.append(atom_line(
                index + 1, atom.GetSymbol(), residue="ALA",
                number=1 if index < 5 else 2,
                x=point.x, y=point.y, z=point.z, element=atom.GetSymbol()))
        lines.append("END")
        return "\n".join(lines)

    def test_the_page_names_each_residue(self):
        from orca_workbench import stereo

        model = pdb.parse_pdb(self.peptide_text())[0]
        report = stereo.report(list(model.atoms), model.bond_list,
                               atom_labels=model.labels)
        alpha = report.alpha_centres
        self.assertEqual(len(alpha), 2)
        self.assertEqual(alpha[0].residue, "ALA 1 A")
        self.assertEqual(alpha[1].residue, "ALA 2 A")
        for centre in alpha:
            self.assertEqual(centre.ld_cip, "L")
            self.assertEqual(centre.ld_geometry, "L")

    def test_the_view_says_the_residue_in_the_summary(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench import stereo
        from orca_workbench.app import build_app
        from orca_workbench.stereo_view import StereoDialog

        build_app([])
        QApplication.instance() or QApplication([])
        model = pdb.parse_pdb(self.peptide_text())[0]
        dialog = StereoDialog(lambda: stereo.report(
            list(model.atoms), model.bond_list, atom_labels=model.labels))
        self.assertIn("of ALA 1 A", dialog.table.item(0, 2).text())
        self.assertIn("ALA 1 A", dialog.state_label.text())
        dialog.close()


if __name__ == "__main__":
    unittest.main()


class WindowLoadTests(unittest.TestCase):
    """File > Open has to reach the PDB reader and keep the labels."""

    def test_a_pdb_loads_into_the_window(self):
        import tempfile

        from PySide6.QtCore import QSettings

        from orca_workbench.app import build_app
        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        app = build_app([])
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(QSettings(os.path.join(folder, "settings.ini"),
                                          QSettings.IniFormat))
            window = MainWindow(settings)
            path = os.path.join(folder, "alanine.pdb")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(ALANINE_WITH_ELEMENTS + "\n" + conect_line(2, [1, 3, 5]))
            self.assertTrue(window.load_geometry_file(path))
            self.assertEqual(len(window.atoms), 5)
            self.assertEqual(len(window.atom_labels), 5)
            self.assertEqual(window.atom_labels[1].residue_text, "ALA 1 A")
            self.assertTrue(window.bonds)
            log = window.log_view.toPlainText()
            self.assertIn("PDB", log)
            self.assertIn("from CONECT", log)
            window.close()
            app.processEvents()

    def test_a_pdb_with_no_atoms_says_why(self):
        import tempfile

        from PySide6.QtCore import QSettings

        from orca_workbench.app import build_app
        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        app = build_app([])
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(QSettings(os.path.join(folder, "settings.ini"),
                                          QSettings.IniFormat))
            window = MainWindow(settings)
            window.show_problem = lambda text: setattr(window, "last_problem", text)
            path = os.path.join(folder, "empty.pdb")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("HEADER    nothing\nEND\n")
            self.assertFalse(window.load_geometry_file(path))
            self.assertIn("no readable atoms", window.last_problem)
            window.close()
            app.processEvents()
