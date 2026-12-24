"""What each job type's own output reports, row by row.

Every value here is read out of the output text. A row whose value is None
means the output did not contain that number, and the panel prints
"not reported" for it rather than a zero or a guess.
"""
from __future__ import annotations

from . import parser as orca_parser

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
