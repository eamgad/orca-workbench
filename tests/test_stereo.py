"""Stereochemistry: L or D two ways, and the cases where they differ.

The geometries here are built from SMILES with RDKit's ETKDG at a fixed seed,
so every run gets the same conformer and the assertions are about the method,
not about one embedding. The molecules are the ones that make the point:
L- and D-alanine, L-cysteine (where CIP says R and the answer is still L),
glycine (no stereocentre), a dipeptide (two residues, two rows), a geometry
with its hydrogens stripped, a mirror image, and a molecule with no amino acid
at all.
"""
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

from orca_workbench import stereo  # noqa: E402
from orca_workbench.geometry import Atom  # noqa: E402

SEED = 0xC0FFEE


def atoms_from(smiles: str, mirror: bool = False, keep_hydrogens: bool = True):
    """A real 3D geometry for a SMILES, as the atoms the window would hold."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    molecule = Chem.AddHs(Chem.MolFromSmiles(smiles))
    params = AllChem.ETKDGv3()
    params.randomSeed = SEED
    if AllChem.EmbedMolecule(molecule, params) != 0:
        raise AssertionError(f"could not embed {smiles}")
    AllChem.MMFFOptimizeMolecule(molecule)
    conformer = molecule.GetConformer()
    atoms = []
    for atom in molecule.GetAtoms():
        if not keep_hydrogens and atom.GetSymbol() == "H":
            continue
        point = conformer.GetAtomPosition(atom.GetIdx())
        atoms.append(Atom(atom.GetSymbol(), -point.x if mirror else point.x,
                          point.y, point.z))
    return atoms


L_ALANINE = "N[C@@H](C)C(=O)O"
D_ALANINE = "N[C@H](C)C(=O)O"
L_CYSTEINE = "N[C@@H](CS)C(=O)O"
GLYCINE = "NCC(=O)O"
L_ALA_L_ALA = "C[C@H](N)C(=O)N[C@@H](C)C(=O)O"
L_SELENOCYSTEINE = "N[C@@H](C[SeH])C(=O)O"
D_SELENOCYSTEINE = "N[C@H](C[SeH])C(=O)O"
# 2-aminobutyric acid: a real alpha-amino acid that is not one of the residues
# in the table, so it must get a CIP label and no L or D.
TWO_AMINOBUTYRIC = "CC[C@@H](N)C(=O)O"
# (R)-2-butanol: a stereocentre that is not an amino acid.
CHIRAL_ALCOHOL = "CC[C@@H](C)O"
BENZENE = "c1ccccc1"


class AlanineTests(unittest.TestCase):
    def test_l_alanine_is_l_by_both_routes(self):
        report = stereo.report(atoms_from(L_ALANINE))
        self.assertEqual(report.problem, "")
        self.assertEqual(len(report.centres), 1)
        centre = report.centres[0]
        self.assertEqual(centre.symbol, "C")
        self.assertTrue(centre.alpha)
        self.assertEqual(centre.cip, "S")
        self.assertEqual(centre.ld_cip, "L")
        self.assertGreater(centre.triple, 0.0)
        self.assertEqual(centre.ld_geometry, "L")
        self.assertFalse(centre.disagreement)

    def test_d_alanine_is_d_by_both_routes(self):
        centre = stereo.report(atoms_from(D_ALANINE)).centres[0]
        self.assertEqual(centre.cip, "R")
        self.assertEqual(centre.ld_cip, "D")
        self.assertLess(centre.triple, 0.0)
        self.assertEqual(centre.ld_geometry, "D")

    def test_a_mirror_image_flips_both_routes(self):
        straight = stereo.report(atoms_from(L_ALANINE)).centres[0]
        mirrored = stereo.report(atoms_from(L_ALANINE, mirror=True)).centres[0]
        self.assertEqual(straight.ld_cip, "L")
        self.assertEqual(mirrored.ld_cip, "D")
        self.assertEqual(straight.ld_geometry, "L")
        self.assertEqual(mirrored.ld_geometry, "D")
        self.assertAlmostEqual(straight.triple, -mirrored.triple, places=6)

    def test_the_triple_product_is_the_size_of_the_tetrahedron(self):
        # a.(b x c) is a volume: a real tetrahedron gives a few cubic angstroms,
        # and a flat one would give zero.
        centre = stereo.report(atoms_from(L_ALANINE)).centres[0]
        self.assertGreater(abs(centre.triple), 1.0)
        self.assertLess(abs(centre.triple), 20.0)


class SelenocysteineTests(unittest.TestCase):
    """L-selenocysteine is (2R) like cysteine, and must not go red."""

    def test_l_selenocysteine_is_r_by_cip_and_still_l(self):
        report = stereo.report(atoms_from(L_SELENOCYSTEINE))
        centre = report.centres[0]
        self.assertTrue(centre.alpha)
        self.assertEqual(centre.residue_name, "SEC")
        self.assertEqual(centre.cip, "R")
        self.assertEqual(centre.ld_cip, "L")
        self.assertEqual(centre.ld_geometry, "L")
        self.assertFalse(centre.disagreement)
        self.assertEqual(report.disagreements, ())

    def test_d_selenocysteine_is_d(self):
        centre = stereo.report(atoms_from(D_SELENOCYSTEINE)).centres[0]
        self.assertEqual(centre.cip, "S")
        self.assertEqual(centre.ld_cip, "D")
        self.assertEqual(centre.ld_geometry, "D")

    def test_the_table_holds_the_three_that_are_not_s(self):
        self.assertEqual(stereo._L_CIP["CYS"], "R")
        self.assertEqual(stereo._L_CIP["SEC"], "R")
        self.assertEqual(stereo._L_CIP["PYL"], "S")
        self.assertEqual(len(stereo._L_CIP), 22)


class UnknownResidueTests(unittest.TestCase):
    """A residue not in the table gets the CIP label and no L or D."""

    def test_two_aminobutyric_acid_is_not_given_a_letter(self):
        report = stereo.report(atoms_from(TWO_AMINOBUTYRIC))
        centre = report.centres[0]
        self.assertTrue(centre.alpha)
        self.assertEqual(centre.residue_name, "")
        self.assertIn(centre.cip, ("R", "S"))
        self.assertEqual(centre.ld_cip, "")
        self.assertIn("not in the table", centre.note)
        # The measured route is independent of the table, so it still answers.
        self.assertIn(centre.ld_geometry, ("L", "D"))
        self.assertEqual(report.disagreements, ())

    def test_an_unknown_residue_name_in_a_file_is_not_trusted(self):
        from orca_workbench.pdb import AtomLabel

        atoms = atoms_from(TWO_AMINOBUTYRIC)
        labels = tuple(AtomLabel(name="CA", residue="ABA", number="1", chain="A")
                       for _atom in atoms)
        report = stereo.report(atoms, atom_labels=labels)
        self.assertEqual(report.centres[0].ld_cip, "")
        self.assertIn("not in the table", report.centres[0].note)

    def test_a_file_name_is_used_when_the_side_chain_is_known(self):
        from orca_workbench.pdb import AtomLabel

        atoms = atoms_from(L_ALANINE)
        labels = tuple(AtomLabel(name="CA", residue="ALA", number="1", chain="A")
                       for _atom in atoms)
        centre = stereo.report(atoms, atom_labels=labels).centres[0]
        self.assertEqual(centre.residue_name, "ALA")
        self.assertEqual(centre.ld_cip, "L")


class CysteineTests(unittest.TestCase):
    def test_l_cysteine_is_r_by_cip_and_still_l(self):
        report = stereo.report(atoms_from(L_CYSTEINE))
        centre = report.centres[0]
        self.assertTrue(centre.alpha)
        self.assertTrue(centre.cysteine)
        self.assertEqual(centre.cip, "R")
        self.assertEqual(centre.ld_cip, "L")
        self.assertEqual(centre.ld_geometry, "L")
        self.assertFalse(centre.disagreement)

    def test_the_mapping_is_stated_on_the_page(self):
        self.assertIn("cysteine", stereo.MAPPING_NOTE)
        self.assertIn("(R)", stereo.MAPPING_NOTE)


class GlycineTests(unittest.TestCase):
    def test_glycine_is_achiral(self):
        report = stereo.report(atoms_from(GLYCINE))
        self.assertEqual(len(report.centres), 1)
        centre = report.centres[0]
        self.assertTrue(centre.alpha)
        self.assertEqual(centre.cip, "")
        self.assertEqual(centre.ld_cip, "")
        self.assertIsNone(centre.triple)
        self.assertIn("Achiral", centre.note)


class PeptideTests(unittest.TestCase):
    def test_a_dipeptide_gives_one_row_per_residue(self):
        report = stereo.report(atoms_from(L_ALA_L_ALA))
        alpha = report.alpha_centres
        self.assertEqual(len(alpha), 2)
        for centre in alpha:
            self.assertEqual(centre.cip, "S")
            self.assertEqual(centre.ld_cip, "L")
            self.assertEqual(centre.ld_geometry, "L")
        self.assertNotEqual(alpha[0].index, alpha[1].index)


class MissingHydrogenTests(unittest.TestCase):
    def test_without_hydrogens_the_cip_answer_is_given_and_the_reason(self):
        report = stereo.report(atoms_from(L_ALANINE, keep_hydrogens=False))
        self.assertEqual(report.problem, "")
        centre = report.centres[0]
        self.assertTrue(centre.alpha)
        self.assertEqual(centre.ld_cip, "L")
        # No hydrogen, so no corn rule: the reason is on the row, not a guess.
        self.assertIsNone(centre.triple)
        self.assertEqual(centre.ld_geometry, "")
        self.assertIn("hydrogen", centre.note)
        self.assertIn("no hydrogens", report.note)


class NoAminoAcidTests(unittest.TestCase):
    def test_a_chiral_alcohol_is_listed_with_its_r_or_s(self):
        report = stereo.report(atoms_from(CHIRAL_ALCOHOL))
        self.assertEqual(len(report.centres), 1)
        centre = report.centres[0]
        self.assertFalse(centre.alpha)
        self.assertIn(centre.cip, ("R", "S"))
        self.assertEqual(centre.ld_cip, "")
        self.assertIn("No alpha carbon", report.note)

    def test_benzene_has_nothing_to_assign(self):
        report = stereo.report(atoms_from(BENZENE))
        self.assertEqual(report.centres, ())
        self.assertIn("no stereocentre", report.problem)

    def test_no_geometry_is_refused(self):
        report = stereo.report([])
        self.assertIn("no geometry", report.problem)


class DisagreementTests(unittest.TestCase):
    def test_a_disagreement_is_visible_and_not_settled(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.stereo_view import StereoDialog

        build_app([])
        QApplication.instance() or QApplication([])
        report = stereo.report(atoms_from(L_ALANINE))
        # Force the disagreement the page has to handle: the CIP route says D
        # where the geometry says L.
        forced = stereo.StereoReport(
            centres=(stereo.Centre(index=report.centres[0].index, symbol="C",
                                   cip="R", alpha=True, ld_cip="D",
                                   triple=report.centres[0].triple,
                                   ld_geometry="L"),),
            note=report.note,
        )
        dialog = StereoDialog(lambda: forced)
        self.assertIn("DISAGREE", dialog.state_label.text())
        self.assertIn("neither", dialog.state_label.text().lower())
        colour = dialog.table.item(0, 5).foreground().color().name()
        self.assertEqual(colour, stereo_view_colour())
        dialog.close()

    def test_the_real_page_shows_the_alanine_row(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.app import build_app
        from orca_workbench.stereo_view import StereoDialog

        build_app([])
        QApplication.instance() or QApplication([])
        atoms = atoms_from(L_ALANINE)
        dialog = StereoDialog(lambda: stereo.report(atoms))
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 3).text(), "S")
        self.assertEqual(dialog.table.item(0, 5).text(), "L")
        self.assertEqual(dialog.table.item(0, 7).text(), "L")
        self.assertIn("alpha carbon", dialog.state_label.text())
        dialog.close()


def stereo_view_colour() -> str:
    from orca_workbench.stereo_view import DISAGREEMENT_COLOUR

    return DISAGREEMENT_COLOUR


if __name__ == "__main__":
    unittest.main()
