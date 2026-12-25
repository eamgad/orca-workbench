"""Tests for the job-type table and the input each one writes.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from orca_workbench.geometry import Atom  # noqa: E402
from orca_workbench.jobtypes import (  # noqa: E402
    JOB_TYPES,
    MULTISCALE_LEVELS,
    NOT_GROUNDED,
    READY,
    JobOptions,
    blocks_for,
    input_text,
    job_type,
    keyword_line,
    esd_chain_roles,
    esd_chain_same_level,
    esd_chain_spectrum_input,
    esd_chain_step_input,
    logp_inputs,
    logp_same_level,
    qm_atom_expression,
)
from orca_workbench.orca_input import InputError  # noqa: E402

WATER = [
    Atom("O", 0.0, 0.0, 0.1173),
    Atom("H", 0.0, 0.7572, -0.4692),
    Atom("H", 0.0, -0.7572, -0.4692),
]


def hessian_file(name: str = "job.hess", atoms: int = 3) -> str:
    """A real ORCA Hessian file on disk, for the inputs that are given one.

    The input builder reads the Hessian it is handed - it has to be there, look
    like an ORCA Hessian and be for this many atoms - so a made-up path is a
    refusal now, not a string.
    """
    folder = tempfile.mkdtemp(prefix="wb-hess-")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("$orca_hessian_file\n\n$atoms\n  %d\n" % atoms)
        for _ in range(atoms):
            handle.write("  O   0.000000   0.000000   0.117300\n")
        handle.write("$hessian\n  %d\n" % (9 * atoms * atoms))
    return path


class ScanInputTests(unittest.TestCase):
    """The exact text the four scan entries write, against the ORCA 7.0 manual.

    4.2 writes a scan as a %geom block with a "scan" sub-block and the
    coordinate on its own line; 2.3.3's Table 2.4 has no Scan simple keyword, so
    the unrelaxed run type is RunTyp Scan in %method (Table 2.5). ScanTS is a
    simple keyword, as the manual's own 4.3 examples write it.
    """

    WATER = WATER

    GEOM = ("%geom\n"
            "  scan\n"
            "    B 0 1 = 1.35, 1.10, 12\n"
            "  end\n"
            "end\n")

    def text(self, key: str) -> str:
        return input_text(job_type(key), "B3LYP", "def2-SVP", "", 0, 1,
                          self.WATER,
                          JobOptions(scan_coordinate="B 0 1 = 1.35, 1.10, 12"))

    def test_a_relaxed_scan_is_opt_plus_a_geom_scan(self):
        text = self.text("relaxed_scan")
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt\n\n"))
        self.assertIn(self.GEOM, text)
        self.assertNotIn("%method", text)

    def test_an_unrelaxed_scan_asks_for_the_run_type_in_method(self):
        text = self.text("unrelaxed_scan")
        self.assertTrue(text.startswith("! B3LYP def2-SVP\n\n%method\n"))
        self.assertIn("%method\n  RunTyp Scan\nend\n", text)
        self.assertIn(self.GEOM, text)
        self.assertNotIn("! B3LYP def2-SVP Scan", text)

    def test_scants_is_the_simple_keyword_the_manual_writes(self):
        text = self.text("scants")
        self.assertTrue(text.startswith("! B3LYP def2-SVP ScanTS\n"))
        self.assertIn(self.GEOM, text)
        self.assertNotIn("%method", text)

    def test_scants_freq_adds_the_frequencies(self):
        text = self.text("scants_freq")
        self.assertTrue(text.startswith("! B3LYP def2-SVP ScanTS Freq\n"))
        self.assertIn(self.GEOM, text)



class HessianFileTests(unittest.TestCase):
    """A Hessian the job is handed is read, and only what is provably wrong is
    refused: a file that is not there, is not a file, is not an ORCA Hessian,
    or is for a different number of atoms than the geometry on screen.

    Which geometry, method and basis wrote it cannot be read out of the file, so
    that is not claimed.
    """

    def options(self, path, key="gs_hessian"):
        return JobOptions(**{key: path})

    def test_a_hessian_that_is_not_there_is_refused(self):
        missing = os.path.join(tempfile.mkdtemp(prefix="wb-hess-"), "never.hess")
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"),
                       JobOptions(gs_hessian=missing,
                                  es_hessian=hessian_file("es.hess")), 3)
        message = str(caught.exception)
        self.assertIn("The ground-state Hessian is not there", message)
        self.assertIn(missing, message)
        self.assertIn(".hess file a Hessian run wrote", message)

    def test_a_folder_is_not_a_hessian(self):
        folder = tempfile.mkdtemp(prefix="wb-hess-")
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"),
                       JobOptions(gs_hessian=folder,
                                  es_hessian=hessian_file("es.hess")), 3)
        self.assertIn("is not a file", str(caught.exception))

    def test_a_file_that_is_not_an_orca_hessian_is_refused(self):
        folder = tempfile.mkdtemp(prefix="wb-hess-")
        path = os.path.join(folder, "output.out")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("CARTESIAN COORDINATES (ANGSTROEM)\n")
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"),
                       JobOptions(gs_hessian=path,
                                  es_hessian=hessian_file("es.hess")), 3)
        message = str(caught.exception)
        self.assertIn("is not an ORCA Hessian file", message)
        self.assertIn("$orca_hessian_file", message)

    def test_a_hessian_for_another_number_of_atoms_is_refused(self):
        four = hessian_file("benzene.hess", atoms=4)
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"),
                       JobOptions(gs_hessian=four,
                                  es_hessian=hessian_file("es.hess")), 3)
        message = str(caught.exception)
        self.assertIn("is a Hessian for 4 atoms", message)
        self.assertIn("this geometry has 3", message)

    def test_the_atom_count_is_read_without_an_atoms_block(self):
        folder = tempfile.mkdtemp(prefix="wb-hess-")
        path = os.path.join(folder, "bare.hess")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("$orca_hessian_file\n\n$hessian\n81\n")
        blocks = blocks_for(job_type("esd_absorption"),
                            JobOptions(gs_hessian=path,
                                       es_hessian=hessian_file("es.hess")), 3)
        self.assertIn(f'  GSHESSIAN "{path}"', blocks)

    def test_the_chain_does_not_refuse_a_hessian_it_will_write_itself(self):
        """The spectrum step is written before the step before it has run."""
        text = esd_chain_spectrum_input(
            "absorption", "B3LYP", "def2-SVP", "", 0, 1, WATER,
            JobOptions(roots=3),
            {"s0": "/somewhere/never_written_s0.hess",
             "s1": "/somewhere/never_written_s1.hess"},
        )
        self.assertIn('GSHESSIAN "/somewhere/never_written_s0.hess"', text)


class ScanCoordinateTests(unittest.TestCase):
    """The scan line is parsed, and what ORCA cannot read is refused with the
    atom and the way out, as the QM layer already does."""

    def scan(self, coordinate, atom_count=3):
        return blocks_for(job_type("relaxed_scan"),
                          JobOptions(scan_coordinate=coordinate), atom_count)

    def test_an_atom_past_the_end_of_the_geometry_is_refused(self):
        with self.assertRaises(InputError) as caught:
            self.scan("B 0 3 = 1.35, 1.10, 12")
        message = str(caught.exception)
        self.assertIn("names atom 4", message)
        self.assertIn("the geometry has 3 atom(s)", message)
        self.assertIn("the last one is 2", message)

    def test_a_word_where_an_atom_number_goes_is_refused(self):
        with self.assertRaises(InputError) as caught:
            self.scan("B 0 one = 1.35, 1.10, 12")
        self.assertIn("'one' is not one", str(caught.exception))

    def test_the_wrong_number_of_atoms_for_the_kind_is_refused(self):
        with self.assertRaises(InputError) as caught:
            self.scan("B 0 1 2 = 1.35, 1.10, 12")
        self.assertIn("A bond scan names 2 atoms", str(caught.exception))
        with self.assertRaises(InputError) as caught:
            self.scan("A 0 1 = 140, 100, 5")
        self.assertIn("An angle scan names 3 atoms", str(caught.exception))
        with self.assertRaises(InputError) as caught:
            self.scan("D 0 1 2 = 0.0, 180.0, 19")
        self.assertIn("A dihedral scan names 4 atoms", str(caught.exception))

    def test_a_value_that_is_not_a_number_is_refused(self):
        with self.assertRaises(InputError) as caught:
            self.scan("B 0 1 = 1.35, banana, 12")
        self.assertIn("'banana' is not", str(caught.exception))

    def test_a_fractional_number_of_steps_is_refused(self):
        with self.assertRaises(InputError) as caught:
            self.scan("B 0 1 = 1.35, 1.10, 12.5")
        self.assertIn("not a whole number of them", str(caught.exception))

    def test_a_gic_scan_is_not_checked_against_the_atoms(self):
        # A G line names the coordinate ADD_GIC defines, not an atom.
        blocks = self.scan("G 0 = -1.70, 1.70, 35")
        self.assertIn("    G 0 = -1.70, 1.70, 35", blocks)

    def test_a_scan_that_is_right_still_passes(self):
        blocks = self.scan("B 0 1 = 1.35, 1.10, 12")
        self.assertEqual(
            blocks, ["%geom", "  scan", "    B 0 1 = 1.35, 1.10, 12", "  end", "end"]
        )

class BlockOrderTests(unittest.TestCase):
    """ORCA reads %eprnmr only after the coordinates; every other block before.

    ORCA 7 stops an NMR job with "[EPRNMR] block: nuclear properties are
    requested but no coordinates have been read!" when the block comes first,
    because it selects nuclei by element and has nothing to match yet.
    """

    def options_for(self, key: str) -> JobOptions:
        options = JobOptions()
        if key in ("relaxed_scan", "unrelaxed_scan", "scants", "scants_freq"):
            options.scan_coordinate = "B 0 1 = 1.35, 1.10, 12"
        if key.startswith("esd_"):
            options.gs_hessian = hessian_file("gs.hess")
            options.es_hessian = hessian_file("es.hess")
            options.ts_hessian = hessian_file("ts.hess")
            options.isc_i_hessian = hessian_file("i.hess")
            options.isc_f_hessian = hessian_file("f.hess")
            options.socme_re = "0.0"
            options.socme_im = "1.45e-5"
            options.dele = "2500"
        if key == "oniom2":
            options.qm_atoms = [0, 1]
        return options

    def nmr_input(self) -> str:
        return input_text(job_type("nmr"), "PBE", "def2-SVP", "D4", 0, 1, WATER,
                          JobOptions(nuclei=["all H { shift }", "all C { shift }"]))

    def test_the_coordinates_come_before_the_eprnmr_block(self):
        lines = self.nmr_input().splitlines()
        start = lines.index("* xyz 0 1")
        closing = lines.index("*", start + 1)
        block = lines.index("%eprnmr")
        end = lines.index("end", block)
        self.assertLess(start, closing)
        self.assertLess(closing, block)
        self.assertEqual([line.split()[0] for line in lines[start + 1:closing]],
                         ["O", "H", "H"])
        self.assertEqual(lines[block + 1:end],
                         ["  Nuclei = all H { shift }", "  Nuclei = all C { shift }"])
        # The block closes the file: nothing follows its end.
        self.assertEqual(lines[end + 1:], [])
        # And nothing that ORCA reads early is left before the coordinates.
        self.assertEqual([line for line in lines[:start] if line.startswith("%")], [])

    def test_only_the_eprnmr_block_follows_the_coordinates(self):
        ready = [job for job in JOB_TYPES if job.status == READY]
        for job in ready:
            text = input_text(job, "PBE", "def2-SVP", "", 0, 1, WATER,
                              self.options_for(job.key))
            lines = text.splitlines()
            start = lines.index("* xyz 0 1")
            closing = lines.index("*", start + 1)
            after = [line for line in lines[closing + 1:] if line.startswith("%")]
            expected = ["%eprnmr"] if job.key == "nmr" else []
            self.assertEqual(after, expected, job.key)
            if expected:
                self.assertEqual(lines[-1], "end", job.key)

    def test_the_other_blocks_stay_before_the_coordinates(self):
        for key in ("tddft_absorption", "optts_freq_irc", "oniom2"):
            text = input_text(job_type(key), "PBE", "def2-SVP", "", 0, 1, WATER,
                              self.options_for(key))
            lines = text.splitlines()
            start = lines.index("* xyz 0 1")
            blocks = [line for line in lines if line.startswith("%")]
            self.assertTrue(blocks, key)
            for line in blocks:
                self.assertLess(lines.index(line), start, key)

    def test_the_input_is_still_plain_ascii(self):
        self.assertTrue(self.nmr_input().isascii())


class TableTests(unittest.TestCase):
    def test_every_job_type_has_a_unique_key(self):
        keys = [job.key for job in JOB_TYPES]
        self.assertEqual(len(keys), len(set(keys)))

    def test_the_users_list_is_all_present(self):
        labels = {job.label for job in JOB_TYPES}
        for expected in (
            "Single Point", "Optimization", "Frequency", "Opt + Freq",
            "OptTS + Freq", "IRC", "Freq + IRC", "OptTS + IRC",
            "OptTS + Freq + IRC", "NumFreq + Raman", "Relaxed Scan",
            "Unrelaxed Scan", "ScanTS", "ScanTS + Freq", "NMR Shielding",
            "TDDFT Absorption", "TDDFT Fluorescence / S1 Opt",
            "ESD: S0 Opt + Hess", "ESD: S1 Opt + Hess", "ESD: T1 Opt + Hess",
            "ESD Absorption (FC/HT)", "ESD Fluorescence (FC/HT)",
            "ESD Phosphorescence (FC/HT + SOC)", "ESD Intersystem Crossing (ISC)",
            "Multiscale QM/XTB (ONIOM2)",
        ):
            self.assertIn(expected, labels)

    def test_every_job_type_says_where_it_came_from_or_why_not(self):
        for job in JOB_TYPES:
            if job.status == NOT_GROUNDED:
                self.assertTrue(job.reason, job.label)
            else:
                self.assertTrue(job.source, job.label)

    def test_unknown_key_is_refused(self):
        with self.assertRaises(InputError):
            job_type("no_such_job")


class KeywordLineTests(unittest.TestCase):
    def test_single_point_is_unchanged_from_stage_one(self):
        line = keyword_line(job_type("single_point"), "B3LYP", "def2-SVP")
        self.assertEqual(line, "! B3LYP def2-SVP")

    def test_optimisation(self):
        self.assertEqual(
            keyword_line(job_type("optimization"), "PBE0", "def2-TZVP"),
            "! PBE0 def2-TZVP Opt",
        )

    def test_opt_then_freq_keeps_orcas_order(self):
        self.assertEqual(
            keyword_line(job_type("opt_freq"), "B3LYP", "def2-SVP"),
            "! B3LYP def2-SVP Opt Freq",
        )

    def test_extra_keywords_come_last(self):
        self.assertEqual(
            keyword_line(job_type("frequency"), "B3LYP", "def2-SVP", "TightSCF RIJCOSX"),
            "! B3LYP def2-SVP Freq TightSCF RIJCOSX",
        )


class BlockTests(unittest.TestCase):
    def test_single_point_has_no_blocks(self):
        self.assertEqual(blocks_for(job_type("single_point")), [])

    def test_ts_search_asks_for_a_hessian(self):
        blocks = blocks_for(job_type("optts_freq"))
        self.assertEqual(blocks, ["%geom", "  Calc_Hess true", "end"])

    def test_relaxed_scan_writes_the_scan_block(self):
        options = JobOptions(scan_coordinate="B 0 1 = 1.35, 1.10, 12")
        blocks = blocks_for(job_type("relaxed_scan"), options)
        self.assertEqual(
            blocks, ["%geom", "  scan", "    B 0 1 = 1.35, 1.10, 12", "  end", "end"]
        )

    def test_a_scan_without_a_coordinate_is_refused(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("relaxed_scan"), JobOptions())
        self.assertIn("coordinate to scan", str(caught.exception))

    def test_a_bad_scan_coordinate_is_refused(self):
        with self.assertRaises(InputError):
            blocks_for(job_type("relaxed_scan"), JobOptions(scan_coordinate="X 0 1 = 1, 2, 3"))
        with self.assertRaises(InputError):
            blocks_for(job_type("relaxed_scan"), JobOptions(scan_coordinate="B 0 1"))

    def test_irc_both_is_the_default_and_writes_nothing(self):
        self.assertEqual(blocks_for(job_type("irc"), JobOptions(irc_direction="both")), [])

    def test_irc_forward_is_written(self):
        blocks = blocks_for(job_type("irc"), JobOptions(irc_direction="forward"))
        self.assertEqual(blocks, ["%irc", "  Direction forward", "end"])

    def test_a_bad_irc_direction_is_refused(self):
        with self.assertRaises(InputError):
            blocks_for(job_type("irc"), JobOptions(irc_direction="sideways"))

    def test_tddft_absorption_asks_for_roots_only(self):
        blocks = blocks_for(job_type("tddft_absorption"), JobOptions(roots=8))
        self.assertEqual(blocks, ["%tddft", "  NRoots 8", "end"])

    def test_tddft_s1_opt_names_the_root(self):
        blocks = blocks_for(
            job_type("tddft_fluorescence"), JobOptions(roots=8, excited_root=1)
        )
        self.assertEqual(blocks, ["%tddft", "  NRoots 8", "  IRoot 1", "end"])

    def test_nmr_writes_the_eprnmr_block(self):
        blocks = blocks_for(
            job_type("nmr"), JobOptions(nuclei=["all H { shift }", "all C { shift }"])
        )
        self.assertEqual(
            blocks,
            ["%eprnmr", "  Nuclei = all H { shift }", "  Nuclei = all C { shift }", "end"],
        )

    def test_a_bad_nmr_entry_is_refused(self):
        with self.assertRaises(InputError):
            blocks_for(job_type("nmr"), JobOptions(nuclei=["everything"]))
        with self.assertRaises(InputError):
            blocks_for(job_type("nmr"), JobOptions(nuclei=[""]))

    def test_an_nmr_entry_written_the_orca_way_is_normalised(self):
        blocks = blocks_for(
            job_type("nmr"), JobOptions(nuclei=["Nuclei = all H { shift }"])
        )
        self.assertIn("  Nuclei = all H { shift }", blocks)

    def test_an_isotope_entry_is_accepted(self):
        blocks = blocks_for(job_type("nmr"), JobOptions(nuclei=["13 C { shift }"]))
        self.assertIn("  Nuclei = 13 C { shift }", blocks)

    def test_every_job_type_says_where_it_comes_from(self):
        """Each entry names its manual section, and any that cannot be written
        says why rather than pretending to be ready."""
        for job in JOB_TYPES:
            self.assertTrue(job.source, job.label)
            if job.status == "ready":
                self.assertEqual(job.reason, "", job.label)
            else:
                self.assertEqual(job.status, "not-grounded", job.label)
                self.assertTrue(job.reason, job.label)
        self.assertEqual(len(JOB_TYPES), 28)

    def test_optical_rotation_is_listed_and_refused(self):
        """ORCA 7 has no optical rotation, so the window will not write one."""
        job = job_type("optical_rotation")
        self.assertEqual(job.label, "Optical Rotation / ORD")
        self.assertEqual(job.status, NOT_GROUNDED)
        self.assertIn("no optical-rotation", job.reason)
        with self.assertRaises(InputError) as caught:
            input_text(job, "B3LYP", "def2-SVP", "", 0, 1, WATER, JobOptions())
        self.assertIn("ORCA 7 cannot compute optical rotation", str(caught.exception))

    def test_the_unrelaxed_scan_carries_its_provenance(self):
        note = job_type("unrelaxed_scan").note
        self.assertIn("Table 2.4", note)
        self.assertIn("RunTyp Scan", note)
        self.assertIn("Scan", note)

    def test_esd_absorption_refuses_without_hessians(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"), JobOptions())
        self.assertIn("ground-state Hessian", str(caught.exception))

    def test_esd_absorption_refuses_without_the_excited_hessian(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("esd_absorption"),
                       JobOptions(gs_hessian=hessian_file("gs.hess")))
        self.assertIn("excited-state Hessian", str(caught.exception))

    def test_esd_phosphorescence_wants_the_triplet_hessian(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("esd_phosphorescence"),
                JobOptions(gs_hessian=hessian_file("gs.hess"),
                           es_hessian=hessian_file("s1.hess")),
            )
        self.assertIn("triplet Hessian", str(caught.exception))

    def test_isc_refuses_without_the_energy_gap(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("esd_isc"),
                JobOptions(isc_i_hessian=hessian_file("i.hess"),
                           isc_f_hessian=hessian_file("f.hess")),
            )
        self.assertIn("DELE", str(caught.exception))

    def test_isc_refuses_without_a_socme(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("esd_isc"),
                JobOptions(isc_i_hessian=hessian_file("i.hess"),
                           isc_f_hessian=hessian_file("f.hess"), dele="11548"),
            )
        self.assertIn("spin-orbit coupling", str(caught.exception))

    def test_oniom2_refuses_without_the_high_level_atoms(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("oniom2"), JobOptions())
        self.assertIn("high-level atoms", str(caught.exception))

    def test_oniom2_refuses_an_atom_the_geometry_does_not_have(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("oniom2"), JobOptions(qm_atoms=[0, 1, 7]), atom_count=3
            )
        self.assertIn("atom 8", str(caught.exception))

    def test_oniom2_custom_low_level_needs_its_keywords(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("oniom2"),
                JobOptions(qm_atoms=[0, 1, 2, 3], oniom_low_level="custom"),
            )
        self.assertIn("low-level method", str(caught.exception))

    def test_oniom2_refuses_a_low_level_that_is_not_in_the_table(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(
                job_type("oniom2"),
                JobOptions(qm_atoms=[0], oniom_low_level="MNDO"),
            )
        self.assertIn("low level", str(caught.exception))


class FrequencyKeywordTests(unittest.TestCase):
    """An analytic Hessian with RIJCOSX is refused, because it needs a %freq
    block this window does not write."""

    def test_rijcosx_with_an_analytic_hessian_is_refused(self):
        for key in ("opt_freq", "frequency", "esd_s0_opt"):
            with self.assertRaises(InputError) as caught:
                input_text(job_type(key), "B3LYP", "def2-SVP",
                           "RIJCOSX def2/J", 0, 1, WATER, JobOptions())
            message = str(caught.exception)
            self.assertIn("analytic Hessian", message)
            self.assertIn("Hess2ElFlags", message)
            self.assertIn("NumFreq", message)

    def test_rijcosx_with_a_numerical_hessian_is_allowed(self):
        text = input_text(job_type("esd_s1_opt"), "B3LYP", "def2-SVP",
                          "RIJCOSX def2/J", 0, 1, WATER, JobOptions(roots=3))
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt NumFreq RIJCOSX def2/J"))
        text = input_text(job_type("numfreq_raman"), "B3LYP", "def2-SVP",
                          "RIJCOSX def2/J", 0, 1, WATER, JobOptions())
        self.assertIn("NumFreq Raman", text)

    def test_other_extra_keywords_pass(self):
        text = input_text(job_type("opt_freq"), "B3LYP", "def2-SVP",
                          "TightSCF def2/J", 0, 1, WATER, JobOptions())
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt Freq TightSCF def2/J"))


class NewJobTypeInputTests(unittest.TestCase):
    """The ten types that were greyed, written out."""

    def text_for(self, key, options=None, method="B3LYP", basis="def2-SVP", extra=""):
        return input_text(
            job_type(key), method, basis, extra, 0, 1, WATER, options or JobOptions()
        )

    def test_numfreq_raman(self):
        text = self.text_for("numfreq_raman")
        self.assertTrue(text.startswith("! B3LYP def2-SVP NumFreq Raman"))

    def test_unrelaxed_scan(self):
        # ORCA 7.0 has no Scan simple keyword (Table 2.4), so the run type goes
        # in %method as RunTyp Scan (Table 2.5, alias Trajectory).
        text = self.text_for("unrelaxed_scan", JobOptions(scan_coordinate="B 0 1 = 1.35, 1.10, 12"))
        self.assertTrue(text.startswith("! B3LYP def2-SVP\n"))
        self.assertNotIn("! B3LYP def2-SVP Scan", text)
        self.assertIn("%method\n  RunTyp Scan\nend", text)
        self.assertIn("B 0 1 = 1.35, 1.10, 12", text)

    def test_esd_s0_opt_is_an_ordinary_opt_freq(self):
        text = self.text_for("esd_s0_opt")
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt Freq"))
        self.assertNotIn("%tddft", text)

    def test_esd_s1_opt_asks_for_the_excited_state(self):
        text = self.text_for("esd_s1_opt", JobOptions(roots=3, excited_root=1))
        self.assertIn("NRoots 3", text)
        self.assertIn("IRoot 1", text)

    def test_the_excited_state_hessian_is_numerical(self):
        # 4.7 allows an analytic Hessian for SCF methods and only for certain
        # excited-state methods; the excited-state chapter points at a numerical
        # frequency calculation to verify an excited-state stationary point.
        for key in ("esd_s1_opt", "esd_t1_opt"):
            text = self.text_for(key, JobOptions(roots=3))
            self.assertTrue(text.startswith("! B3LYP def2-SVP Opt NumFreq"), key)
            self.assertNotIn(" Freq", text.splitlines()[0])

    def test_the_ground_state_hessian_stays_analytic(self):
        text = self.text_for("esd_s0_opt")
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt Freq"))

    def test_the_s1_optimization_alone_asks_for_no_frequency(self):
        text = self.text_for("tddft_fluorescence", JobOptions(roots=3, excited_root=1))
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt"))
        self.assertNotIn("Freq", text.splitlines()[0])

    def test_esd_t1_opt_asks_for_the_triplet(self):
        text = self.text_for("esd_t1_opt", JobOptions(roots=5))
        self.assertIn("IRootMult TRIPLET", text)

    def test_esd_absorption_block(self):
        ground = hessian_file("ben.hess")
        excited = hessian_file("ben_s1.hess")
        text = self.text_for(
            "esd_absorption",
            JobOptions(roots=5, gs_hessian=ground, es_hessian=excited, doht=True),
        )
        self.assertIn("ESD(ABS)", text)
        self.assertIn(f'GSHESSIAN "{ground}"', text)
        self.assertIn(f'ESHESSIAN "{excited}"', text)
        self.assertIn("DOHT true", text)

    def test_esd_fluorescence_without_doht(self):
        text = self.text_for(
            "esd_fluorescence",
            JobOptions(gs_hessian=hessian_file("gs.hess"),
                       es_hessian=hessian_file("s1.hess"), doht=False),
        )
        self.assertIn("ESD(FLUOR)", text)
        self.assertNotIn("DOHT", text)

    def test_esd_phosphorescence_uses_the_triplet_hessian(self):
        triplet = hessian_file("t1.hess")
        text = self.text_for(
            "esd_phosphorescence",
            JobOptions(gs_hessian=hessian_file("gs.hess"), ts_hessian=triplet),
        )
        self.assertIn("ESD(PHOSP)", text)
        self.assertIn(f'TSHESSIAN "{triplet}"', text)
        self.assertNotIn("ESHESSIAN", text)

    def test_esd_isc_block(self):
        start = hessian_file("a_s1.hess")
        final = hessian_file("a_t1.hess")
        text = self.text_for(
            "esd_isc",
            JobOptions(
                isc_i_hessian=start, isc_f_hessian=final,
                dele="11548", socme_re="0.0", socme_im="2.33e-5",
            ),
        )
        self.assertIn("ESD(ISC)", text)
        self.assertIn(f'ISCISHESSIAN "{start}"', text)
        self.assertIn(f'ISCFSHESSIAN "{final}"', text)
        self.assertIn("DELE 11548", text)
        self.assertIn("SOCME 0, 2.33e-05", text)

    def test_oniom2_with_xtb(self):
        text = self.text_for(
            "oniom2", JobOptions(qm_atoms=[0, 1]), method="BP86",
            basis="def2-TZVP", extra="def2/J",
        )
        self.assertTrue(text.startswith("! QM/XTB BP86 def2-TZVP def2/J"))
        self.assertIn("QMAtoms {0:1} end", text)
        self.assertIn("Charge_Total 0", text)
        self.assertIn("Mult_Total 1", text)

    def test_oniom2_with_a_custom_low_level(self):
        text = self.text_for(
            "oniom2",
            JobOptions(qm_atoms=[0, 1], oniom_low_level="custom",
                       oniom_custom_method="PBE D3BJ",
                       oniom_custom_basis="def2-SVP def2/J", total_charge=1,
                       total_multiplicity=2),
        )
        self.assertTrue(text.startswith("! QM/QM2"))
        self.assertIn('QM2CustomMethod "PBE D3BJ"', text)
        self.assertIn('QM2CustomBasis "def2-SVP def2/J"', text)
        self.assertIn("Charge_Total 1", text)
        self.assertIn("Mult_Total 2", text)

    def test_the_linked_partition_runs_any_job_type(self):
        """The partition and the run type are independent in ORCA: 6.2.3's own
        example runs a NEB on a QM/XTB potential."""
        text = self.text_for(
            "optimization", JobOptions(multiscale=True, qm_atoms=[0, 1])
        )
        self.assertTrue(text.startswith("! QM/XTB B3LYP def2-SVP Opt"))
        self.assertIn("QMAtoms {0:1} end", text)

    def test_a_linked_partition_leaves_a_plain_job_alone(self):
        text = self.text_for("optimization")
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt"))
        self.assertNotIn("%qmmm", text)

    def test_every_low_level_writes_its_own_run_type(self):
        for key, run_type, _ in MULTISCALE_LEVELS:
            options = JobOptions(qm_atoms=[0], oniom_low_level=key)
            if key == "custom":
                options.oniom_custom_method = "PBE D3BJ"
            text = self.text_for("oniom2", options)
            self.assertTrue(
                text.startswith(f"! {run_type} "), f"{key}: {text.splitlines()[0]}"
            )

    def test_a_contiguous_layer_is_written_as_a_range(self):
        text = self.text_for("oniom2", JobOptions(qm_atoms=[2, 0, 1]))
        self.assertIn("QMAtoms {0:2} end", text)

    def test_a_scattered_layer_is_written_as_a_list(self):
        # 6.2.1 writes a scattered layer as a list of atoms, "{0 1 2 27 28}";
        # consecutive atoms are folded into the inclusive range 6.2.3 uses.
        self.assertEqual(qm_atom_expression([2, 3, 6, 7, 8]), "{2:3 6:8}")
        self.assertEqual(qm_atom_expression([0, 1, 2, 27, 28]), "{0:2 27:28}")
        self.assertEqual(qm_atom_expression([4]), "{4}")


class LogpInputTests(unittest.TestCase):
    """The partition job: two inputs, one per solvent, at one level."""

    def inputs(self, **kwargs):
        return logp_inputs("B3LYP", "def2-SVP", 0, 1, WATER, **kwargs)

    def test_both_solvents_are_written(self):
        inputs = self.inputs()
        self.assertEqual([solvent for solvent, _ in inputs], ["1-octanol", "water"])
        for solvent, text in inputs:
            self.assertTrue(text.startswith("! B3LYP def2-SVP Opt NumFreq D4"))
            self.assertIn("%cpcm", text)
            self.assertIn("  smd true", text)
            self.assertIn(f'  smdSolvent "{solvent}"', text)
            self.assertIn("end", text)
            self.assertIn("* xyz 0 1", text)

    def test_the_block_is_his_slide(self):
        octanol = dict(self.inputs())["1-octanol"]
        lines = octanol.splitlines()
        start = lines.index("%cpcm")
        self.assertEqual(
            lines[start:start + 5],
            ["%cpcm", "  smd true", '  smdSolvent "1-octanol"', "end", ""],
        )

    def test_the_two_inputs_are_at_the_same_level(self):
        first, second = self.inputs()
        self.assertTrue(logp_same_level(first[1], second[1]))

    def test_a_changed_method_is_caught(self):
        first = self.inputs()[0][1]
        other = logp_inputs("PBE0", "def2-SVP", 0, 1, WATER)[0][1]
        self.assertFalse(logp_same_level(first, other))

    def test_a_changed_geometry_is_caught(self):
        first = self.inputs()[0][1]
        moved = [Atom("O", 0.0, 0.0, 0.2), WATER[1], WATER[2]]
        other = logp_inputs("B3LYP", "def2-SVP", 0, 1, moved)[0][1]
        self.assertFalse(logp_same_level(first, other))

    def test_a_solvent_that_is_not_in_the_table_is_refused(self):
        with self.assertRaises(InputError) as caught:
            logp_inputs("B3LYP", "def2-SVP", 0, 1, WATER,
                        solvents=("1-octanol", "toluene"))
        self.assertIn("toluene", str(caught.exception))

    def test_no_geometry_is_refused(self):
        with self.assertRaises(InputError) as caught:
            logp_inputs("B3LYP", "def2-SVP", 0, 1, [])
        self.assertIn("no geometry", str(caught.exception))


class EsdChainInputTests(unittest.TestCase):
    """The chain's steps, and the Hessian paths it owns."""

    options = JobOptions(roots=7, excited_root=2, doht=True)

    def step(self, role):
        return esd_chain_step_input(role, "B3LYP", "def2-SVP", "", 0, 1, WATER,
                                    self.options)

    def spectrum(self, kind, paths=None):
        return esd_chain_spectrum_input(
            kind, "B3LYP", "def2-SVP", "", 0, 1, WATER, self.options,
            paths if paths is not None else {"s0": "a.hess", "s1": "b.hess",
                                             "t1": "c.hess"},
        )

    def test_each_spectrum_asks_for_the_steps_it_needs(self):
        self.assertEqual(esd_chain_roles("absorption"), ("s0", "s1"))
        self.assertEqual(esd_chain_roles("fluorescence"), ("s0", "s1"))
        self.assertEqual(esd_chain_roles("phosphorescence"), ("s0", "t1"))
        self.assertEqual(esd_chain_roles("isc"), ("s1", "t1"))

    def test_an_unknown_spectrum_is_refused(self):
        with self.assertRaises(InputError) as caught:
            esd_chain_roles("raman")
        self.assertIn("raman", str(caught.exception))

    def test_the_ground_state_step_takes_an_analytic_hessian(self):
        # Opt Freq is the analytic Hessian; the file it writes is the one the
        # spectrum run is given.
        text = self.step("s0")
        self.assertTrue(text.startswith("! B3LYP def2-SVP Opt Freq"))
        self.assertNotIn("NumFreq", text)

    def test_the_excited_state_steps_take_a_numerical_one(self):
        for role in ("s1", "t1"):
            text = self.step(role)
            self.assertIn("Opt NumFreq", text)
            self.assertIn("NRoots 7", text)
        self.assertIn("IRoot 2", self.step("s1"))
        self.assertIn("IRootMult TRIPLET", self.step("t1"))

    def test_the_spectrum_gets_the_hessian_paths_and_the_same_roots(self):
        text = self.spectrum("absorption")
        self.assertIn("ESD(ABS)", text)
        self.assertIn('GSHESSIAN "a.hess"', text)
        self.assertIn('ESHESSIAN "b.hess"', text)
        self.assertIn("NRoots 7", text)
        self.assertIn("DOHT true", text)

    def test_phosphorescence_uses_the_triplet_hessian(self):
        text = self.spectrum("phosphorescence")
        self.assertIn("ESD(PHOSP)", text)
        self.assertIn('TSHESSIAN "c.hess"', text)

    def test_isc_uses_the_two_excited_hessians(self):
        self.options.dele = "11548"
        self.options.socme_re = "0.0"
        self.options.socme_im = "1.45e-5"
        text = self.spectrum("isc")
        self.assertIn("ESD(ISC)", text)
        self.assertIn('ISCISHESSIAN "b.hess"', text)
        self.assertIn('ISCFSHESSIAN "c.hess"', text)
        self.assertIn("DELE 11548", text)

    def test_a_missing_hessian_is_refused_rather_than_picked(self):
        with self.assertRaises(InputError) as caught:
            self.spectrum("absorption", {"s0": "a.hess"})
        self.assertIn("has not written", str(caught.exception))

    def test_the_steps_are_all_at_the_same_level(self):
        texts = [self.step("s0"), self.step("s1"), self.spectrum("absorption")]
        self.assertTrue(esd_chain_same_level(texts))
        other = esd_chain_step_input("s1", "PBE0", "def2-SVP", "", 0, 1, WATER,
                                     self.options)
        self.assertFalse(esd_chain_same_level([texts[0], other]))


class ParallelTests(unittest.TestCase):
    """The core count reaches every input, in the place ORCA reads it."""

    options = JobOptions(cores=8, maxcore=6000)

    def test_the_block_and_the_memory_line_are_written(self):
        text = input_text(job_type("optimization"), "B3LYP", "def2-SVP", "", 0, 1,
                          WATER, self.options)
        lines = text.splitlines()
        self.assertEqual(lines[2:6], ["%pal", "  nprocs 8", "end", "%maxcore 6000"])

    def test_it_comes_before_the_coordinates_and_the_job_blocks(self):
        text = input_text(job_type("tddft_absorption"), "B3LYP", "def2-SVP", "", 0,
                          1, WATER, JobOptions(cores=4, maxcore=3000, roots=5))
        lines = text.splitlines()
        self.assertLess(lines.index("%pal"), lines.index("%tddft"))
        self.assertLess(lines.index("%maxcore 3000"), lines.index("* xyz 0 1"))

    def test_no_core_count_writes_no_block(self):
        text = input_text(job_type("optimization"), "B3LYP", "def2-SVP", "", 0, 1,
                          WATER, JobOptions())
        self.assertNotIn("%pal", text)
        self.assertNotIn("%maxcore", text)

    def test_both_solvent_inputs_carry_it(self):
        inputs = logp_inputs("B3LYP", "def2-SVP", 0, 1, WATER, options=self.options)
        for solvent, text in inputs:
            self.assertIn("  nprocs 8", text, solvent)
            self.assertIn("%maxcore 6000", text, solvent)

    def test_every_chain_input_carries_it(self):
        options = JobOptions(cores=6, maxcore=4000, roots=5)
        texts = [
            esd_chain_step_input(role, "B3LYP", "def2-SVP", "", 0, 1, WATER, options)
            for role in esd_chain_roles("absorption")
        ]
        texts.append(esd_chain_spectrum_input(
            "absorption", "B3LYP", "def2-SVP", "", 0, 1, WATER, options,
            {"s0": "a.hess", "s1": "b.hess"},
        ))
        for text in texts:
            self.assertIn("  nprocs 6", text)
            self.assertIn("%maxcore 4000", text)


class WholeInputTests(unittest.TestCase):
    def test_optimisation_input(self):
        text = input_text(
            job_type("optimization"), "B3LYP", "def2-SVP", "", 0, 1, WATER,
            comment="from water.xyz",
        )
        lines = text.splitlines()
        self.assertEqual(lines[0], "! B3LYP def2-SVP Opt")
        self.assertIn("* xyz 0 1", lines)
        self.assertEqual(lines[-1], "*")
        self.assertEqual(sum(1 for line in lines if line.startswith("O ")), 1)

    def test_scan_input_carries_block_and_geometry(self):
        text = input_text(
            job_type("relaxed_scan"), "B3LYP", "def2-SVP", "", 0, 1, WATER,
            JobOptions(scan_coordinate="B 0 1 = 1.35, 1.10, 12"),
        )
        self.assertIn("%geom", text)
        self.assertIn("    B 0 1 = 1.35, 1.10, 12", text)
        self.assertIn("* xyz 0 1", text)

    def test_no_geometry_is_refused(self):
        with self.assertRaises(InputError):
            input_text(job_type("frequency"), "B3LYP", "def2-SVP", "", 0, 1, [])

    def test_grounded_count(self):
        ready = [job for job in JOB_TYPES if job.status == READY]
        self.assertGreaterEqual(len(ready), 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
