"""Tests for the job-type table and the input each one writes.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from orca_workbench.geometry import Atom  # noqa: E402
from orca_workbench.jobtypes import (  # noqa: E402
    JOB_TYPES,
    NOT_GROUNDED,
    READY,
    JobOptions,
    blocks_for,
    input_text,
    job_type,
    keyword_line,
)
from orca_workbench.orca_input import InputError  # noqa: E402

WATER = [
    Atom("O", 0.0, 0.0, 0.1173),
    Atom("H", 0.0, 0.7572, -0.4692),
    Atom("H", 0.0, -0.7572, -0.4692),
]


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

    def test_a_job_type_that_is_not_grounded_refuses_to_write_anything(self):
        with self.assertRaises(InputError) as caught:
            blocks_for(job_type("oniom2"))
        self.assertIn("not available yet", str(caught.exception))
        self.assertIn("layer definition", str(caught.exception))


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
