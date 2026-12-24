"""What each job type's own output reports, row by row.

Every value here is read out of the output text. A row whose value is None
means the output did not contain that number, and the panel prints
"not reported" for it rather than a zero or a guess.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import parser as orca_parser

# The partition coefficient, from the two solvated Gibbs energies. The constants
# are on screen as well as here, so the arithmetic can be checked by hand:
# 627.5095 kcal/mol per Hartree, and 2.303RT = 1.3643 kcal/mol at 298.15 K.
LOGP_KCAL_PER_EH = 627.5095
LOGP_2_303_RT = 1.3643
LOGP_TEMPERATURE_K = 298.15
LOGP_SOLVENTS = ("1-octanol", "water")

OPTIMISATION_JOBS = frozenset({
    "optimization", "opt_freq", "optts_freq",
})
IRC_SCAN_JOBS = frozenset({
    "irc", "freq_irc", "optts_irc", "optts_freq_irc",
    "relaxed_scan", "scants", "scants_freq",
})
NMR_JOBS = frozenset({"nmr"})
TDDFT_JOBS = frozenset({"tddft_absorption", "tddft_fluorescence"})
FREQUENCY_JOBS = frozenset({
    "frequency", "opt_freq", "optts_freq", "scants_freq",
    "freq_irc", "optts_freq_irc",
})


def _geometry_text(atoms) -> str:
    return "\n".join(
        f"{atom.symbol:2s} {atom.x:10.6f} {atom.y:10.6f} {atom.z:10.6f}"
        for atom in atoms
    )


@dataclass(frozen=True)
class LogpResult:
    """logP from two solvated Gibbs energies, and the reason when it cannot be."""

    g_octanol: float | None
    g_water: float | None
    delta_eh: float | None = None
    delta_kcal: float | None = None
    logp: float | None = None
    reason: str = ""


def logp_from_gibbs(g_octanol: float | None,
                    g_water: float | None) -> LogpResult:
    """logP = -dG / (2.303 RT), with dG = G(octanol) - G(water).

    dG is the free energy of moving the molecule from water into octanol, so a
    molecule that is happier in octanol has dG < 0 and logP > 0. Both energies
    are the ones ORCA printed for the two solvated runs; nothing is estimated
    here.
    """
    if g_octanol is None and g_water is None:
        return LogpResult(None, None, reason=(
            "Neither run reported a Gibbs free energy, so there is no logP to "
            "compute."
        ))
    if g_octanol is None:
        return LogpResult(g_octanol, g_water, reason=(
            "The 1-octanol run did not report a Gibbs free energy, so there is "
            "no logP to compute."
        ))
    if g_water is None:
        return LogpResult(g_octanol, g_water, reason=(
            "The water run did not report a Gibbs free energy, so there is no "
            "logP to compute."
        ))
    delta_eh = g_octanol - g_water
    delta_kcal = delta_eh * LOGP_KCAL_PER_EH
    return LogpResult(
        g_octanol=g_octanol,
        g_water=g_water,
        delta_eh=delta_eh,
        delta_kcal=delta_kcal,
        logp=-delta_kcal / LOGP_2_303_RT,
    )


def logp_rows(octanol_text: str, water_text: str, method: str = "",
              basis: str = "") -> tuple[list[tuple[str, str | None]], str, str]:
    """The summary rows for a partition job: both energies, the gap, and logP."""
    octanol = orca_parser.parse_thermochemistry(octanol_text)
    water = orca_parser.parse_thermochemistry(water_text)
    result = logp_from_gibbs(octanol.gibbs, water.gibbs)
    rows: list[tuple[str, str | None]] = [
        ("Gibbs energy, 1-octanol",
         None if result.g_octanol is None else f"{result.g_octanol:.8f} Eh"),
        ("Gibbs energy, water",
         None if result.g_water is None else f"{result.g_water:.8f} Eh"),
    ]
    block = ""
    if result.logp is None:
        rows.append(("Transfer dG (octanol - water)", None))
        rows.append(("logP (computed estimate)", None))
        rows.append(("Why no logP", result.reason))
    else:
        rows.append((
            "Transfer dG (octanol - water)",
            f"{result.delta_eh:+.8f} Eh = {result.delta_kcal:+.4f} kcal/mol",
        ))
        rows.append(("logP (computed estimate)", f"{result.logp:+.2f}"))
        level = f"{method}/{basis} " if method or basis else ""
        rows.append((
            "What it rests on",
            f"SMD solvation, {level}Opt NumFreq D4, "
            f"{LOGP_TEMPERATURE_K:.2f} K, 2.303RT = {LOGP_2_303_RT} kcal/mol. "
            "A computed estimate, not a measured partition coefficient.",
        ))
        block = "\n".join(
            [
                f"Gibbs energy, 1-octanol   {result.g_octanol:18.8f} Eh",
                f"Gibbs energy, water       {result.g_water:18.8f} Eh",
                f"dG = G(octanol) - G(water) = {result.delta_eh:+.8f} Eh",
                f"   = {result.delta_eh:+.8f} x {LOGP_KCAL_PER_EH} "
                f"= {result.delta_kcal:+.4f} kcal/mol",
                f"logP = -dG / (2.303 RT) = -({result.delta_kcal:+.4f}) / "
                f"{LOGP_2_303_RT} = {result.logp:+.2f}",
                f"T = {LOGP_TEMPERATURE_K:.2f} K",
            ]
        )
    return rows, block, "The arithmetic, from the two runs"


def logp_report_text(g_octanol: float, g_water: float, octanol_out: str,
                     water_out: str, octanol_in: str, water_in: str,
                     method: str = "", basis: str = "", molecule: str = "",
                     atoms: int = 0, written: str = "", version: str = "") -> str:
    """The plain-text logP result that goes beside the two .out files.

    It holds everything the number rests on, so it can be read without the
    window and pasted into a paper: both energies with the run each came from,
    the transfer free energy, the level of theory and solvent model, the
    temperature and the constant, the date, and the two inputs.
    """
    result = logp_from_gibbs(g_octanol, g_water)
    level = " ".join(part for part in (method.strip(), basis.strip()) if part)
    lines = [
        "Octanol/water partition coefficient (logP)",
        "==========================================",
        "",
        "A computed estimate from SMD solvation, not a measured partition",
        "coefficient.",
        "",
        f"Molecule      {molecule or 'unknown'}"
        + (f" ({atoms} atoms)" if atoms else ""),
        f"Level         {level} Opt NumFreq D4",
        "Solvent model SMD (CPCM), 1-octanol and water",
        f"Temperature   {LOGP_TEMPERATURE_K:.2f} K",
        f"2.303 RT      {LOGP_2_303_RT} kcal/mol",
        f"kcal per Eh   {LOGP_KCAL_PER_EH}",
        "",
        "Gibbs energies, as ORCA printed them",
        f"  1-octanol   {g_octanol:18.8f} Eh   ({octanol_out})",
        f"  water       {g_water:18.8f} Eh   ({water_out})",
        "",
        "Transfer free energy, water -> 1-octanol",
        "  dG = G(1-octanol) - G(water)",
        f"     = {g_octanol:.8f} - ({g_water:.8f})",
        f"     = {result.delta_eh:+.8f} Eh",
        f"     = {result.delta_eh:+.8f} x {LOGP_KCAL_PER_EH} "
        f"= {result.delta_kcal:+.4f} kcal/mol",
        "",
        "logP = -dG / (2.303 RT)",
        f"     = -({result.delta_kcal:+.4f}) / {LOGP_2_303_RT} "
        f"= {result.logp:+.2f}",
        "",
        "Inputs",
        f"  {octanol_in}",
        f"  {water_in}",
        "",
    ]
    if written:
        lines.append(
            f"Written {written}" + (f" by ORCA Workbench {version}." if version else ".")
        )
    return "\n".join(lines) + "\n"


def _step_summary(role: str, text: str) -> str | None:
    """The few numbers one chain step reports, in one line."""
    energy = orca_parser.parse_final_energy_eh(text)
    parts = []
    if energy is not None:
        parts.append(f"E = {energy:.8f} Eh")
    frequencies = orca_parser.parse_frequencies(text)
    if frequencies is not None:
        real = frequencies.real_modes
        if real:
            parts.append(f"lowest mode {min(real):.2f} cm**-1")
        parts.append(f"{len(frequencies.imaginary)} imaginary")
    if role == "s1" or role == "t1":
        states = orca_parser.parse_tddft_states(text)
        if states:
            lowest = min(states, key=lambda state: state.energy_cm)
            parts.append(
                f"lowest excitation {lowest.energy_cm:.1f} cm**-1 "
                f"({lowest.wavelength_nm:.1f} nm)"
            )
    return ", ".join(parts) if parts else None


def esd_chain_rows(step_outputs, spectrum_key: str, spectrum_text: str,
                   files=()) -> tuple[list[tuple[str, str | None]], str, str]:
    """The whole chain in order: each step's numbers, then the spectrum.

    ``step_outputs`` is [(label, output text)] in the order the chain ran them.
    """
    rows: list[tuple[str, str | None]] = []
    for index, (label, text) in enumerate(step_outputs, start=1):
        rows.append((f"{index}. {label}", _step_summary(
            label.split()[0].lower(), text
        )))
    spectrum_rows, spectrum_block, _label = job_rows(spectrum_key, spectrum_text)
    rows.extend(spectrum_rows)
    # The spectrum's own band maximum, from the absorption table the run prints,
    # and the rotatory strengths when ORCA printed its CD table as well.
    states = orca_parser.parse_tddft_states(spectrum_text)
    if states:
        strongest = max(states, key=lambda state: state.fosc)
        rows.append((
            "Band maximum",
            f"{strongest.wavelength_nm:.1f} nm (state {strongest.state}, "
            f"f = {strongest.fosc:.6f})",
        ))
    cd = orca_parser.parse_cd_spectrum(spectrum_text)
    if cd:
        largest = max(cd, key=lambda row: abs(row.rotatory))
        rows.append((
            "Rotatory strengths",
            f"{len(cd)} in the CD spectrum; largest |R| = {largest.rotatory:.5f} "
            f"(1e-40 cgs) at {largest.wavelength_nm:.1f} nm",
        ))
    block_lines = []
    if files:
        block_lines.append("Files, in the order the chain wrote them")
        for index, (label, name) in enumerate(files, start=1):
            block_lines.append(f"  {index}. {label:26s} {name}")
    if spectrum_block:
        block_lines.append("")
        block_lines.append(spectrum_block)
    return rows, "\n".join(block_lines), "Files and the spectrum table"


def job_rows(key: str, text: str) -> tuple[list[tuple[str, str | None]], str, str]:
    """The rows this job type reports, and the text block that goes with them.

    The third value is the heading for that block, empty when there is none.
    """
    rows: list[tuple[str, str | None]] = []
    geometry = ""
    block_label = ""

    if key in OPTIMISATION_JOBS:
        info = orca_parser.parse_optimization(text)
        rows.append(("Optimisation", info.detail))
        blocks = orca_parser.parse_all_cartesian_coordinates(text)
        if blocks:
            geometry = _geometry_text(blocks[-1])

    if key in IRC_SCAN_JOBS:
        blocks = orca_parser.parse_all_cartesian_coordinates(text)
        if not blocks:
            rows.append(("Start geometry", None))
            rows.append(("End geometry", None))
        elif len(blocks) == 1:
            rows.append(("Geometries printed", "1"))
            geometry = _geometry_text(blocks[0])
        else:
            rows.append(("Geometries printed", str(len(blocks))))
            geometry = (
                "start:\n" + _geometry_text(blocks[0])
                + "\n\nend:\n" + _geometry_text(blocks[-1])
            )

    if key in FREQUENCY_JOBS:
        frequencies = orca_parser.parse_frequencies(text)
        if frequencies is None:
            rows.append(("Frequencies", None))
        else:
            real = frequencies.real_modes
            detail = f"{len(real)} mode(s)"
            if real:
                detail += f", {min(real):.2f}-{max(real):.2f} cm**-1"
            detail += f", {len(frequencies.imaginary)} imaginary"
            rows.append(("Frequencies", detail))
        thermo = orca_parser.parse_thermochemistry(text)
        rows.append(("Zero point energy",
                     None if thermo.zpe is None else f"{thermo.zpe:.8f} Eh"))
        rows.append(("Total thermal correction",
                     None if thermo.thermal_correction is None
                     else f"{thermo.thermal_correction:.8f} Eh"))
        rows.append(("Total enthalpy",
                     None if thermo.enthalpy is None else f"{thermo.enthalpy:.8f} Eh"))
        rows.append(("Entropy correction",
                     None if thermo.entropy is None else f"{thermo.entropy:.8f} Eh"))
        rows.append(("Final Gibbs free energy",
                     None if thermo.gibbs is None else f"{thermo.gibbs:.8f} Eh"))

    if key == "numfreq_raman":
        modes = orca_parser.parse_raman_spectrum(text)
        if modes is None:
            rows.append(("Raman spectrum", None))
        else:
            strongest = max(modes, key=lambda mode: mode.activity)
            rows.append(("Raman modes", str(len(modes))))
            rows.append((
                "Strongest Raman line",
                f"mode {strongest.mode}: {strongest.frequency:.2f} cm**-1, "
                f"activity {strongest.activity:.6f}",
            ))
            geometry = "\n".join(
                f"mode {mode.mode:>3d}  {mode.frequency:9.2f} cm**-1  "
                f"activity {mode.activity:10.6f}  depol. {mode.depolarization:.4f}"
                for mode in modes
            )
            block_label = "Raman spectrum"

    if key in NMR_JOBS:
        shieldings = orca_parser.parse_nmr_shieldings(text)
        if shieldings is None:
            rows.append(("Shieldings", None))
        else:
            values = [row.isotropic for row in shieldings]
            rows.append(("Shieldings", f"{len(shieldings)} nuclei"))
            rows.append((
                "Isotropic range",
                f"{min(values):.3f} to {max(values):.3f} ppm",
            ))
            geometry = "\n".join(
                f"{row.element}{row.index:<3d} {row.isotropic:10.3f} ppm"
                f"  anisotropy {row.anisotropy:9.3f}"
                for row in shieldings
            )
            block_label = "Shieldings"

    if key in TDDFT_JOBS:
        states = orca_parser.parse_tddft_states(text)
        # The CD spectrum is the table ORCA prints beside the absorption one,
        # and its R column is the rotatory strength of each transition. It is
        # not an optical rotation, and the window never presents it as one.
        cd = orca_parser.parse_cd_spectrum(text)

        def rotatory_for(wavelength_nm: float) -> float | None:
            """The R of the CD row at this wavelength, when there is one.

            The two tables list the same transitions, and their wavelengths
            agree to the printed precision; anything further apart is a
            different transition and is left alone.
            """
            best = None
            for row in cd or []:
                if abs(row.wavelength_nm - wavelength_nm) <= 0.6:
                    if best is None or abs(row.wavelength_nm - wavelength_nm) < abs(
                        best.wavelength_nm - wavelength_nm
                    ):
                        best = row
            return None if best is None else best.rotatory
        if states is None:
            rows.append(("Excited states", None))
        else:
            rows.append(("Excited states", f"{len(states)} in the absorption table"))
            strongest = max(states, key=lambda state: state.fosc)
            rows.append((
                "Strongest transition",
                f"state {strongest.state}: {strongest.energy_cm:.1f} cm**-1 "
                f"({strongest.wavelength_nm:.1f} nm), f = {strongest.fosc:.6f}",
            ))
            geometry = "\n".join(
                f"state {state.state:>3d}  {state.energy_cm:10.1f} cm**-1"
                f"  {state.wavelength_nm:8.1f} nm  f = {state.fosc:.6f}"
                + (
                    f"  R = {rotatory_for(state.wavelength_nm):.5f}"
                    if rotatory_for(state.wavelength_nm) is not None else ""
                )
                for state in states
            )
            block_label = "Absorption table"
        if cd is None:
            rows.append(("Rotatory strengths", None))
        else:
            largest = max(cd, key=lambda row: abs(row.rotatory))
            rows.append(("Rotatory strengths", f"{len(cd)} in the CD spectrum"))
            rows.append((
                "Largest |R|",
                f"{largest.transition}: R = {largest.rotatory:.5f} "
                f"(1e-40 cgs) at {largest.wavelength_nm:.1f} nm",
            ))
            if geometry:
                block_label = "Absorption table, with R from the CD spectrum"

    esd = orca_parser.parse_esd(text)
    if esd.rate is not None or esd.spectrum is not None:
        if esd.rate is None:
            rows.append(("Rate constant", None))
        else:
            rows.append((
                f"{esd.kind.capitalize()} rate constant",
                f"{esd.rate:.6e} s**-1",
            ))
        if esd.fc_percent is None:
            rows.append(("FC / HT share", None))
        else:
            rows.append((
                "FC / HT share",
                f"{esd.fc_percent:.2f}% FC, {esd.ht_percent:.2f}% HT",
            ))
        rows.append(("Spectrum file", esd.spectrum))

    return rows, geometry, block_label
