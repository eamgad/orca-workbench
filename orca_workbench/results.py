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
FREQUENCY_JOBS = frozenset({
    "frequency", "opt_freq", "optts_freq", "scants_freq",
    "freq_irc", "optts_freq_irc",
})


def _geometry_text(atoms) -> str:
    return "\n".join(
        f"{atom.symbol:2s} {atom.x:10.6f} {atom.y:10.6f} {atom.z:10.6f}"
        for atom in atoms
    )


def job_rows(key: str, text: str) -> tuple[list[tuple[str, str | None]], str]:
    """The rows this job type reports, and the final geometry as text."""
    rows: list[tuple[str, str | None]] = []
    geometry = ""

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
            detail = (
                f"{len(real)} mode(s) above zero, "
                f"{len(frequencies.imaginary)} imaginary"
            )
            if real:
                detail += f", {min(real):.2f} to {max(real):.2f} cm**-1"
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

    return rows, geometry
