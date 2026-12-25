"""The five Output analysis views: what each one shows, read from the output.

Each view is built from the text of a finished run. When the section it needs
is not in that text, the view says so and names the job type that would produce
it, rather than showing an empty table.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import massspec
from . import orbitals as orbital_tools
from . import parser as orca_parser
from . import spectra

MO_ENERGY = "mo_energy"
IR_RAMAN = "ir_raman"
THERMODYNAMIC = "thermodynamic"
TD_DFT = "td_dft"
NMR = "nmr"
MASS_SPEC = "mass_spec"
CONFORMERS = "conformers"
FUKUI = "fukui"
VIBRONIC = "vibronic"

DEFAULT_POPULATION_TEMPERATURE = 298.15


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
    # What a view reads from a file beside the output, when the numbers are not
    # in the log itself.
    file_kind: str = ""
    file_name: str = ""
    # The temperature the populations were computed at, and the numbers needed
    # to compute them again when the view's temperature box is changed.
    temperature: float = DEFAULT_POPULATION_TEMPERATURE
    population_payload: object = None

    @property
    def present(self) -> bool:
        return bool(self.rows or self.second_rows)


def _fmt(value: float | None, places: int = 4) -> str:
    return "" if value is None else f"{value:.{places}f}"


def mo_energy(text: str) -> AnalysisSection:
    tables = orca_parser.parse_orbital_tables(text)
    table = tables[0] if tables else None
    orbitals = list(table.rows) if table is not None else []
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
    # The same two rows the Summary's gap is computed from: the table's own
    # homo() and lumo(), so the header and the gap cannot pick different
    # orbitals or read different blocks.
    homo_row = table.homo()
    lumo_row = table.lumo()
    homo = homo_row[0] if homo_row is not None else None
    lumo = lumo_row[0] if lumo_row is not None else None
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
        "HOMO is the highest orbital with more than half an electron in it, "
        "LUMO the lowest empty one above it, and the Summary's gap uses these "
        "same two rows. ORCA prints no HOMO-LUMO gap line of its own. The "
        f"numbers are from {table.source}."
    )
    payload = None
    if homo_row is not None:
        payload = (
            orbital_tools.Orbital("HOMO", homo_row[0], homo_row[2], homo_row[3]),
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
        "matches the output. A negative wavenumber is an imaginary mode: in a "
        "transition-state run that mode is the reaction coordinate. Raman "
        "activity and depolarization are filled only when the output has a "
        "RAMAN SPECTRUM table. Select a mode in this table to draw its "
        "displacements as arrows on the atoms in the 3D view."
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


def mass_spectroscopy(text: str) -> AnalysisSection:
    """The isotope pattern of the molecule in the output, computed here.

    ORCA prints no mass spectrum, so there is no table to read: the atoms in
    the output's own coordinate block give the formula, and the pattern is
    worked out from the natural isotope abundances.
    """
    atoms = orca_parser.parse_cartesian_coordinates(text)
    if not atoms:
        return AnalysisSection(
            MASS_SPEC, "Mass Spectroscopy",
            missing=(
                "This output has no CARTESIAN COORDINATES block, so there is no "
                "formula to build a mass spectrum from. Run a Single Point or an "
                "Optimization: any job that prints the geometry will do."
            ),
        )
    pattern = massspec.pattern_for_symbols([atom.symbol for atom in atoms])
    if not pattern.peaks:
        return AnalysisSection(MASS_SPEC, "Mass Spectroscopy",
                               missing=pattern.note or "No pattern could be built.")

    rows = tuple(
        (peak.label, f"{peak.mass:.6f}", f"{peak.abundance * 100:.4f}",
         f"{peak.relative:.2f}")
        for peak in pattern.peaks
        if peak.abundance > 1e-9
    )
    peaks = tuple(
        spectra.Peak(peak.mass, peak.relative, peak.label)
        for peak in pattern.peaks if peak.abundance > 1e-9
    )
    spectrum = spectra.Spectrum(
        title="Mass spectrum (computed)",
        x_label="m/z",
        y_label="Abundance (% of base peak)",
        peaks=peaks,
        x_range=(pattern.monoisotopic - 1.0, pattern.monoisotopic + 5.0),
        caption=(
            f"Isotope pattern of {pattern.formula}, computed here from the "
            "formula and the natural isotope abundances. ORCA prints no mass "
            "spectrum, so this is not read from the output."
        ),
        notes=(pattern.note,),
    )
    note = (
        f"Formula {pattern.formula}, monoisotopic mass {pattern.monoisotopic:.4f}, "
        f"average mass {pattern.average:.4f}. The abundances are the natural ones "
        "and the pattern is computed here: ORCA prints no mass spectrum."
    )
    return AnalysisSection(
        MASS_SPEC, "Mass Spectroscopy", headers=("Peak", "Exact mass (m/z)",
                                                 "Abundance (%)", "Of base peak (%)"),
        rows=rows, note=note, spectrum_kind="mass",
        spectrum_payload=spectrum,
    )


def boltzmann_populations(energies_kcal, degeneracies=None,
                          temperature: float = DEFAULT_POPULATION_TEMPERATURE):
    """Boltzmann shares, in per cent, from relative energies in kcal/mol.

    n_i / n = g_i exp(-E_i / RT) / sum_j g_j exp(-E_j / RT), with R in
    kcal/(mol K). The energies are ORCA's own relative energies, so this is the
    same ensemble read at a temperature you choose.
    """
    gas_constant = 1.98720425864083e-3   # kcal/(mol K), CODATA
    degeneracies = list(degeneracies or [1] * len(energies_kcal))
    weights = []
    for energy, degeneracy in zip(energies_kcal, degeneracies):
        exponent = -float(energy) / (gas_constant * max(float(temperature), 1e-9))
        weights.append(max(float(degeneracy), 0) * 2.718281828459045 ** max(exponent, -700.0))
    total = sum(weights)
    if total <= 0:
        return [0.0] * len(energies_kcal)
    return [100.0 * weight / total for weight in weights]


def conformers(text: str, temperature: float = DEFAULT_POPULATION_TEMPERATURE
               ) -> AnalysisSection:
    """The GOAT ensemble: energies, degeneracies and two sets of populations."""
    ensemble = orca_parser.parse_goat_ensemble(text)
    if ensemble is None:
        return AnalysisSection(
            CONFORMERS, "Conformer Analysis",
            missing=(
                "This output has no GOAT final ensemble table, so there are no "
                "conformers to show. Run a job with GOAT on the keywords line: "
                "the GOAT job type writes that table, and so does any job with "
                "GOAT added to it."
            ),
        )
    energies = [conformer.relative_kcal for conformer in ensemble.conformers]
    degeneracies = [conformer.degeneracy for conformer in ensemble.conformers]
    ours = boltzmann_populations(energies, degeneracies, temperature)
    rows = tuple(
        (str(conformer.index), f"{conformer.relative_kcal:.3f}",
         str(conformer.degeneracy), f"{conformer.percent:.2f}",
         f"{conformer.cumulative:.2f}", f"{share:.2f}")
        for conformer, share in zip(ensemble.conformers, ours)
    )
    indices = tuple(conformer.index for conformer in ensemble.conformers)
    spectrum = conformer_spectrum(indices, ours, temperature)
    note = conformer_note(ensemble, len(energies), temperature)
    return AnalysisSection(
        CONFORMERS, "Conformer Analysis",
        headers=("Conformer", "Energy (kcal/mol)", "Degeneracy", "ORCA % total",
                 "ORCA % cumulative", f"Boltzmann % at {temperature:g} K"),
        rows=rows, note=note, spectrum_kind="conformers",
        spectrum_payload=spectrum, temperature=temperature,
        population_payload=(indices, tuple(energies), tuple(degeneracies), ensemble),
    )


def conformer_spectrum(indices, shares, temperature: float):
    """The population sticks, so a new temperature redraws the same plot."""
    peaks = tuple(
        spectra.Peak(index + 1, share, str(index))
        for index, share in zip(indices, shares) if share > 0.0
    )
    return spectra.Spectrum(
        title="Conformer populations",
        x_label="Conformer",
        y_label="Population (%)",
        peaks=peaks,
        x_range=(0.0, float(len(indices)) + 1.0),
        caption=(
            f"Boltzmann populations of the {len(indices)} conformers GOAT found, "
            f"computed here at {temperature:g} K from ORCA's relative energies."
        ),
    )


def conformer_note(ensemble, count: int, temperature: float) -> str:
    """The line under the table, rewritten when the temperature changes."""
    note = (
        f"{count} conformers. ORCA's own shares are at its ensemble "
        f"temperature ({ensemble.temperature:g} K) and are printed in the output; "
        f"the last column is the Boltzmann share computed here at {temperature:g} K "
        "from the same relative energies and degeneracies."
    )
    if ensemble.lowest_energy_eh is not None:
        note += f" Lowest energy conformer: {ensemble.lowest_energy_eh:.6f} Eh."
    if ensemble.sconf is not None:
        note += (f" ORCA's conformational entropy {ensemble.sconf:g} cal/(mol K), "
                 f"conformational Gibbs energy {ensemble.gconf:g} kcal/mol."
                 if ensemble.gconf is not None else
                 f" ORCA's conformational entropy {ensemble.sconf:g} cal/(mol K).")
    if ensemble.ensemble_file:
        note += (" The geometries are in " + ensemble.ensemble_file +
                 " beside the output, one per conformer in this order.")
    return note


def fukui(text: str) -> AnalysisSection:
    """The current run's Mulliken charges, ready for the two other states.

    Condensed Fukui functions need three states, and this program holds one run
    at a time, so the view asks for the other two files. What the section
    carries is the charges of the run in the window, and the arithmetic is
    stated so nothing about it has to be taken on trust.
    """
    charges = orca_parser.parse_mulliken_charges(text)
    if not charges:
        return AnalysisSection(
            FUKUI, "Fukui Indices",
            missing=(
                "This output has no MULLIKEN ATOMIC CHARGES table, so there are "
                "no charges to work from. Run a Single Point, or any job that "
                "converges an SCF: every one of them prints that table."
            ),
        )
    rows = tuple((str(charge.index), charge.symbol, f"{charge.charge:.6f}")
                 for charge in charges)
    note = (
        "f- = q(N) - q(N-1), f+ = q(N+1) - q(N), f0 = (f+ + f-)/2, from the "
        "Mulliken charges of the neutral, the cation and the anion. The charges "
        "below are from this run; choose the two other output files in the view. "
        "The atom lists must match: three runs of different molecules would give "
        "numbers that mean nothing."
    )
    return AnalysisSection(
        FUKUI, "Fukui Indices",
        headers=("Atom", "Element", "Mulliken charge (this run)"),
        rows=rows, note=note, file_kind="fukui",
    )


def vibronic(text: str) -> AnalysisSection:
    """Where the vibronic spectrum is: ORCA writes it to a file, not the output."""
    section = AnalysisSection(
        VIBRONIC, "ESD Vibronic",
        missing=(
            "This output has no ESD spectrum. Run an ESD job (ESD Absorption, "
            "ESD Fluorescence or ESD Phosphorescence): ORCA writes the vibronic "
            "spectrum to BASENAME.spectrum beside the output rather than "
            "printing the curve."
        ),
    )
    match = orca_parser.parse_esd_spectrum_reference(text)
    if match is None:
        return section
    return AnalysisSection(
        VIBRONIC, "ESD Vibronic",
        headers=("What ORCA wrote", "File", "Where it is"),
        rows=((f"{match[0]} spectrum", match[1], "beside the output"),),
        note=(f"ORCA wrote the {match[0]} spectrum to {match[1]}, beside the "
              "output. The curve is in that file, not in the log: the view plots "
              "the file, with the line shape and width ORCA itself used."),
        file_kind="esd_spectrum", file_name=match[1],
    )


SECTIONS = {
    MO_ENERGY: mo_energy,
    IR_RAMAN: ir_raman,
    THERMODYNAMIC: thermodynamic,
    TD_DFT: td_dft,
    NMR: nmr,
    MASS_SPEC: mass_spectroscopy,
    CONFORMERS: conformers,
    FUKUI: fukui,
    VIBRONIC: vibronic,
}

# The order they appear in the menu.
MENU_ORDER = (MO_ENERGY, IR_RAMAN, THERMODYNAMIC, TD_DFT, NMR, MASS_SPEC,
              CONFORMERS, FUKUI, VIBRONIC)

MENU_LABELS = {
    MO_ENERGY: "MO Energy",
    IR_RAMAN: "IR / Raman Modes",
    THERMODYNAMIC: "Thermodynamic",
    TD_DFT: "TD DFT",
    NMR: "1H / 13C NMR / J",
    MASS_SPEC: "Mass Spectroscopy",
    CONFORMERS: "Conformer Analysis",
    FUKUI: "Fukui Indices",
    VIBRONIC: "ESD Vibronic",
}


def section(key: str, text: str) -> AnalysisSection:
    return SECTIONS[key](text)
