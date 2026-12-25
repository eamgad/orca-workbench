"""Tests for the small parsing and input-building functions.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from orca_workbench import parser  # noqa: E402
from orca_workbench.geometry import Atom, GeometryError, parse_geometry  # noqa: E402
from orca_workbench.orca_input import InputError, SinglePointJob  # noqa: E402

STUB = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")

# Short excerpts of real ORCA output, enough to exercise one parser each.
TERMINATION_OK = """
                             ****ORCA TERMINATED NORMALLY****
TOTAL RUN TIME: 0 days 0 hours 1 minutes 2 seconds 496 msec
"""

TERMINATION_FAIL = """
Error (ORCA_SCF): Cannot allocate the requested amount of memory.
ORCA finished by error termination in SCF
Calling Command:  /opt/orca/orca_scf water_sp.gbw b
"""

ENERGY_TWICE = """
-------------------------   --------------------
FINAL SINGLE POINT ENERGY       -75.959335134
-------------------------   --------------------
FINAL SINGLE POINT ENERGY       -76.321663220782
-------------------------   --------------------
"""

SCF_BLOCK = """
               *****************************************************
               *                     SUCCESS                       *
               *           SCF CONVERGED AFTER  11 CYCLES          *
               *****************************************************
"""

ORBITAL_BLOCK = """
----------------
ORBITAL ENERGIES
----------------

  NO   OCC          E(Eh)            E(eV)
   3   2.0000      -0.362267       -9.8578
   4   2.0000      -0.288390       -7.8475
   5   0.0000       0.049987        1.3602
   6   0.0000       0.129017        3.5107
*Only the first 10 virtual orbitals were printed.
"""

ORBITAL_BLOCK_OPEN_SHELL = """
----------------
ORBITAL ENERGIES
----------------
 SPIN UP ORBITALS
  NO   OCC          E(Eh)            E(eV)
   0   1.0000      -0.500000      -13.6000
   1   1.0000      -0.100000       -2.7200
 SPIN DOWN ORBITALS
  NO   OCC          E(Eh)            E(eV)
   0   0.0000       0.010000        0.2700
"""


MULLIKEN_CLOSED = """
--------------------------------------------
MULLIKEN ATOMIC CHARGES
--------------------------------------------
   0 O :   -0.293606
   1 H :    0.146803
   2 H :    0.146803
Sum of atomic charges:   -0.0000000
"""

# A doublet, so the table carries a spin population after each charge.
MULLIKEN_OPEN = """
--------------------------------------------
MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS
--------------------------------------------
   0 O :   -0.000000    1.000000
   1 O :    0.000000    1.000000
Sum of atomic charges         :   -0.0000000
Sum of atomic spin populations:    2.0000000
"""


CATION_OUT = os.path.join(HERE, "data", "aa_sp_cat.out")
ANION_OUT = os.path.join(HERE, "data", "aa_sp_an.out")
NEUTRAL_OUT = os.path.join(HERE, "data", "aa_sp_neutral.out")


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


class MullikenChargeTests(unittest.TestCase):
    def test_closed_shell_rows(self):
        charges = parser.parse_mulliken_charges(MULLIKEN_CLOSED)
        self.assertEqual([c.symbol for c in charges], ["O", "H", "H"])
        self.assertAlmostEqual(charges[0].charge, -0.293606, places=6)

    def test_open_shell_rows_give_the_charge_not_the_spin(self):
        charges = parser.parse_mulliken_charges(MULLIKEN_OPEN)
        self.assertEqual([c.symbol for c in charges], ["O", "O"])
        self.assertAlmostEqual(charges[0].charge, 0.0, places=6)

    def test_absent_table_is_none(self):
        self.assertIsNone(parser.parse_mulliken_charges("no table here"))

    def test_his_real_open_shell_outputs_give_their_charges(self):
        """The three runs he sent: closed-shell neutral, doublet cation and anion."""
        neutral = parser.parse_mulliken_charges(read(NEUTRAL_OUT))
        cation = parser.parse_mulliken_charges(read(CATION_OUT))
        anion = parser.parse_mulliken_charges(read(ANION_OUT))
        for charges in (neutral, cation, anion):
            self.assertEqual(len(charges), 20)
        self.assertEqual([c.symbol for c in neutral], [c.symbol for c in cation])
        self.assertEqual([c.symbol for c in neutral], [c.symbol for c in anion])
        # The row is "  0 N :   -0.362745    0.179636": the charge is the
        # first number and 0.179636 is the spin population.
        self.assertAlmostEqual(cation[0].charge, -0.362745, places=6)
        self.assertAlmostEqual(anion[0].charge, -0.407352, places=6)
        # Each state's charges sum to its own total charge.
        self.assertAlmostEqual(sum(c.charge for c in neutral), 0.0, places=4)
        self.assertAlmostEqual(sum(c.charge for c in cation), 1.0, places=4)
        self.assertAlmostEqual(sum(c.charge for c in anion), -1.0, places=4)
        self.assertEqual(parser.parse_charge_multiplicity(read(CATION_OUT)), (1, 2))
        self.assertEqual(parser.parse_charge_multiplicity(read(ANION_OUT)), (-1, 2))


class TerminationTests(unittest.TestCase):
    def test_normal_banner_is_found(self):
        self.assertTrue(parser.parse_terminated_normally(TERMINATION_OK))

    def test_no_banner_when_absent(self):
        self.assertFalse(parser.parse_terminated_normally(TERMINATION_FAIL))

    def test_error_line_is_reported(self):
        line = parser.parse_error_termination(TERMINATION_FAIL)
        self.assertIsNotNone(line)
        self.assertIn("error termination in SCF", line)

    def test_no_error_line_in_a_clean_run(self):
        self.assertIsNone(parser.parse_error_termination(TERMINATION_OK))


class FinalEnergyTests(unittest.TestCase):
    def test_last_energy_wins(self):
        self.assertAlmostEqual(
            parser.parse_final_energy_eh(ENERGY_TWICE), -76.321663220782, places=9
        )

    def test_missing_energy_is_none(self):
        self.assertIsNone(parser.parse_final_energy_eh(TERMINATION_FAIL))

    def test_kcal_conversion_of_the_same_number(self):
        summary = parser.summarize(ENERGY_TWICE)
        expected = -76.321663220782 * parser.EH_TO_KCAL_MOL
        self.assertAlmostEqual(summary.energy_kcal, expected, places=6)


class ScfTests(unittest.TestCase):
    def test_converged_with_cycle_count(self):
        info = parser.parse_scf(SCF_BLOCK)
        self.assertTrue(info.converged)
        self.assertEqual(info.cycles, 11)
        self.assertIn("11 cycles", info.detail)

    def test_not_converged(self):
        info = parser.parse_scf("SCF NOT CONVERGED AFTER 125 CYCLES")
        self.assertFalse(info.converged)
        self.assertIsNone(info.cycles)

    def test_absent(self):
        info = parser.parse_scf("nothing here")
        self.assertIsNone(info.converged)
        self.assertIn("not reported", info.detail)


class WallTimeTests(unittest.TestCase):
    def test_parsed_to_seconds(self):
        wall = parser.parse_wall_time(TERMINATION_OK)
        self.assertIsNotNone(wall)
        self.assertAlmostEqual(wall.total_seconds, 62.496, places=3)
        self.assertEqual(wall.as_text(), "62.496 s")

    def test_absent(self):
        self.assertIsNone(parser.parse_wall_time("no timing line"))


class OrbitalTests(unittest.TestCase):
    def test_rows_are_read(self):
        rows = parser.parse_orbital_energies(ORBITAL_BLOCK)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], (3, 2.0, -0.362267, -9.8578))

    def test_gap_from_printed_orbitals(self):
        gap = parser.parse_homo_lumo_gap(ORBITAL_BLOCK)
        self.assertIsNotNone(gap)
        self.assertAlmostEqual(gap.eh, 0.049987 - (-0.288390), places=6)
        self.assertAlmostEqual(gap.ev, 1.3602 - (-7.8475), places=4)

    def test_gap_absent_without_a_table(self):
        self.assertIsNone(parser.parse_homo_lumo_gap(TERMINATION_OK))

    def test_gap_absent_for_open_shell(self):
        self.assertIsNone(parser.parse_homo_lumo_gap(ORBITAL_BLOCK_OPEN_SHELL))
        summary = parser.summarize(ORBITAL_BLOCK_OPEN_SHELL)
        self.assertIn("per spin", summary.gap_reason)


class FinalGeometryTests(unittest.TestCase):
    """The final geometry is matched to the geometry the run started from."""

    FULL = ("CARTESIAN COORDINATES (ANGSTROEM)\n"
            "----------------------------------\n"
            "  C      0.000000     1.396000     0.000000\n"
            "  C      1.209000     0.698000     0.000000\n"
            "  H      0.000000     2.479000     0.000000\n\n")
    FRAGMENT = ("CARTESIAN COORDINATES (ANGSTROEM)\n"
                "----------------------------------\n"
                "  C      0.000000     1.400000     0.010000\n\n")

    def test_the_last_matching_block_is_the_one_chosen(self):
        text = self.FULL + "a section\n" + self.FRAGMENT
        atoms, problem = parser.pick_run_geometry(text, ["C", "C", "H"])
        self.assertEqual(problem, "")
        self.assertEqual([atom.symbol for atom in atoms], ["C", "C", "H"])
        self.assertAlmostEqual(atoms[0].y, 1.396, places=3)

    def test_a_trailing_fragment_never_wins_when_nothing_is_loaded(self):
        # The first block is the geometry the run started from, so the trailing
        # displaced atom is not the run's geometry and is not drawn.
        text = self.FULL + self.FRAGMENT
        atoms, problem = parser.pick_run_geometry(text)
        self.assertEqual(problem, "")
        self.assertEqual([atom.symbol for atom in atoms], ["C", "C", "H"])

    def test_the_last_block_matching_the_first_is_the_final_geometry(self):
        moved = self.FULL.replace("1.396000", "1.500000")
        atoms, problem = parser.pick_run_geometry(self.FULL + moved + self.FRAGMENT)
        self.assertEqual(problem, "")
        self.assertEqual(len(atoms), 3)
        self.assertAlmostEqual(atoms[0].y, 1.500, places=3)

    def test_every_block_is_listed_in_order(self):
        blocks = parser.parse_geometry_blocks(self.FULL + self.FRAGMENT)
        self.assertEqual([len(block) for block in blocks], [3, 1])

    def test_an_output_about_another_molecule_says_so(self):
        """The file wins, but the caller is told: a table that quietly becomes
        a different molecule is how the next job is set up for the wrong one."""
        atoms, problem = parser.pick_run_geometry(self.FULL, ["C", "C", "O"])
        self.assertEqual([atom.symbol for atom in atoms], ["C", "C", "H"])
        self.assertIn("another molecule", problem)
        self.assertIn("C2H (3 atoms)", problem)
        self.assertIn("C2O (3 atoms)", problem)

    def test_the_same_molecule_says_nothing(self):
        atoms, problem = parser.pick_run_geometry(self.FULL, ["C", "C", "H"])
        self.assertEqual(problem, "")
        self.assertEqual(len(atoms), 3)

    def test_a_different_molecule_still_gets_the_runs_own_geometry(self):
        # Two blocks, the second one moved: the final geometry is still chosen
        # by the run's own element sequence, not by the table on screen.
        moved = self.FULL.replace("1.396000", "1.500000")
        atoms, problem = parser.pick_run_geometry(self.FULL + moved, ["C", "C", "O"])
        self.assertIn("another molecule", problem)
        self.assertAlmostEqual(atoms[0].y, 1.500, places=3)



class MultiBlockOrbitalTests(unittest.TestCase):
    """A run that optimises prints one ORBITAL ENERGIES block per geometry.

    The numbers that matter are the ones from the geometry the run ended on: the
    last block before the vibrational section, because a numerical frequency
    calculation prints a whole SCF at every displaced geometry after it. Before
    this, every block was merged with the first one winning, so a LUMO that
    crossed zero during the optimisation was read at its starting value.
    """

    def block(self, lumo_eh: float, lumo_ev: float, homos=(2.0, -0.253686, -6.9032)):
        rows = ["----------------", "ORBITAL ENERGIES", "----------------", "",
                "  NO   OCC          E(Eh)            E(eV)"]
        energies = {0: (2.0, -19.114098, -520.1211), 20: homos,
                    21: (0.0, lumo_eh, lumo_ev), 22: (0.0, 0.031201, 0.8490)}
        for index in sorted(energies):
            occupancy, eh, ev = energies[index]
            rows.append(f"{index:4d} {occupancy:7.4f} {eh:15.6f} {ev:15.4f}")
        rows.append("")
        rows.append("*Only the first 10 virtual orbitals were printed.")
        rows.append("")
        return "\n".join(rows)

    def text(self, last_lumo=0.003302, last_ev=0.0898, after_vibrations=None):
        parts = [
            "CARTESIAN COORDINATES (ANGSTROEM)",
            "  C 0.0 0.0 0.0",
            "",
            self.block(-0.003302, -0.0898),
            "FINAL SINGLE POINT ENERGY     -231.842432804",
            "",
            "CARTESIAN COORDINATES (ANGSTROEM)",
            "  C 0.0 0.0 0.1",
            "",
            self.block(last_lumo, last_ev),
            "FINAL SINGLE POINT ENERGY     -231.849999999",
            "",
        ]
        if after_vibrations is not None:
            parts.extend([
                "-----------------------",
                "VIBRATIONAL FREQUENCIES",
                "-----------------------",
                "",
                self.block(*after_vibrations),
                "",
            ])
        return "\n".join(parts)

    def test_the_last_block_before_the_vibrations_is_the_one_read(self):
        text = self.text()
        tables = parser.parse_orbital_tables(text)
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].blocks, 2)
        self.assertAlmostEqual(tables[0].lumo()[2], 0.003302, places=6)

    def test_the_gap_and_the_mo_table_read_the_same_rows(self):
        from orca_workbench import analysis

        text = self.text()
        gap = parser.parse_homo_lumo_gap(text)
        table = parser.parse_orbital_tables(text)[0]
        homo, lumo = analysis.mo_energy(text).orbital_payload
        self.assertAlmostEqual(gap.eh, lumo.energy_eh - homo.energy_eh, places=9)
        self.assertAlmostEqual(gap.eh, 0.256988, places=6)
        self.assertAlmostEqual(gap.ev, 6.9928, places=3)
        self.assertEqual(homo.index, table.homo()[0])
        self.assertEqual(lumo.index, table.lumo()[0])

    def test_the_source_says_which_block(self):
        text = self.text()
        gap = parser.parse_homo_lumo_gap(text)
        self.assertIn("the last of 2 ORBITAL ENERGIES blocks", gap.source)
        single = self.block(-0.003302, -0.0898)
        alone = parser.parse_homo_lumo_gap(single)
        self.assertIn("the only ORBITAL ENERGIES block", alone.source)

    def test_a_table_after_the_vibrational_section_is_ignored(self):
        # A numerical Hessian prints an SCF at every displaced geometry; none of
        # them is the geometry the run ended on.
        text = self.text(after_vibrations=(0.05, 1.3600))
        table = parser.parse_orbital_tables(text)[0]
        self.assertAlmostEqual(table.lumo()[2], 0.003302, places=6)
        self.assertAlmostEqual(parser.parse_homo_lumo_gap(text).ev, 6.9928, places=3)

    def test_a_fractional_occupation_is_read_one_way(self):
        # One rule everywhere: more than half an electron is occupied. A row
        # with 0.2 is empty for the gap and for the MO table's role column.
        from orca_workbench import analysis

        rows = self.block(-0.003302, -0.0898).replace(
            f"{21:4d}   0.0000      -0.003302        -0.0898",
            f"{21:4d}   0.2000      -0.003302        -0.0898",
        )
        table = parser.parse_orbital_tables(rows)[0]
        self.assertEqual(table.homo()[0], 20)
        self.assertEqual(table.lumo()[0], 21)
        section = analysis.mo_energy(rows)
        roles = {row[0]: row[4] for row in section.rows}
        self.assertEqual(roles["20"], "HOMO")
        self.assertEqual(roles["21"], "LUMO")
        self.assertAlmostEqual(parser.parse_homo_lumo_gap(rows).ev, 6.8134, places=3)

class HisSinglePointOutputTests(unittest.TestCase):
    """His own Benzene single point: the output that drew a single atom.

    It prints the geometry twice, first in Angstrom and then in A.U. with an
    atom number, ZA, the fragment and the mass in front of the coordinates,
    and every row is followed by a blank line. The Angstrom block read as one
    atom because the blank line ended it; the A.U. block is the same twelve
    atoms in other units, not a second geometry.
    """

    NAME = "benzene_esd_3_spectrum.out"

    def read(self) -> str:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", self.NAME)
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()

    def test_the_two_blocks_are_one_geometry_not_two(self):
        blocks = parser.parse_geometry_blocks(self.read())
        self.assertEqual([len(block) for block in blocks], [12])

    def test_all_twelve_atoms_are_read(self):
        atoms, problem = parser.pick_run_geometry(self.read())
        self.assertEqual(problem, "")
        self.assertEqual(len(atoms), 12)
        self.assertEqual([atom.symbol for atom in atoms],
                         ["H", "C", "C", "H", "C", "H",
                          "C", "H", "C", "H", "C", "H"])
        self.assertAlmostEqual(atoms[0].x, -0.285065, places=6)
        self.assertAlmostEqual(atoms[0].z, 1.747753, places=6)

    def test_a_blank_line_between_rows_does_not_end_a_block(self):
        text = ("CARTESIAN COORDINATES (ANGSTROEM)\n"
                "------------------------------\n"
                "  C    0.000000   1.396000   0.000000\n\n"
                "  H    0.000000   2.479000   0.000000\n\n"
                "another section\n")
        blocks = parser.parse_geometry_blocks(text)
        self.assertEqual([len(block) for block in blocks], [2])

    def test_a_file_with_only_an_au_block_is_read_in_angstrom(self):
        text = ("CARTESIAN COORDINATES (A.U.)\n"
                "----------------------------\n"
                "  NO LB      ZA    FRAG     MASS         X           Y           Z\n"
                "   0 C     6.0000    0    12.011    0.000000    0.000000    0.000000\n"
                "   1 H     1.0000    0     1.008    1.889726    0.000000    0.000000\n")
        atoms = parser.parse_cartesian_coordinates(text)
        self.assertEqual([atom.symbol for atom in atoms], ["C", "H"])
        self.assertAlmostEqual(atoms[1].x, 1.0, places=6)


class RealOrbitalTableTests(unittest.TestCase):
    """The three real outputs: what the table says is what the parser says."""

    def read(self, name: str) -> str:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", name)
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()

    def test_neutral_table_gives_the_printed_homo_and_lumo(self):
        tables = parser.parse_orbital_tables(self.read("aa_sp_neutral.out"))
        self.assertEqual([table.spin for table in tables], ["restricted"])
        table = tables[0]
        homo, lumo = table.homo(), table.lumo()
        self.assertEqual(homo[0], 40)
        self.assertEqual(homo[1], 2.0)
        self.assertAlmostEqual(homo[2], -0.233311, places=6)
        self.assertAlmostEqual(homo[3], -6.3487, places=4)
        self.assertEqual(lumo[0], 41)
        self.assertEqual(lumo[1], 0.0)
        self.assertAlmostEqual(lumo[3], -0.4316, places=4)
        self.assertAlmostEqual(table.gap_ev(), 5.9171, places=4)
        gap = parser.parse_homo_lumo_gap(self.read("aa_sp_neutral.out"))
        self.assertAlmostEqual(gap.ev, 5.9171, places=4)

    def test_an_unrestricted_run_keeps_its_two_spins_apart(self):
        tables = parser.parse_orbital_tables(self.read("aa_sp_cat.out"))
        self.assertEqual([table.spin for table in tables], ["alpha", "beta"])
        alpha, beta = tables
        self.assertEqual(alpha.label, "SPIN UP")
        self.assertEqual(beta.label, "SPIN DOWN")
        homo, lumo = alpha.homo(), alpha.lumo()
        self.assertEqual((homo[0], lumo[0]), (40, 41))
        self.assertAlmostEqual(homo[3], -11.9133, places=4)
        self.assertAlmostEqual(lumo[3], -5.4635, places=4)
        self.assertAlmostEqual(alpha.gap_ev(), 6.4498, places=4)
        # The two blocks are different levels, not one mixed list.
        self.assertNotAlmostEqual(beta.homo()[3], homo[3], places=3)
        self.assertIsNone(parser.parse_homo_lumo_gap(self.read("aa_sp_cat.out")))

    def test_a_positive_homo_is_a_real_anion_and_is_kept(self):
        tables = parser.parse_orbital_tables(self.read("aa_sp_an.out"))
        alpha = tables[0]
        homo, lumo = alpha.homo(), alpha.lumo()
        self.assertEqual((homo[0], lumo[0]), (41, 42))
        self.assertAlmostEqual(homo[3], 2.8024, places=4)
        self.assertAlmostEqual(lumo[3], 3.8697, places=4)
        self.assertAlmostEqual(alpha.gap_ev(), 1.0673, places=4)


class SummarizeTests(unittest.TestCase):
    def test_clean_run_has_every_value(self):
        summary = parser.summarize(TERMINATION_OK + SCF_BLOCK + ORBITAL_BLOCK + ENERGY_TWICE)
        self.assertTrue(summary.terminated_normally)
        self.assertAlmostEqual(summary.final_energy_eh, -76.321663220782, places=9)
        self.assertTrue(summary.scf.converged)
        self.assertEqual(summary.scf.cycles, 11)
        self.assertIsNotNone(summary.gap)
        self.assertAlmostEqual(summary.wall_time.total_seconds, 62.496, places=3)

    def test_failed_run_reports_nothing_invented(self):
        summary = parser.summarize(TERMINATION_FAIL)
        self.assertFalse(summary.terminated_normally)
        self.assertIsNone(summary.final_energy_eh)
        self.assertIsNone(summary.energy_kcal)
        self.assertIsNone(summary.gap)
        self.assertIsNone(summary.wall_time)
        self.assertIsNotNone(summary.error_line)

    def test_empty_text(self):
        summary = parser.summarize("")
        self.assertFalse(summary.terminated_normally)
        self.assertIsNone(summary.final_energy_eh)


class GeometryTests(unittest.TestCase):
    def test_xyz_file(self):
        with open(WATER_XYZ, "r", encoding="utf-8") as handle:
            atoms = parse_geometry(handle.read())
        self.assertEqual(len(atoms), 3)
        self.assertEqual(atoms[0].symbol, "O")
        self.assertAlmostEqual(atoms[1].y, 0.7572)

    def test_bare_lines_and_orca_star(self):
        atoms = parse_geometry("* xyz 0 1\nO 0 0 0.1173\nH 0 0.7572 -0.4692\n*\n")
        self.assertEqual(len(atoms), 2)
        self.assertEqual(atoms[0].symbol, "O")

    def test_lowercase_symbols_are_normalised(self):
        atoms = parse_geometry("cl 0 0 0\nna 0 0 2.3")
        self.assertEqual([atom.symbol for atom in atoms], ["Cl", "Na"])

    def test_count_mismatch_is_an_error(self):
        with self.assertRaises(GeometryError):
            parse_geometry("4\ncomment\nO 0 0 0\nH 0 0 1\n")

    def test_unknown_symbol_is_an_error(self):
        with self.assertRaises(GeometryError):
            parse_geometry("O 0 0 0\nXx 0 0 1\n")

    def test_empty_text_is_an_error(self):
        with self.assertRaises(GeometryError):
            parse_geometry("   ")


class InputFileTests(unittest.TestCase):
    def setUp(self):
        self.atoms = [
            Atom("O", 0.0, 0.0, 0.1173),
            Atom("H", 0.0, 0.7572, -0.4692),
            Atom("H", 0.0, -0.7572, -0.4692),
        ]

    def test_keyword_line_and_block(self):
        job = SinglePointJob(
            method="PBE0", basis="def2-TZVP", charge=0, multiplicity=1,
            extra_keywords="TightSCF  RIJCOSX", atoms=self.atoms,
        )
        text = job.input_text()
        self.assertTrue(text.startswith("! PBE0 def2-TZVP TightSCF RIJCOSX\n"))
        self.assertIn("* xyz 0 1\n", text)
        self.assertTrue(text.rstrip().endswith("*"))
        self.assertEqual(text.count("\n"), 7)  # keyword, blank, xyz, 3 atoms, star

    def test_empty_extra_keywords_add_nothing(self):
        job = SinglePointJob(atoms=self.atoms)
        self.assertEqual(job.keyword_line(), "! B3LYP def2-SVP")

    def test_charge_and_multiplicity_are_written(self):
        job = SinglePointJob(charge=-1, multiplicity=2, atoms=self.atoms)
        self.assertIn("* xyz -1 2", job.input_text())

    def test_water_closed_shell_is_allowed(self):
        SinglePointJob(charge=0, multiplicity=1, atoms=self.atoms).input_text()

    def test_a_doublet_with_nine_electrons_is_allowed(self):
        oh = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692)]
        SinglePointJob(charge=0, multiplicity=2, atoms=oh).input_text()

    def test_parity_mismatch_is_refused(self):
        # 10 electrons (water) cannot have a multiplicity of 2.
        with self.assertRaises(InputError):
            SinglePointJob(charge=0, multiplicity=2, atoms=self.atoms).input_text()

    def test_one_electron_must_be_a_doublet(self):
        with self.assertRaises(InputError):
            SinglePointJob(charge=0, multiplicity=1, atoms=[Atom("H", 0, 0, 0)]).input_text()

    def test_no_atoms_is_refused(self):
        with self.assertRaises(InputError):
            SinglePointJob(atoms=[]).input_text()

    def test_empty_method_is_refused(self):
        with self.assertRaises(InputError):
            SinglePointJob(method=" ", atoms=self.atoms).input_text()

    def test_impossible_charge_is_refused(self):
        with self.assertRaises(InputError):
            SinglePointJob(charge=9, atoms=self.atoms).input_text()


class StubOutputTests(unittest.TestCase):
    """The stub really runs, and its output parses as a finished water job."""

    def test_stub_run_parses(self):
        with tempfile.TemporaryDirectory() as folder:
            input_path = os.path.join(folder, "water_sp.inp")
            with open(input_path, "w", encoding="utf-8") as handle:
                handle.write("! B3LYP def2-SVP\n\n* xyz 0 1\nO 0 0 0.1173\n*\n")
            env = dict(os.environ, STUB_ORCA_DELAY="0")
            completed = subprocess.run(
                [sys.executable, STUB, input_path],
                capture_output=True, text=True, env=env, timeout=120,
            )
        self.assertEqual(completed.returncode, 0)
        summary = parser.summarize(completed.stdout)
        self.assertTrue(summary.terminated_normally)
        self.assertAlmostEqual(summary.final_energy_eh, -76.321663220782, places=9)
        self.assertEqual(summary.scf.cycles, 11)
        self.assertIsNotNone(summary.gap)
        self.assertAlmostEqual(summary.gap.ev, 9.2077, places=4)
        self.assertAlmostEqual(summary.wall_time.total_seconds, 12.345, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class LastTableTests(unittest.TestCase):
    """The table that describes the geometry the run converged to."""

    FIRST = """ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
State   Energy    Wavelength   fosc
        (cm-1)      (nm)
   0       0.0        0.1   0.000000
"""

    LAST = """ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
   Transition      Energy     Energy  Wavelength   fosc
                   (cm-1)      (eV)      (nm)
   1-1A  ->  1-1A   5.232648   42204.2   236.9   0.000000039
   1-1A  ->  2-1A   6.398577   51607.6   193.8   0.412345678
"""

    def test_the_last_table_wins(self):
        states = parser.parse_tddft_states(self.FIRST + self.LAST)
        self.assertEqual(len(states), 2)
        self.assertAlmostEqual(states[0].energy_cm, 42204.2)
        self.assertAlmostEqual(states[0].energy_ev, 5.232648)
        self.assertAlmostEqual(states[0].wavelength_nm, 236.9)
        self.assertAlmostEqual(states[0].fosc, 0.000000039)

    def test_the_columns_are_told_apart_by_their_size_not_their_order(self):
        # ORCA has printed the pair the other way round as well.
        swapped = self.LAST.replace("5.232648   42204.2", "42204.2   5.232648")
        states = parser.parse_tddft_states(swapped)
        self.assertAlmostEqual(states[0].energy_cm, 42204.2)
        self.assertAlmostEqual(states[0].energy_ev, 5.232648)

    def test_the_excited_state_block_is_the_fallback(self):
        text = ("TD-DFT/TDA EXCITED STATES (SINGLETS)\n"
                "STATE  1:  E=   0.192321 au      5.2334 eV    42208.5 cm**-1\n")
        states = parser.parse_tddft_states(text)
        self.assertEqual(len(states), 1)
        self.assertAlmostEqual(states[0].energy_cm, 42208.5)
        self.assertAlmostEqual(states[0].energy_ev, 5.2334)

