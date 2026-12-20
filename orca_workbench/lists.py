"""The method and basis lists offered in the form.

Every name here was taken from the ORCA 7.0 manual, chapter 2.9 (basis
sets) and chapter 5 (methods), and each group names the section it came
from. Both fields in the form stay free text: these are the entries on
offer, not a restriction.
"""
from __future__ import annotations

MANUAL = "https://www.faccts.de/docs/orca/7.0/manual/"

BASIS_GROUPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ('Pople', (
        'STO-3G', '3-21G', '3-21GSP', '4-22GSP', '6-31G', '6-31G*', 'm6-31G', 'm6-31G*',
        '6-31G**', '6-31G(d)', '6-31G(2d)', '6-31G(2df)', '6-31+G*', '6-31+G**',
        '6-31+G(d)', '6-31+G(2d)', '6-31+G(2df)', '6-31++G**', '6-311G', '6-311G*',
        '6-311G**', '6-311G(d)', '6-311G(2d)', '6-311G(2df)', '6-311G(3df)', '6-311+G*',
        '6-311+G**', '6-311+G(d)', '6-311+G(2d)', '6-311+G(2df)', '6-311+G(3df)',
        '6-311++G**',
    ), '2.9.2.1'),
    ('Ahlrichs', (
        'old-TZVP', 'SV', 'SV(P)', 'SVP', 'TZV', 'TZV(P)', 'TZVP', 'TZVPP', 'QZVP',
        'QZVPP', 'def-SV(P)', 'def-ECP', 'def-SVP', 'def-TZVP', 'def-TZVPP', 'ma-def-TZVP',
        'old-SV', 'old-SV(P)', 'old-SVP', 'old-TZV', 'old-TZV(P)', 'old-TZVPP',
    ), '2.9.2.2'),
    ('Karlsruhe def2', (
        'def2-SVP', 'def2-ECP', 'def2-SV(P)', 'def2-TZVP', 'def2-TZVP(-f)', 'def2-TZVPP',
        'def2-QZVP', 'def2-QZVPP', 'def2-SVPD', 'def2-TZVPD', 'def2-TZVPPD', 'def2-QZVPD',
        'def2-QZVPPD', 'ma-def2-SVP', 'ma-def2-SV(P)', 'ma-def2-mSVP', 'ma-def2-TZVP',
        'ma-def2-TZVP(-f)', 'ma-def2-TZVPP', 'ma-def2-QZVPP',
    ), '2.9.2.3'),
    ('Karlsruhe dhf (relativistic)', (
        'dhf-ECP', 'def2-ECP', 'dhf-TZVP-2c', 'dhf-SV(P)', 'dhf-SVP', 'dhf-TZVP',
        'dhf-TZVPP', 'dhf-QZVP', 'dhf-QZVPP', 'dhf-SVP-2c', 'dhf-ECP-2c', 'dhf-TZVPP-2c',
        'dhf-QZVP-2c', 'dhf-QZVPP-2c',
    ), '2.9.2.4'),
    ('Jensen (pc, pcseg, pcSseg, pcJ)', (
        'pc-0', 'pc-1', 'pc-2', 'pc-3', 'pc-4', 'aug-pc-0', 'aug-pc-1', 'aug-pc-2',
        'aug-pc-3', 'aug-pc-4', 'pcseg-0', 'pcseg-1', 'pcseg-2', 'pcseg-3', 'pcseg-4',
        'aug-pcseg-0', 'aug-pcseg-1', 'aug-pcseg-2', 'aug-pcseg-3', 'aug-pcseg-4',
        'pcSseg-0', 'pcSseg-1', 'pcSseg-2', 'pcSseg-3', 'pcSseg-4', 'aug-pcSseg-0',
        'aug-pcSseg-1', 'aug-pcSseg-2', 'aug-pcSseg-3', 'aug-pcSseg-4', 'pcJ-0',
        'pcJ-1', 'pcJ-2', 'pcJ-3', 'pcJ-4', 'aug-pcJ-0', 'aug-pcJ-1', 'aug-pcJ-2',
        'aug-pcJ-3', 'aug-pcJ-4', 'pcH-1', 'pcH-2', 'pcH-3', 'pcH-4', 'aug-pcH-1',
        'aug-pcH-2', 'aug-pcH-3', 'aug-pcH-4', 'pcX-1', 'pcX-2', 'pcX-3', 'pcX-4',
        'aug-pcX-1', 'aug-pcX-2', 'aug-pcX-3', 'aug-pcX-4',
    ), '2.9.2.5'),
    ('Property-energy consistent', (
        'pecS-1', 'pecS-2', 'aug-pecS-1', 'aug-pecS-2', 'pecJ-1', 'pecJ-2',
    ), '2.9.2.6'),
    ('Hydrogenic Gaussian', (
        'HGBS-5', 'HGBS-7', 'HGBS-9', 'HGBSP1-5', 'HGBSP1-7', 'HGBSP1-9', 'HGBSP2-5',
        'HGBSP2-7', 'HGBSP2-9', 'HGBSP3-5', 'HGBSP3-7', 'HGBSP3-9', 'AHGBS-5',
        'AHGBS-7', 'AHGBS-9', 'AHGBSP1-5', 'AHGBSP1-7', 'AHGBSP1-9', 'AHGBSP2-5',
        'AHGBSP2-7', 'AHGBSP2-9', 'AHGBSP3-5', 'AHGBSP3-7', 'AHGBSP3-9',
    ), '2.9.2.7'),
    ('Sapporo', (
        'Sapporo-DZP-2012', 'Sapporo-TZP-2012', 'Sapporo-QZP-2012',
    ), '2.9.2.8'),
    ('Partridge', (
        'Partridge-1', 'Partridge-2', 'Partridge-3', 'Partridge-4',
    ), '2.9.2.9'),
    ('CRENB', (
        'CRENBL', 'CRENBL-ECP',
    ), '2.9.2.10'),
    ('LANL', (
        'LANL08', 'HayWadt', 'LANL08(f)', 'LANL2DZ', 'LANL2TZ', 'LANL2TZ(f)',
    ), '2.9.2.11'),
    ('Correlation-consistent (Dunning)', (
        'cc-pVDZ', 'cc-pVTZ', 'cc-pVQZ', 'cc-pV5Z', 'cc-pV6Z', 'aug-cc-pVDZ', 'aug-cc-pVTZ',
        'aug-cc-pVQZ', 'aug-cc-pV5Z', 'aug-cc-pV6Z', 'cc-pVD(+d)Z', 'cc-pVT(+d)Z',
        'cc-pVQ(+d)Z', 'cc-pV5(+d)Z', 'aug-cc-pVD(+d)Z', 'aug-cc-pVT(+d)Z', 'aug-cc-pVQ(+d)Z',
        'aug-cc-pV5(+d)Z', 'aug-cc-pV6(+d)Z', 'cc-pV6(+d)Z', 'apr-cc-pV(Q+d)Z',
        'may-cc-pV(T+d)Z', 'may-cc-pV(Q+d)Z', 'jun-cc-pV(D+d)Z', 'jun-cc-pV(T+d)Z',
        'jun-cc-pV(Q+d)Z', 'jul-cc-pV(D+d)Z', 'jul-cc-pV(T+d)Z', 'jul-cc-pV(Q+d)Z',
        'maug-cc-pV(D+d)Z', 'maug-cc-pV(T+d)Z', 'maug-cc-pV(Q+d)Z', 'cc-pCVDZ',
        'cc-pCVTZ', 'cc-pCVQZ', 'cc-pCV5Z', 'cc-pCV6Z', 'aug-cc-pCVDZ', 'aug-cc-pCVTZ',
        'aug-cc-pCVQZ', 'aug-cc-pCV5Z', 'aug-cc-pCV6Z', 'cc-pwCVDZ', 'cc-pwCVTZ',
        'cc-pwCVQZ', 'cc-pwCV5Z', 'aug-cc-pwCVDZ', 'aug-cc-pwCVTZ', 'aug-cc-pwCVQZ',
        'aug-cc-pwCV5Z', 'cc-pVDZ-PP', 'SK-MCDHF-RSC', 'cc-pVTZ-PP', 'cc-pVQZ-PP',
        'cc-pV5Z-PP', 'aug-cc-pVDZ-PP', 'aug-cc-pVTZ-PP', 'aug-cc-pVQZ-PP', 'aug-cc-pV5Z-PP',
        'cc-pCVDZ-PP', 'cc-pCVTZ-PP', 'cc-pCVQZ-PP', 'cc-pCV5Z-PP', 'aug-cc-pCVDZ-PP',
        'aug-cc-pCVTZ-PP', 'aug-cc-pCVQZ-PP', 'aug-cc-pCV5Z-PP', 'cc-pwCVDZ-PP',
        'cc-pwCVTZ-PP', 'cc-pwCVQZ-PP', 'cc-pwCV5Z-PP', 'aug-cc-pwCVDZ-PP', 'aug-cc-pwCVTZ-PP',
        'aug-cc-pwCVQZ-PP', 'aug-cc-pwCV5Z-PP', 'aug-cc-pVTZ-J', 'haV(T+d)Z', 'haV(Q+d)Z',
        'haV(5+d)Z',
    ), '2.9.2.12'),
    ('SIGMA', (
        'AutoAux', 'SIGMADZ2', 'SIGMATZ2', 'SIGMAQZ2', 'AUG-SIGMADZ2', 'AUG-SIGMATZ2',
        'AUG-SIGMAQZ2', 'SIGMADZ0', 'SIGMATZ0', 'SIGMAQZ0', 'AUG-SIGMADZ0', 'AUG-SIGMATZ0',
        'AUG-SIGMAQZ0',
    ), '2.9.2.13'),
    ('F12', (
        'cc-pVDZ-F12', 'cc-pVTZ-F12', 'cc-pVQZ-F12', 'cc-pCVDZ-F12', 'cc-pCVTZ-F12',
        'cc-pCVQZ-F12', 'cc-pVDZ-PP-F12', 'SK-MCDHF-RSC', 'cc-pVTZ-PP-F12', 'cc-pVQZ-PP-F12',
    ), '2.9.2.14'),
    ('Atomic natural orbital', (
        'ANO-SZ', 'ANO-pVDZ', 'ANO-pVTZ', 'ANO-pVQZ', 'ANO-pV5Z', 'ANO-pV6Z', 'aug-ANO-pVDZ',
        'aug-ANO-pVTZ', 'aug-ANO-pVQZ', 'aug-ANO-pV5Z', 'saug-ANO-pVDZ', 'saug-ANO-pVTZ',
        'saug-ANO-pVQZ', 'saug-ANO-pV5Z',
    ), '2.9.2.15'),
    ('Auxiliary, for RI (use with an orbital set)', (
        'def2/J', 'def2/JK', 'SARC/J', 'AuxJK', 'AuxC', 'AutoAux',
    ), '2.9.1'),
)


def all_basis_sets() -> list[str]:
    """Every basis set on offer, in manual order, without duplicates."""
    seen: list[str] = []
    for _label, entries, _source in BASIS_GROUPS:
        for entry in entries:
            if entry not in seen:
                seen.append(entry)
    return seen


RI_AUXILIARY = frozenset({"def2/J", "def2/JK", "SARC/J", "AuxJK", "AuxC", "AutoAux"})


# Methods, from chapter 3 (model chemistries) and the DFT chapter of the ORCA
# 7.0 manual. Every name below appears as an input keyword in the manual text;
# PM6 and PM7 are not in this list because the manual only mentions them in
# passing and never as an ORCA keyword.
METHOD_GROUPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    # Keyword column of Table 3.6, "List of available (meta-)GGA functionals".
    ("GGA", (
        "BP86", "BLYP", "OLYP", "GLYP", "XLYP", "PW91", "MPWPW", "MPWLYP",
        "PBE", "RPBE", "REVPBE", "RPW86PBE", "PWP",
    ), "Table 3.6"),
    ("Meta-GGA", (
        "TPSS", "R2SCAN", "SCANFUNC", "M06L", "B97M-V", "B97M-D3BJ", "B97M-D4",
        "RSCAN", "SKALA",
    ), "Table 3.6"),
    # Keyword column of Table 3.8, "List of available global hybrid functionals".
    ("Hybrid", (
        "B97", "B1LYP", "B3LYP", "B3LYP/G", "O3LYP", "X3LYP", "B1P86", "B3P86",
        "B3PW91", "PW1PW", "MPW1PW", "MPW1LYP", "PBE0", "REVPBE0", "REVPBE38",
        "BHANDHLYP", "M06", "M06-2X",
    ), "Table 3.8"),
    ("Meta-hybrid", ("TPSSh", "PW6B95"), "Table 3.8 / 3.9"),
    # Keyword column of the range-separated hybrid table, section 3.3.4.
    ("Range-separated", (
        "WB97", "WB97X", "WB97X-V", "WB97X-D3", "WB97X-D3BJ", "WB97X-D4",
        "WB97X-D4REV", "CAM-B3LYP", "LC-BLYP", "LRC-PBE",
    ), "3.3.4 range-separated hybrids"),
    ("Double hybrid", (
        "B2PLYP", "B2GP-PLYP", "DSD-BLYP", "revDSD-PBEP86", "PWPB95",
    ), "DensityFunctionalTheory"),
    ("3c composites", (
        "HF-3c", "B97-3c", "r2SCAN-3c", "PBEh-3c", "B3LYP-3c", "wB97X-3c",
    ), "3.7 Composite Methods"),
    ("Wavefunction", (
        "HF", "MP2", "RI-MP2", "DLPNO-MP2", "DLPNO-CCSD", "DLPNO-CCSD(T)",
    ), "MP2 / local correlation (DLPNO)"),
    ("Semi-empirical", (
        "MNDO", "AM1", "PM3", "ZINDO/1", "ZINDO/2", "ZINDO/S",
        "GFN0-xTB", "GFN-xTB", "GFN2-xTB", "GFN-FF",
        "Native-GFN-xTB", "Native-GFN2-xTB",
        "Native-spGFN1-xTB", "Native-spGFN2-xTB",
    ), "semiempirical"),
)

# Dispersion corrections exist for the density functionals (D4 is ORCA's
# keyword for the latest Grimme parametrisation). They do not apply to HF, MP2
# or the semi-empirical methods, and the 3c composite methods already carry
# their own dispersion correction, so adding D4 to them would count it twice.
D4_GROUPS = frozenset(
    {"GGA", "Meta-GGA", "Hybrid", "Meta-hybrid", "Range-separated",
     "Double hybrid"}
)

# Names that already carry a dispersion correction of their own, or a non-local
# correlation term. Offering "<name> D4" beside them would double count it.
_HAS_OWN_DISPERSION = ("-D3", "-D3BJ", "-D4", "-D4REV", "-V")


def gets_d4(name: str) -> bool:
    return not name.endswith(_HAS_OWN_DISPERSION)


def all_methods() -> list[str]:
    """Every method on offer, with a D4 variant where one applies."""
    seen: list[str] = []
    for label, entries, _source in METHOD_GROUPS:
        for entry in entries:
            if entry not in seen:
                seen.append(entry)
            if label in D4_GROUPS and gets_d4(entry):
                variant = f"{entry} D4"
                if variant not in seen:
                    seen.append(variant)
    return seen


def method_groups_with_d4() -> list[tuple[str, tuple[str, ...]]]:
    """The method groups as the form shows them: each with its D4 variant."""
    out: list[tuple[str, tuple[str, ...]]] = []
    for label, entries, _source in METHOD_GROUPS:
        items: list[str] = []
        for entry in entries:
            items.append(entry)
            if label in D4_GROUPS and gets_d4(entry):
                items.append(f"{entry} D4")
        out.append((label, tuple(items)))
    return out


def basis_groups() -> list[tuple[str, tuple[str, ...]]]:
    """The basis groups as the form shows them."""
    return [(label, entries) for label, entries, _source in BASIS_GROUPS]
