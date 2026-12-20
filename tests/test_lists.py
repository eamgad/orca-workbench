"""Tests for the basis set and method lists.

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

from orca_workbench.lists import (  # noqa: E402
    BASIS_GROUPS,
    METHOD_GROUPS,
    RI_AUXILIARY,
    all_basis_sets,
    all_methods,
    basis_groups,
    method_groups_with_d4,
)


class BasisTests(unittest.TestCase):
    def test_no_duplicates_and_nothing_empty(self):
        names = all_basis_sets()
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertTrue(name.strip())
            self.assertNotIn(" ", name)

    def test_every_group_names_its_manual_section(self):
        for label, entries, source in BASIS_GROUPS:
            self.assertTrue(label)
            self.assertTrue(entries, label)
            self.assertTrue(source.startswith("2.9"), (label, source))

    def test_the_sets_a_chemist_will_look_for_are_there(self):
        names = set(all_basis_sets())
        for expected in (
            "STO-3G", "6-31G*", "6-311++G**", "def2-SVP", "def2-TZVP",
            "def2-TZVPP", "def2-QZVP", "ma-def2-TZVP", "def2-SV(P)",
            "cc-pVDZ", "cc-pVTZ", "cc-pVQZ", "aug-cc-pVTZ",
            "SVP", "TZVP", "TZVPP", "QZVP",
            "pcSseg-1", "pcseg-1", "pcJ-1",
            "Sapporo-DZP-2012", "LANL2DZ", "ANO-pVDZ",
        ):
            self.assertIn(expected, names)

    def test_the_ri_auxiliary_sets_are_in_the_list(self):
        names = set(all_basis_sets())
        for name in RI_AUXILIARY:
            self.assertIn(name, names)

    def test_the_list_is_long_enough_to_be_the_manual_one(self):
        self.assertGreater(len(all_basis_sets()), 250)

    def test_the_form_gets_groups_not_a_flat_list(self):
        groups = basis_groups()
        self.assertGreater(len(groups), 10)
        flat = set(all_basis_sets())
        for label, entries in groups:
            for entry in entries:
                self.assertIn(entry, flat, label)


class MethodTests(unittest.TestCase):
    def test_no_duplicates(self):
        names = all_methods()
        self.assertEqual(len(names), len(set(names)))

    def test_the_methods_he_uses_are_there(self):
        names = set(all_methods())
        for expected in (
            "B3LYP", "PBE0", "PBE", "BLYP", "BP86", "M06-2X", "M06", "M06L",
            "CAM-B3LYP", "LC-BLYP", "B97M-V", "WB97X", "WB97X-D4", "TPSSh",
            "SCANFUNC", "TPSS", "B3LYP/G",
            "B2PLYP", "B2GP-PLYP", "DSD-BLYP", "revDSD-PBEP86", "PWPB95",
            "B97-3c", "PBEh-3c", "HF", "MP2", "RI-MP2",
            "AM1", "PM3", "MNDO", "GFN2-xTB", "GFN-FF",
        ):
            self.assertIn(expected, names)

    def test_every_dft_functional_has_a_d4_variant(self):
        names = set(all_methods())
        for functional in ("B3LYP", "PBE0", "TPSS", "B2PLYP", "R2SCAN", "WB97X"):
            self.assertIn(f"{functional} D4", names)

    def test_the_3c_methods_get_no_d4_variant(self):
        # They already carry their own dispersion correction.
        names = set(all_methods())
        for method in ("B97-3c", "PBEh-3c", "B3LYP-3c", "wB97X-3c", "HF-3c"):
            self.assertNotIn(f"{method} D4", names)

    def test_the_wb97_family_is_offered_as_the_table_names_it(self):
        names = set(all_methods())
        for method in ("WB97", "WB97X", "WB97X-V", "WB97X-D3", "WB97X-D3BJ",
                       "WB97X-D4", "WB97X-D4REV", "LRC-PBE"):
            self.assertIn(method, names)

    def test_bhlyp_is_not_offered_because_the_manual_has_bhandhlyp(self):
        names = set(all_methods())
        self.assertIn("BHANDHLYP", names)
        self.assertNotIn("BHLYP", names)

    def test_the_zindo_methods_are_offered_as_the_manual_names_them(self):
        names = set(all_methods())
        for method in ("ZINDO/1", "ZINDO/2", "ZINDO/S"):
            self.assertIn(method, names)

    def test_hf_and_the_semi_empirical_methods_get_no_d4_variant(self):
        names = set(all_methods())
        self.assertNotIn("HF D4", names)
        self.assertNotIn("AM1 D4", names)
        self.assertNotIn("GFN2-xTB D4", names)

    def test_pm6_and_pm7_are_not_offered_as_keywords(self):
        names = set(all_methods())
        self.assertNotIn("PM6", names)
        self.assertNotIn("PM7", names)

    def test_the_form_groups_carry_the_d4_variants(self):
        groups = dict(method_groups_with_d4())
        self.assertIn("B3LYP", groups["Hybrid"])
        self.assertIn("B3LYP D4", groups["Hybrid"])
        self.assertIn("AM1", groups["Semi-empirical"])
        self.assertNotIn("AM1 D4", groups["Semi-empirical"])

    def test_every_group_names_its_source(self):
        for label, entries, source in METHOD_GROUPS:
            self.assertTrue(label)
            self.assertTrue(entries, label)
            self.assertTrue(source, label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
