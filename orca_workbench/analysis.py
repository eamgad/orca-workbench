"""The five Output analysis views: what each one shows, read from the output.

Each view is built from the text of a finished run. When the section it needs
is not in that text, the view says so and names the job type that would produce
it, rather than showing an empty table.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import orbitals as orbital_tools
from . import parser as orca_parser
from . import spectra

MO_ENERGY = "mo_energy"
IR_RAMAN = "ir_raman"
THERMODYNAMIC = "thermodynamic"
TD_DFT = "td_dft"
NMR = "nmr"


@dataclass(frozen=True)
class AnalysisSection:
    key: str
    title: str
    headers: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    note: str = ""
    missing: str = ""
    second_title: str = ""
    second_headers: tuple[str, ...] = ()
    second_rows: tuple[tuple[str, ...], ...] = ()
    # What the "Draw spectrum" button needs, when the view has one.
    spectrum_kind: str = ""          # "ir" or "nmr"
    spectrum_payload: object = None
    # What the "Draw HOMO and LUMO" button needs: the two orbitals the table
    # marks, with the index and energy that identify them in the cube file.
    orbital_payload: object = None

    @property
    def present(self) -> bool:
        return bool(self.rows or self.second_rows)


def _fmt(value: float | None, places: int = 4) -> str:
    return "" if value is None else f"{value:.{places}f}"


def mo_energy(text: str) -> AnalysisSection:
    orbitals = orca_parser.parse_orbital_energies(text)
    if not orbitals:
        return AnalysisSection(
            MO_ENERGY, "MO Energy",
            missing=(
                "This output has no ORBITAL ENERGIES table, so there are no "
                "orbital energies to show. Run a Single Point, or any job type "
                "that starts from a converged SCF: every SCF job prints that "
                "table."
            ),
        )
    occupied = [row for row in orbitals if row[1] > 0.0]
    empty = [row for row in orbitals if row[1] == 0.0]
    homo = max(occupied, key=lambda row: row[0])[0] if occupied else None
    lumo = min(empty, key=lambda row: row[0])[0] if empty else None
    rows = []
    for index, occupancy, energy_eh, energy_ev in orbitals:
        if index == homo:
            role = "HOMO"
        elif index == lumo:
            role = "LUMO"
        else:
            role = ""
        rows.append((str(index), f"{occupancy:.4f}", f"{energy_eh:.6f}",
                     f"{energy_ev:.4f}", role))
    note = (
        "HOMO is the highest orbital ORCA printed with an occupation above "
        "zero, LUMO the lowest with an occupation of zero. ORCA prints no "
        "HOMO-LUMO gap line of its own."
    )
    payload = None
    if homo is not None:
        homo_row = next(row for row in orbitals if row[0] == homo)
        lumo_row = next((row for row in orbitals if row[0] == lumo), None)
        payload = (
            orbital_tools.Orbital("HOMO", homo, homo_row[2], homo_row[3]),
            None if lumo_row is None else orbital_tools.Orbital(
                "LUMO", lumo_row[0], lumo_row[2], lumo_row[3]
            ),
        )
    return AnalysisSection(
        MO_ENERGY, "MO Energy",
        headers=("Orbital", "Occupation", "E (Eh)", "E (eV)", "Role"),
        rows=tuple(rows), note=note, orbital_payload=payload,
    )


def ir_raman(text: str) -> AnalysisSection:
    frequencies = orca_parser.parse_frequencies(text)
    raman = orca_parser.parse_raman_spectrum(text)
    if frequencies is None and raman is None:
        return AnalysisSection(
            IR_RAMAN, "IR / Raman Modes",
            missing=(
                "This output has no VIBRATIONAL FREQUENCIES section. Run a "
                "Frequency, Opt + Freq or OptTS + Freq job; for Raman "
                "intensities as well, run NumFreq + Raman."
            ),
        )
    activity = {}
    depolarization = {}
    for mode in raman or []:
        activity[mode.mode] = mode.activity
        depolarization[mode.mode] = mode.depolarization
    rows = []
    values = frequencies.values if frequencies else ()
    for index, value in enumerate(values):
        rows.append((
            str(index), f"{value:.2f}",
            _fmt(activity.get(index), 6), _fmt(depolarization.get(index), 4),
        ))
    note = (
        "The first six entries of a non-linear molecule are the translations "
        "and rotations ORCA prints as zero; they are kept here so the numbering "
        "matches the output. A negative wavenumber is an imaginary mode. Raman "
        "activity and depolarization are filled only when the output has a "
        "RAMAN SPECTRUM table."
    )
    return AnalysisSection(
        IR_RAMAN, "IR / Raman Modes",
        headers=("Mode", "cm**-1", "Raman activity", "Depolarization"),
        rows=tuple(rows), note=note,
        spectrum_kind="ir",
        spectrum_payload=(
            frequencies.values if frequencies else (),
            tuple(orca_parser.parse_ir_spectrum(text) or ()),
            tuple(raman or ()),
        ),
    )


def thermodynamic(text: str) -> AnalysisSection:
    thermo = orca_parser.parse_thermochemistry(text)
    if not thermo.any_value:
        return AnalysisSection(
            THERMODYNAMIC, "Thermodynamic",
            missing=(
                "This output has no THERMOCHEMISTRY block. Run a Frequency or "
                "Opt + Freq job: ORCA prints it at the end of the frequency "
                "calculation."
            ),
        )
    rows = tuple(
        (label, _fmt(value, 8))
        for label, value in (
            ("Electronic energy (Eh)", thermo.electronic),
            ("Zero point energy (Eh)", thermo.zpe),
            ("Total thermal correction (Eh)", thermo.thermal_correction),
            ("Total enthalpy (Eh)", thermo.enthalpy),
            ("Total entropy correction (Eh)", thermo.entropy),
            ("Final Gibbs free energy (Eh)", thermo.gibbs),
        )
        if value is not None
    )
    note = (
        "Each value is the number ORCA printed on its own line, in Eh. The "
        "panel does not convert or combine them."
    )
    return AnalysisSection(
        THERMODYNAMIC, "Thermodynamic",
        headers=("Quantity", "Value (Eh)"), rows=rows, note=note,
    )


def td_dft(text: str) -> AnalysisSection:
    states = orca_parser.parse_tddft_states(text)
    if not states:
        return AnalysisSection(
            TD_DFT, "TD DFT",
            missing=(
                "This output has no ABSORPTION SPECTRUM table. Run a TDDFT "
                "Absorption job, or TDDFT Fluorescence / S1 Opt, which also "
                "prints the excited states it computed."
            ),
        )
    rows = tuple(
        (str(state.state), f"{state.energy_cm:.1f}", f"{state.wavelength_nm:.1f}",
         f"{state.fosc:.6f}")
        for state in states
    )
    note = (
        "State numbers, energies, wavelengths and oscillator strengths are "
        "read from ORCA's absorption table as printed."
    )
    return AnalysisSection(
        TD_DFT, "TD DFT",
        headers=("State", "cm**-1", "nm", "f (oscillator strength)"),
        rows=rows, note=note,
    )


def nmr(text: str) -> AnalysisSection:
    shieldings = orca_parser.parse_nmr_shieldings(text)
    couplings = orca_parser.parse_coupling_constants(text)
    if not shieldings and not couplings:
        return AnalysisSection(
            NMR, "1H / 13C NMR / J",
            missing=(
                "This output has no CHEMICAL SHIELDING SUMMARY and no spin-spin "
                "coupling constants. Run an NMR Shielding job, with the nuclei "
                "you want in the Nuclei field."
            ),
        )
    shielding_rows = tuple(
        (f"{row.element}{row.index}", row.element, f"{row.isotropic:.3f}",
         f"{row.anisotropy:.3f}")
        for row in shieldings or []
    )
    coupling_rows = tuple(
        (
            f"{row.element_a}{row.index_a} - {row.element_b}{row.index_b}",
            f"{row.j_iso:.3f}",
            f"{row.j_x:.3f}", f"{row.j_y:.3f}", f"{row.j_z:.3f}",
            _fmt(row.distance, 4),
        )
        for row in couplings or []
    )
    note = (
        "Shieldings are the isotropic and anisotropic values from ORCA's "
        "summary, in ppm. Couplings are the isotropic value and the three "
        "principal values of the total J tensor, in Hz, with the distance "
        "between the two nuclei in Angstrom."
    )
    return AnalysisSection(
        NMR, "1H / 13C NMR / J",
        headers=("Nucleus", "Element", "Isotropic (ppm)", "Anisotropy (ppm)"),
        rows=shielding_rows,
        note=note,
        second_title="Spin-spin coupling" if coupling_rows else "",
        second_headers=("Pair", "J iso (Hz)", "J x (Hz)", "J y (Hz)", "J z (Hz)",
                        "r (A)") if coupling_rows else (),
        second_rows=coupling_rows,
        spectrum_kind="nmr" if shieldings else "",
        spectrum_payload=(
            tuple(shieldings or ()),
            spectra.element_references(
                sorted({row.element for row in shieldings or []})
            ),
        ) if shieldings else None,
    )


SECTIONS = {
    MO_ENERGY: mo_energy,
    IR_RAMAN: ir_raman,
    THERMODYNAMIC: thermodynamic,
    TD_DFT: td_dft,
    NMR: nmr,
}

# The order they appear in the menu.
MENU_ORDER = (MO_ENERGY, IR_RAMAN, THERMODYNAMIC, TD_DFT, NMR)

MENU_LABELS = {
    MO_ENERGY: "MO Energy",
    IR_RAMAN: "IR / Raman Modes",
    THERMODYNAMIC: "Thermodynamic",
    TD_DFT: "TD DFT",
    NMR: "1H / 13C NMR / J",
}


def section(key: str, text: str) -> AnalysisSection:
    return SECTIONS[key](text)
