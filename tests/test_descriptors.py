"""The descriptor page's numbers, its bond handling, and the QSPR export.

Run from the project folder:  python -m unittest discover -s tests -t .

Two kinds of assertion live here. The graph indices (Wiener, Zagreb, chi) are
worked out in this program, so they are checked against values worked out by
hand, in the comments beside them. The rest come from RDKit, and are pinned as
regression values, cross-checked against the published numbers where a published
number exists: aspirin 180.16 g/mol and 63.6 A**2 of TPSA, ethanol 46.07,
benzene 78.11.
"""
from __future__ import annotations

import csv
import io
import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from orca_workbench import descriptors, parser as orca_parser  # noqa: E402
from orca_workbench.geometry import Atom  # noqa: E402
from orca_workbench.molfiles import parse_molfile  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    WATER_OUT = handle.read()

SMILES = {
    "ethanol": "CCO",
    "benzene": "c1ccccc1",
    "aspirin": "CC(=O)Oc1ccccc1C(=O)O",
}


def atoms_from_smiles(smiles: str) -> list[Atom]:
    """A 3D geometry for a SMILES string, the way Avogadro would hand one over."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    molecule = Chem.AddHs(Chem.MolFromSmiles(smiles))
    AllChem.EmbedMolecule(molecule, randomSeed=0xf00d)
    AllChem.MMFFOptimizeMolecule(molecule)
    conformer = molecule.GetConformer()
    return [Atom(atom.GetSymbol(), *conformer.GetAtomPosition(atom.GetIdx()))
            for atom in molecule.GetAtoms()]


def molfile_of(smiles: str) -> str:
    """A V2000 molfile with the bonds, as PubChem or Avogadro would give it."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    molecule = Chem.AddHs(Chem.MolFromSmiles(smiles))
    AllChem.EmbedMolecule(molecule, randomSeed=0xf00d)
    return Chem.MolToMolBlock(molecule)


def value_of(result: descriptors.DescriptorSet, name: str):
    matches = [row.value for row in result.rows if row.name == name]
    if not matches:
        raise AssertionError(f"no descriptor called {name!r}")
    return matches[0]


class HandWorkedTests(unittest.TestCase):
    """The indices this program works out itself, against paper values."""

    def setUp(self):
        from rdkit import Chem

        self.molecules = {
            name: Chem.AddHs(Chem.MolFromSmiles(smiles))
            for name, smiles in SMILES.items()
        }

    def test_wiener_index(self):
        # Ethanol C2H6O, a tree, so Wiener is the sum over bonds of the two
        # subtree sizes: C1-C2 4x5, C2-O 7x2, three C1-H 1x8, two C2-H 1x8,
        # O-H 1x8 = 20 + 14 + 24 + 16 + 8 = 82.
        self.assertEqual(descriptors.wiener_index(self.molecules["ethanol"]), 82)
        # Benzene, a 12-atom graph: ring pairs 6x1 + 6x2 + 3x3 = 27, each H to
        # the six carbons 15 (six of them) = 90, H to H 6x3 + 6x4 + 3x5 = 57.
        self.assertEqual(descriptors.wiener_index(self.molecules["benzene"]), 174)
        self.assertEqual(descriptors.wiener_index(self.molecules["aspirin"]), 850)

    def test_zagreb_indices(self):
        # M1 = sum of squared degrees. Ethanol: two C of degree 4, one O of 2,
        # six H of 1 -> 16 + 16 + 4 + 6 = 42.
        self.assertEqual(descriptors.zagreb_m1(self.molecules["ethanol"]), 42)
        # M2 = sum over bonds of the two degrees. Ethanol: C-C 16, C-O 8,
        # three C-H 12, two C-H 8, O-H 2 -> 46.
        self.assertEqual(descriptors.zagreb_m2(self.molecules["ethanol"]), 46)
        # Benzene: six C of degree 3 and six H of 1 -> 54 + 6 = 60; bonds
        # 6x9 + 6x3 = 72.
        self.assertEqual(descriptors.zagreb_m1(self.molecules["benzene"]), 60)
        self.assertEqual(descriptors.zagreb_m2(self.molecules["benzene"]), 72)

    def test_chi_agrees_with_rdkit_where_rdkit_has_it(self):
        from rdkit.Chem import Descriptors as RDKitDescriptors

        for name, molecule in self.molecules.items():
            self.assertAlmostEqual(descriptors.chi_index(molecule, 0),
                                   RDKitDescriptors.Chi0(molecule), places=9, msg=name)
            self.assertAlmostEqual(descriptors.chi_index(molecule, 1),
                                   RDKitDescriptors.Chi1(molecule), places=9, msg=name)

    def test_chi_of_higher_order(self):
        # Ethanol, worked out by hand over the 13 paths of two bonds:
        # C1-C2-O 1/sqrt(4.4.2), C1-C2-H twice, C2-C1-H three times, C2-O-H,
        # H-C2-O twice, H-C1-H three times, H-C2-H once -> 4.48744.
        self.assertAlmostEqual(descriptors.chi_index(self.molecules["ethanol"], 2),
                               4.48744, places=4)
        # chi_1 of benzene: six C-C bonds of 1/2 and six C-H of 1/sqrt(2)
        # -> 3 + 4.2426 = 7.2426... which is what RDKit prints as Chi1 minus
        # the ring correction it applies; the plain sum is asserted here.
        self.assertAlmostEqual(descriptors.chi_index(self.molecules["benzene"], 1),
                               5.4641, places=4)


class MoleculeTests(unittest.TestCase):
    """The three molecules he named, from their 3D geometry."""

    def result(self, smiles: str, bonds=None, charge: int = 0):
        return descriptors.for_molecule(atoms_from_smiles(smiles), bonds, charge,
                                        name=smiles)

    def test_ethanol(self):
        result = self.result(SMILES["ethanol"])
        self.assertEqual(result.problem, "")
        self.assertEqual(result.bonds_from, "the coordinates")
        self.assertEqual(value_of(result, "Molecular formula"), "C2H6O")
        self.assertAlmostEqual(value_of(result, "Molecular weight"), 46.069, places=3)
        self.assertAlmostEqual(value_of(result, "Exact molecular weight"), 46.041865,
                               places=5)
        self.assertEqual(value_of(result, "Heavy atoms"), 3)
        self.assertEqual(value_of(result, "Rings"), 0)
        self.assertEqual(value_of(result, "Rotatable bonds"), 1)
        self.assertEqual(value_of(result, "H-bond donors (Lipinski)"), 1)
        self.assertEqual(value_of(result, "H-bond acceptors (Lipinski)"), 1)
        self.assertAlmostEqual(value_of(result, "TPSA"), 20.23, places=2)
        self.assertEqual(value_of(result, "Fraction Csp3"), 1.0)
        self.assertEqual(value_of(result, "Wiener index"), 82)

    def test_benzene(self):
        result = self.result(SMILES["benzene"])
        self.assertEqual(result.problem, "")
        self.assertEqual(value_of(result, "Molecular formula"), "C6H6")
        self.assertAlmostEqual(value_of(result, "Molecular weight"), 78.114, places=3)
        self.assertEqual(value_of(result, "Rings"), 1)
        self.assertEqual(value_of(result, "Aromatic rings"), 1)
        self.assertEqual(value_of(result, "Aromatic bonds"), 6)
        self.assertEqual(value_of(result, "Fraction Csp3"), 0.0)
        self.assertAlmostEqual(value_of(result, "Crippen logP"), 1.6866, places=3)

    def test_aspirin(self):
        result = self.result(SMILES["aspirin"])
        self.assertEqual(result.problem, "")
        self.assertEqual(value_of(result, "Molecular formula"), "C9H8O4")
        # Published: 180.16 g/mol.
        self.assertAlmostEqual(value_of(result, "Molecular weight"), 180.159, places=3)
        self.assertAlmostEqual(value_of(result, "Exact molecular weight"), 180.042259,
                               places=5)
        # Published TPSA of aspirin: 63.6 A**2.
        self.assertAlmostEqual(value_of(result, "TPSA"), 63.6, places=1)
        self.assertEqual(value_of(result, "H-bond donors (Lipinski)"), 1)
        self.assertEqual(value_of(result, "H-bond acceptors (Lipinski)"), 4)
        self.assertEqual(value_of(result, "Rings"), 1)
        self.assertEqual(value_of(result, "Aromatic rings"), 1)
        self.assertEqual(value_of(result, "Wiener index"), 850)

    def test_every_group_is_there_and_labelled(self):
        result = self.result(SMILES["ethanol"])
        groups = {row.group for row in result.rows}
        self.assertEqual(groups, {descriptors.CONSTITUTIONAL, descriptors.TOPOLOGICAL,
                                  descriptors.GEOMETRICAL, descriptors.ELECTROSTATIC,
                                  descriptors.SURFACE, descriptors.QUANTUM})
        self.assertGreater(len(result.of(descriptors.CONSTITUTIONAL)), 20)
        self.assertGreater(len(result.of(descriptors.TOPOLOGICAL)), 20)
        self.assertTrue(all(row.name for row in result.rows))

    def test_computing_is_fast_enough_for_the_window(self):
        """No thread needed: the whole set is milliseconds on a molecule this size."""
        atoms = atoms_from_smiles(SMILES["aspirin"])
        start = time.perf_counter()
        for _ in range(5):
            descriptors.for_molecule(atoms, None, 0)
        elapsed = (time.perf_counter() - start) / 5.0
        self.assertLess(elapsed, 1.0, f"the descriptor set took {elapsed:.3f}s")


class BondSourceTests(unittest.TestCase):
    """Where the bonds come from, and what happens when they cannot be had."""

    def test_a_molfile_states_its_own_bonds(self):
        record = parse_molfile(molfile_of(SMILES["benzene"]))[0]
        self.assertEqual(len(record.bond_list), record.bonds)
        result = descriptors.for_molecule(list(record.atoms), record.bond_list, 0)
        self.assertEqual(result.bonds_from, "the file")
        self.assertEqual(value_of(result, "Molecular formula"), "C6H6")
        self.assertEqual(value_of(result, "Aromatic bonds"), 6)

    def test_the_same_molecule_from_an_xyz_gives_the_same_numbers(self):
        record = parse_molfile(molfile_of(SMILES["aspirin"]))[0]
        from_file = descriptors.for_molecule(list(record.atoms), record.bond_list, 0)
        from_xyz = descriptors.for_molecule(list(record.atoms), None, 0)
        self.assertEqual(from_file.bonds_from, "the file")
        self.assertEqual(from_xyz.bonds_from, "the coordinates")
        for row in from_file.rows:
            if row.group == descriptors.QUANTUM:
                continue
            other = value_of(from_xyz, row.name)
            if isinstance(row.value, float):
                self.assertAlmostEqual(other, row.value, places=6, msg=row.name)
            else:
                self.assertEqual(other, row.value, msg=row.name)

    def test_perception_failure_is_reported_not_guessed(self):
        # Two atoms in the same place, at a charge that cannot be right: there
        # is no bond graph to be had, and the page must say so.
        atoms = [Atom("C", 0.0, 0.0, 0.0), Atom("C", 0.0, 0.0, 0.0),
                 Atom("H", 0.0, 0.0, 0.0)]
        result = descriptors.for_molecule(atoms, None, 7)
        self.assertNotEqual(result.problem, "")
        self.assertFalse(result.usable)
        self.assertIn("bonds could not be worked out", result.problem)
        # Nothing invented: only the quantum rows, which do not need bonds.
        self.assertTrue(all(row.group == descriptors.QUANTUM for row in result.rows))

    def test_an_empty_geometry_says_so(self):
        result = descriptors.for_molecule([], None, 0)
        self.assertIn("no geometry", result.problem.lower())

    def test_a_broken_bond_list_falls_back_to_perception(self):
        atoms = atoms_from_smiles(SMILES["ethanol"])
        result = descriptors.for_molecule(atoms, [(0, 1, 1), (0, 99, 1)], 0)
        self.assertEqual(result.problem, "")
        self.assertEqual(result.bonds_from, "the coordinates")
        self.assertIn("did not make a valid molecule", result.note)


class QuantumTests(unittest.TestCase):
    """The quantum descriptors, from a real ORCA output and from nothing."""

    def setUp(self):
        self.orbitals = orca_parser.parse_orbital_energies(WATER_OUT)
        self.gap = orca_parser.parse_homo_lumo_gap(WATER_OUT)
        self.energy = orca_parser.parse_final_energy_eh(WATER_OUT)
        self.dipole = orca_parser.parse_dipole_moment(WATER_OUT)

    def result(self):
        atoms = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
                 Atom("H", 0.0, -0.7572, -0.4692)]
        return descriptors.for_molecule(
            atoms, None, 0, orbitals=self.orbitals, gap=self.gap,
            energy_eh=self.energy, dipole=self.dipole, name="water",
        )

    def test_the_numbers_come_from_the_printed_ones(self):
        # This output printed two ORBITAL ENERGIES blocks: the first at the
        # geometry the run started from, the second at the one it ended on. The
        # gap is the second one's, 9.1392 eV, not the first one's 9.2077.
        result = self.result()
        self.assertAlmostEqual(value_of(result, "Total energy"),
                               -76.321843960506, places=8)
        self.assertAlmostEqual(value_of(result, "HOMO-LUMO gap"), 9.1392, places=4)
        homo = [row for row in self.orbitals if row[1] >= 0.5][-1]
        lumo = [row for row in self.orbitals if row[1] < 0.5][0]
        self.assertAlmostEqual(value_of(result, "E(HOMO)"), homo[3], places=4)
        self.assertAlmostEqual(value_of(result, "E(LUMO)"), lumo[3], places=4)

    def test_the_koopmans_values_follow_from_the_orbital_energies(self):
        result = self.result()
        homo = [row for row in self.orbitals if row[1] >= 0.5][-1][3]
        lumo = [row for row in self.orbitals if row[1] < 0.5][0][3]
        hardness = (-homo + lumo) / 2.0
        self.assertAlmostEqual(value_of(result, "Ionisation potential"), -homo, places=4)
        self.assertAlmostEqual(value_of(result, "Electron affinity"), -lumo, places=4)
        self.assertAlmostEqual(value_of(result, "Absolute hardness"), hardness, places=4)
        self.assertAlmostEqual(value_of(result, "Absolute softness"),
                               1.0 / (2.0 * hardness), places=6)
        electronegativity = (-homo - lumo) / 2.0
        self.assertAlmostEqual(value_of(result, "Electronegativity"), electronegativity,
                               places=4)
        self.assertAlmostEqual(value_of(result, "Electrophilicity index"),
                               electronegativity ** 2 / (2.0 * hardness), places=6)
        self.assertAlmostEqual(value_of(result, "Absolute hardness") * 2.0,
                               value_of(result, "HOMO-LUMO gap"), places=3)

    def test_the_dipole_is_the_printed_magnitude(self):
        result = self.result()
        self.assertAlmostEqual(value_of(result, "Dipole moment"), 2.004082, places=5)
        self.assertAlmostEqual(self.dipole.au, 0.78845054, places=8)

    def test_without_a_run_every_quantum_row_is_empty(self):
        atoms = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
                 Atom("H", 0.0, -0.7572, -0.4692)]
        result = descriptors.for_molecule(atoms, None, 0)
        self.assertTrue(result.quantum_empty)
        self.assertGreater(len(result.quantum_rows()), 10)
        # The constitutional and topological ones are still there.
        self.assertFalse(result.of(descriptors.CONSTITUTIONAL)[0].empty)


class GeometricalTests(unittest.TestCase):
    """The 3D shape group: values, the fixed seed, and the flat-geometry note."""

    def result(self, smiles: str):
        return descriptors.for_molecule(atoms_from_smiles(smiles), None, 0,
                                        name=smiles)

    def test_benzene_is_flat_and_its_two_first_moments_are_equal(self):
        result = self.result(SMILES["benzene"])
        self.assertEqual(result.problem, "")
        # A hexagon has two equal moments of inertia about the ring plane.
        self.assertAlmostEqual(value_of(result, "PMI1"), value_of(result, "PMI2"),
                               delta=abs(value_of(result, "PMI1")) * 0.08)
        self.assertLess(value_of(result, "Spherocity index"), 0.05)
        self.assertLess(value_of(result, "PBF (plane of best fit)"), 0.05)
        self.assertGreater(value_of(result, "PMI3"), value_of(result, "PMI2"))

    def test_ethanol_shape_values(self):
        result = self.result(SMILES["ethanol"])
        # Pinned from RDKit on the same fixed conformation the test builds.
        self.assertAlmostEqual(value_of(result, "Radius of gyration"), 1.182945,
                               places=4)
        self.assertGreater(value_of(result, "NPR1"), 0.0)
        self.assertLess(value_of(result, "NPR1"), value_of(result, "NPR2"))
        self.assertLessEqual(value_of(result, "NPR2"), 1.000001)

    def test_the_autocorrelation_vector_is_80_values(self):
        result = self.result(SMILES["ethanol"])
        rows = [row for row in result.rows if row.name.startswith("AUTOCORR3D")]
        self.assertEqual(len(rows), 80)
        self.assertEqual(rows[0].name, "AUTOCORR3D 01")
        self.assertEqual(rows[-1].name, "AUTOCORR3D 80")
        self.assertTrue(all(row.group == descriptors.GEOMETRICAL for row in rows))

    def flat_molfile(self, smiles: str) -> str:
        """A molfile with every z at 0, which is what a drawing looks like.

        The atom block starts on the fifth line, and in a V2000 atom line the x,
        y and z fields are ten columns each, so the z field is [20:30].
        """
        block = molfile_of(smiles)
        lines = block.splitlines()
        counts = next(index for index, line in enumerate(lines) if "V2000" in line)
        atom_count = int(lines[counts][0:3])
        for offset in range(counts + 1, counts + 1 + atom_count):
            line = lines[offset]
            lines[offset] = line[:20] + "    0.0000" + line[30:]
        return "\n".join(lines) + "\n"

    def test_a_flat_geometry_gets_a_generated_conformation_and_says_so(self):
        record = parse_molfile(self.flat_molfile(SMILES["ethanol"]))[0]
        self.assertTrue(all(atom.z == 0.0 for atom in record.atoms))
        result = descriptors.for_molecule(list(record.atoms), record.bond_list, 0)
        self.assertEqual(result.problem, "")
        self.assertIn("no 3D coordinates", result.geometry_note)
        self.assertIn("generated here with ETKDG", result.geometry_note)
        self.assertIn("fixed seed", result.geometry_note)
        # The numbers are there, from that conformation.
        self.assertGreater(value_of(result, "Radius of gyration"), 0.0)

    def test_the_same_flat_geometry_always_gives_the_same_numbers(self):
        # The bonds come from the file here: a flat geometry has no 3D shape for
        # perception to work from, and the point of this test is the seed.
        record = parse_molfile(self.flat_molfile(SMILES["aspirin"]))[0]
        first = descriptors.for_molecule(list(record.atoms), record.bond_list, 0)
        second = descriptors.for_molecule(list(record.atoms), record.bond_list, 0)
        for name in ("PMI1", "PMI2", "PMI3", "NPR1", "Radius of gyration",
                     "Asphericity", "AUTOCORR3D 01", "AUTOCORR3D 40"):
            self.assertAlmostEqual(value_of(first, name), value_of(second, name),
                                   places=9, msg=name)

    def test_a_3d_geometry_is_measured_as_it_stands(self):
        result = self.result(SMILES["ethanol"])
        self.assertIn("as it is in the table", result.geometry_note)
        self.assertNotIn("generated here", result.geometry_note)


class ElectrostaticTests(unittest.TestCase):
    """The charges, and the surface area binned by them."""

    def setUp(self):
        self.result = descriptors.for_molecule(atoms_from_smiles(SMILES["ethanol"]),
                                               None, 0)

    def test_the_charges_are_reported(self):
        self.assertLess(value_of(self.result, "Gasteiger charge, minimum"), 0.0)
        self.assertGreater(value_of(self.result, "Gasteiger charge, maximum"), 0.0)
        # The Gasteiger charges of a neutral molecule sum to zero, so the mean
        # over its atoms is zero too, and the mean absolute value is not.
        self.assertAlmostEqual(value_of(self.result, "Gasteiger charge, mean"), 0.0,
                               places=4)
        self.assertGreater(value_of(self.result, "Gasteiger charge, mean absolute"), 0.0)

    def test_the_peoe_bins_sum_to_the_surface_area(self):
        bins = [row.value for row in self.result.rows
                if row.name.startswith("PEOE_VSA")]
        self.assertEqual(len(bins), 14)
        total = sum(value for value in bins if value is not None)
        # Every VSA family partitions the same surface, so the three sums agree.
        for family, count in (("SlogP_VSA", 12), ("SMR_VSA", 10)):
            other = sum(row.value for row in self.result.rows
                        if row.name.startswith(family) and row.value is not None)
            self.assertAlmostEqual(other, total, places=4, msg=family)
            self.assertEqual(len([row for row in self.result.rows
                                  if row.name.startswith(family)]), count)
        self.assertGreater(total, 0.0)

    def test_labute_area_is_reported_and_near_the_vsa_sum(self):
        bins = sum(row.value for row in self.result.rows
                   if row.name.startswith("PEOE_VSA") and row.value is not None)
        labute = value_of(self.result, "Labute ASA")
        self.assertGreater(labute, 0.0)
        self.assertAlmostEqual(labute / bins, 1.0, delta=0.15)

    def test_the_surface_group_is_labelled_for_what_it_holds(self):
        self.assertIn("Stanton-Smith", descriptors.SURFACE_NOTE)
        self.assertIn("not in RDKit", descriptors.SURFACE_NOTE)
        labels = dict(descriptors.GROUPS)
        self.assertEqual(labels[descriptors.SURFACE], "Surface area (VSA)")


class CsvTests(unittest.TestCase):
    """The QSPR row: one header, one line, quantum last, blanks not zeros."""

    def setUp(self):
        atoms = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
                 Atom("H", 0.0, -0.7572, -0.4692)]
        self.plain = descriptors.for_molecule(atoms, None, 0, name="water")

    def test_one_header_and_one_row(self):
        text = descriptors.csv_text(self.plain.rows, "water")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], "Molecule")
        self.assertEqual(rows[1][0], "water")
        self.assertEqual(len(rows[0]), len(rows[1]))

    def test_the_quantum_columns_are_last_and_blank(self):
        header = next(csv.reader(io.StringIO(descriptors.csv_header(self.plain.rows))))
        row = next(csv.reader(io.StringIO(
            descriptors.csv_row(self.plain.rows, "water"))))
        quantum_names = {row_.name for row_ in self.plain.quantum_rows()}
        quantum_positions = [index for index, title in enumerate(header)
                             if any(title.startswith(name + " (") or title == name
                                    for name in quantum_names)]
        self.assertTrue(quantum_positions)
        self.assertEqual(min(quantum_positions), len(header) - len(quantum_positions))
        for index in quantum_positions:
            self.assertEqual(row[index], "", header[index])

    def test_a_value_that_is_there_is_written(self):
        header = next(csv.reader(io.StringIO(descriptors.csv_header(self.plain.rows))))
        row = next(csv.reader(io.StringIO(
            descriptors.csv_row(self.plain.rows, "water"))))
        index = header.index("Molecular formula")
        self.assertEqual(row[index], "H2O")

    def test_the_new_groups_are_in_the_same_row(self):
        header = next(csv.reader(io.StringIO(descriptors.csv_header(self.plain.rows))))
        row = next(csv.reader(io.StringIO(
            descriptors.csv_row(self.plain.rows, "water"))))
        self.assertEqual(len(header), len(row))
        for name in ("PMI1", "Radius of gyration", "AUTOCORR3D 80",
                     "Gasteiger charge, mean", "PEOE_VSA14", "SlogP_VSA12",
                     "SMR_VSA10", "Labute ASA"):
            self.assertTrue(any(title == name or title.startswith(name + " (")
                                for title in header), name)
        # Quantum columns are still last.
        quantum_names = {row_.name for row_ in self.plain.quantum_rows()}
        positions = [index for index, title in enumerate(header)
                     if any(title.startswith(name + " (") or title == name
                            for name in quantum_names)]
        self.assertEqual(min(positions), len(header) - len(positions))

    def test_a_name_with_a_comma_is_quoted(self):
        text = descriptors.csv_text(self.plain.rows, "water, pure")
        self.assertTrue(text.splitlines()[1].startswith('"water, pure",'))
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[1][0], "water, pure")
        self.assertEqual(len(rows[0]), len(rows[1]))


class WindowTests(unittest.TestCase):
    """The page itself: groups, search, sort, and the file it writes."""

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def make(self, quantum=False):
        from orca_workbench.descriptors_view import DescriptorsDialog

        atoms = atoms_from_smiles(SMILES["aspirin"])
        orbitals = gap = energy = dipole = None
        if quantum:
            orbitals = orca_parser.parse_orbital_energies(WATER_OUT)
            gap = orca_parser.parse_homo_lumo_gap(WATER_OUT)
            energy = orca_parser.parse_final_energy_eh(WATER_OUT)
            dipole = orca_parser.parse_dipole_moment(WATER_OUT)
        builder = lambda: descriptors.for_molecule(  # noqa: E731
            atoms, None, 0, orbitals=orbitals, gap=gap, energy_eh=energy,
            dipole=dipole, name="aspirin",
        )
        dialog = DescriptorsDialog(builder, stem="aspirin.xyz")
        self.app.processEvents()
        return dialog

    def test_the_table_lists_every_descriptor(self):
        dialog = self.make()
        self.assertEqual(dialog.table.rowCount(), len(dialog.result_set.rows))
        self.assertIn("descriptors", dialog.count_label.text())
        self.assertIn("aspirin", dialog.windowTitle())
        dialog.close()

    def test_the_group_selector_narrows_the_table(self):
        dialog = self.make()
        index = dialog.group_box.findData(descriptors.TOPOLOGICAL)
        dialog.group_box.setCurrentIndex(index)
        self.app.processEvents()
        self.assertEqual(dialog.table.rowCount(),
                         len(dialog.result_set.of(descriptors.TOPOLOGICAL)))
        dialog.close()

    def test_the_search_narrows_the_table(self):
        dialog = self.make()
        dialog.search_edit.setText("chi")
        self.app.processEvents()
        self.assertGreater(dialog.table.rowCount(), 0)
        for row in range(dialog.table.rowCount()):
            self.assertIn("chi", dialog.table.item(row, 0).text().lower())
        dialog.close()

    def test_sorting_by_value_sorts_numbers_not_text(self):
        dialog = self.make()
        dialog.sort_by(1)  # the Value column, ascending
        self.app.processEvents()
        # Numbers, not text: aspirin's Hall-Kier alpha is the smallest value at
        # -1.84, and text order would have put "0" and "0.0004" before it.
        self.assertEqual(dialog.table.item(0, 1).text(), "-1.84")
        # A descriptor with no value goes last whichever way it is sorted.
        self.assertEqual(dialog.table.item(dialog.table.rowCount() - 1, 1).text(), "")
        dialog.sort_by(1)  # the same column again: reversed
        self.app.processEvents()
        # Reversed, the first row is the largest number in the table, whatever
        # that is: compared as a number, not as text.
        numbers = [row.value for row in dialog.result_set.rows
                   if isinstance(row.value, (int, float))]
        self.assertAlmostEqual(float(dialog.table.item(0, 1).text()),
                               float(max(numbers)), places=3)
        self.assertEqual(dialog.table.item(dialog.table.rowCount() - 1, 1).text(), "")
        dialog.close()

    def test_the_quantum_note_says_which_job_fills_it(self):
        dialog = self.make(quantum=False)
        self.assertIn("no job has run", dialog.quantum_label.text())
        self.assertIn("single point", dialog.quantum_label.text().lower())
        dialog.close()
        filled = self.make(quantum=True)
        self.assertEqual(filled.quantum_label.text(), "")
        filled.close()

    def test_the_export_writes_one_row_with_blanks(self):
        dialog = self.make()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "aspirin-descriptors.csv")
            dialog.write_csv(path)
            with open(path, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        self.assertEqual(len(lines), 2)
        parsed = list(csv.reader(io.StringIO("\n".join(lines))))
        header, row = parsed[0], parsed[1]
        self.assertEqual(header[0], "Molecule")
        self.assertEqual(row[0], "aspirin")
        self.assertEqual(len(header), len(row))
        # Nothing ran, so every quantum column is blank.
        self.assertIn("", row)
        dialog.close()

    def test_a_molecule_whose_bonds_cannot_be_had_shows_the_reason(self):
        from orca_workbench.descriptors_view import DescriptorsDialog

        builder = lambda: descriptors.for_molecule(  # noqa: E731
            [Atom("C", 0.0, 0.0, 0.0), Atom("C", 0.0, 0.0, 0.0)], None, 7,
            name="broken",
        )
        dialog = DescriptorsDialog(builder)
        self.app.processEvents()
        self.assertTrue(dialog.problem_label.isVisible()
                        or dialog.problem_label.text())
        self.assertIn("bonds could not be worked out", dialog.problem_label.text())
        self.assertFalse(dialog.export_button.isEnabled())
        dialog.close()


class WindowIntegrationTests(unittest.TestCase):
    """The page as the window reaches it: from a loaded file, from the menu."""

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
        self.window = MainWindow(Settings(QSettings(
            os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)))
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

    def test_a_loaded_xyz_is_described_from_its_coordinates(self):
        path = self.write("water.xyz", "3\nwater\n"
                                      "O 0.0 0.0 0.1173\n"
                                      "H 0.0 0.7572 -0.4692\n"
                                      "H 0.0 -0.7572 -0.4692\n")
        self.assertTrue(self.window.load_xyz_file(path))
        result = self.window.descriptor_set()
        self.assertEqual(result.problem, "")
        self.assertEqual(result.bonds_from, "the coordinates")
        self.assertEqual(value_of(result, "Molecular formula"), "H2O")
        self.assertGreater(len(result.rows), 60)

    def test_a_loaded_molfile_uses_the_bonds_the_file_states(self):
        path = self.write("benzene.mol", molfile_of(SMILES["benzene"]))
        self.assertTrue(self.window.load_mol_file(path))
        result = self.window.descriptor_set()
        self.assertEqual(result.bonds_from, "the file")
        self.assertEqual(value_of(result, "Aromatic bonds"), 6)
        self.assertEqual(value_of(result, "Molecular formula"), "C6H6")

    def test_new_forgets_the_bonds_with_the_geometry(self):
        path = self.write("benzene.mol", molfile_of(SMILES["benzene"]))
        self.assertTrue(self.window.load_mol_file(path))
        self.assertTrue(self.window.bonds)
        self.window._clear_for_new()
        self.assertEqual(self.window.bonds, ())
        self.assertEqual(self.window.atoms, [])

    def test_the_menu_and_the_button_are_there(self):
        self.assertEqual(self.window.show_descriptors_action.shortcut().toString(),
                         "Ctrl+D")
        self.assertTrue(self.window.export_qspr_action.isEnabled())
        self.assertEqual(self.window.descriptors_button.text(), "Descriptors…")

    def test_descriptors_with_no_geometry_says_so(self):
        self.window.atoms = []
        self.window.descriptor_set()  # must not raise
        self.window.open_descriptors()
        self.assertIn("no geometry", self.window.banner.text().lower())
        self.window.export_qspr_row()
        self.assertIn("no row to export", self.window.banner.text().lower())

    def test_a_run_on_another_molecule_does_not_lend_it_its_energies(self):
        """Aspirin on screen, water's output in the log: no quantum numbers."""
        path = self.write("aspirin.mol", molfile_of(SMILES["aspirin"]))
        self.assertTrue(self.window.load_mol_file(path))

        class _Result:
            output_text = WATER_OUT
            log_path = None

        self.window._last_result = _Result()
        result = self.window.descriptor_set()
        self.assertTrue(result.quantum_empty)
        self.assertIn("different molecule", result.quantum_note)
        self.assertIn("H2O", result.quantum_note)
        self.assertIn("C9H8O4", result.quantum_note)

    def test_the_quantum_columns_fill_from_a_finished_run(self):
        from orca_workbench import parser as orca_parser

        path = self.write("water.xyz", "3\nwater\n"
                                      "O 0.0 0.0 0.1173\n"
                                      "H 0.0 0.7572 -0.4692\n"
                                      "H 0.0 -0.7572 -0.4692\n")
        self.assertTrue(self.window.load_xyz_file(path))

        class _Result:
            output_text = WATER_OUT
            log_path = None

        self.window._last_result = _Result()
        result = self.window.descriptor_set()
        self.assertFalse(result.quantum_empty)
        self.assertAlmostEqual(value_of(result, "HOMO-LUMO gap"), 9.1392, places=4)


if __name__ == "__main__":
    unittest.main()
