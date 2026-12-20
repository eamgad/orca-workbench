"""Job types: the ORCA 7 input each one needs.

Every entry here was written against the ORCA 7.0 manual, and the section it
came from is named on the entry. A job type whose input I could not confirm is
listed with status "not-grounded" and a plain reason: the window shows it
disabled and will not write a half-input for it.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .geometry import ATOMIC_NUMBER
from .orca_input import InputError

READY = "ready"            # the form has everything it needs
NEEDS_INPUT = "needs-input"  # ready, but asks the form for one more value
NOT_GROUNDED = "not-grounded"  # cannot be written correctly yet


@dataclass(frozen=True)
class JobType:
    key: str
    label: str
    keywords: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    status: str = READY
    reason: str = ""
    source: str = ""


JOB_TYPES: tuple[JobType, ...] = (
    JobType("single_point", "Single Point", source="4.1 Geometry Optimization"),
    JobType(
        "optimization", "Optimization", ("Opt",),
        source="4.1 Geometry Optimization",
    ),
    JobType(
        "frequency", "Frequency", ("Freq",),
        source="4.3 Vibrational Frequencies",
    ),
    JobType(
        "opt_freq", "Opt + Freq", ("Opt", "Freq"),
        source="4.3 Vibrational Frequencies",
    ),
    JobType(
        "optts_freq", "OptTS + Freq", ("OptTS", "Freq"),
        needs=("hessian",),
        source="4.4 Transition State Searches",
    ),
    JobType(
        "irc", "IRC", ("IRC",),
        needs=("irc_direction",),
        source="4.6 Intrinsic Reaction Coordinate",
    ),
    JobType(
        "freq_irc", "Freq + IRC", ("Freq", "IRC"),
        needs=("irc_direction",),
        source="4.6 Intrinsic Reaction Coordinate",
    ),
    JobType(
        "optts_irc", "OptTS + IRC", ("OptTS", "IRC"),
        needs=("hessian", "irc_direction"),
        source="4.4 / 4.6",
    ),
    JobType(
        "optts_freq_irc", "OptTS + Freq + IRC", ("OptTS", "Freq", "IRC"),
        needs=("hessian", "irc_direction"),
        source="4.4 / 4.6",
    ),
    JobType(
        "numfreq_raman", "NumFreq + Raman",
        status=NOT_GROUNDED,
        reason=(
            "Raman intensities need a switch I have not confirmed in the ORCA 7 "
            "manual, and a numerical frequency job that silently drops them "
            "would be worse than no button."
        ),
    ),
    JobType(
        "relaxed_scan", "Relaxed Scan", ("Opt",),
        needs=("scan",),
        source="4.2 Surface Scans",
    ),
    JobType(
        "unrelaxed_scan", "Unrelaxed Scan",
        status=NOT_GROUNDED,
        reason=(
            "The unrelaxed (rigid) scan keyword for ORCA 7 is not confirmed in "
            "the manual sections I have read, so I will not guess at it."
        ),
    ),
    JobType(
        "scants", "ScanTS", ("ScanTS",),
        needs=("scan",),
        source="4.4 Transition State Searches",
    ),
    JobType(
        "scants_freq", "ScanTS + Freq", ("ScanTS", "Freq"),
        needs=("scan",),
        source="4.4 Transition State Searches",
    ),
    JobType(
        "nmr", "NMR Shielding", ("NMR",),
        needs=("nuclei",),
        source="5.9 NMR Chemical Shifts",
    ),
    JobType(
        "tddft_absorption", "TDDFT Absorption",
        needs=("roots",),
        source="5.7 Excited States via RPA, CIS, TD-DFT",
    ),
    JobType(
        "tddft_fluorescence", "TDDFT Fluorescence / S1 Opt", ("Opt",),
        needs=("roots", "excited_root"),
        source="5.7 Excited States via RPA, CIS, TD-DFT",
    ),
    JobType(
        "esd_s0_opt", "ESD: S0 Opt + Hess",
        status=NOT_GROUNDED,
        reason=(
            "The ESD job-type keywords beyond ESD(ISC) are not confirmed yet; "
            "the ESD chapter of the manual is long and I have only verified one."
        ),
    ),
    JobType(
        "esd_s1_opt", "ESD: S1 Opt + Hess", status=NOT_GROUNDED,
        reason="Same as ESD: S0 Opt + Hess: the job keyword is not confirmed.",
    ),
    JobType(
        "esd_t1_opt", "ESD: T1 Opt + Hess", status=NOT_GROUNDED,
        reason="Same as ESD: S0 Opt + Hess: the job keyword is not confirmed.",
    ),
    JobType(
        "esd_absorption", "ESD Absorption (FC/HT)", status=NOT_GROUNDED,
        reason="The ESD absorption job keyword is not confirmed yet.",
    ),
    JobType(
        "esd_fluorescence", "ESD Fluorescence (FC/HT)", status=NOT_GROUNDED,
        reason="The ESD fluorescence job keyword is not confirmed yet.",
    ),
    JobType(
        "esd_phosphorescence", "ESD Phosphorescence (FC/HT + SOC)",
        status=NOT_GROUNDED,
        reason="The ESD phosphorescence job keyword is not confirmed yet.",
    ),
    JobType(
        "esd_isc", "ESD Intersystem Crossing (ISC)", status=NOT_GROUNDED,
        reason=(
            "ESD(ISC) is confirmed, but it needs the two Hessian files and a "
            "SOCME the form does not collect yet."
        ),
    ),
    JobType(
        "oniom2", "Multiscale QM/XTB (ONIOM2)", status=NOT_GROUNDED,
        reason=(
            "The ONIOM2 layer definition block for ORCA 7 is not confirmed, and "
            "a layer definition guessed wrong would run the wrong chemistry."
        ),
    ),
)

BY_KEY = {job.key: job for job in JOB_TYPES}

# What each "needs" entry means, in the words the form shows.
NEEDS_TEXT = {
    "hessian": "a Hessian for the TS search (Calc_Hess true)",
    "scan": "the coordinate to scan, for example 'B 0 1 = 1.35, 1.10, 12'",
    "irc_direction": "the IRC direction: both, forward or backward",
    "roots": "how many excited states to compute",
    "excited_root": "which excited state to optimise (1 = S1)",
    "nuclei": "which nuclei to shield, for example 'all H { shift }'",
}


@dataclass
class JobOptions:
    """The extra values some job types need from the form."""

    scan_coordinate: str = ""
    irc_direction: str = "both"
    roots: int = 10
    excited_root: int = 1
    nuclei: list[str] = field(default_factory=lambda: ["all H { shift }", "all C { shift }"])
    hessian: bool = True


def job_type(key: str) -> JobType:
    try:
        return BY_KEY[key]
    except KeyError as error:
        raise InputError(f"Unknown job type {key!r}.") from error


def keyword_line(job: JobType, method: str, basis: str, extra: str = "") -> str:
    """The ! line for a job type, without the coordinates."""
    parts = [method.strip(), basis.strip()]
    parts.extend(job.keywords)
    tail = " ".join(extra.split())
    if tail:
        parts.append(tail)
    return "! " + " ".join(part for part in parts if part)


def _irc_block(options: JobOptions) -> list[str]:
    direction = (options.irc_direction or "both").strip().lower()
    if direction not in {"both", "forward", "backward"}:
        raise InputError(
            "The IRC direction has to be both, forward or backward, not "
            f"{options.irc_direction!r}."
        )
    if direction == "both":
        return []  # both is what ORCA does when no Direction is given
    return ["%irc", f"  Direction {direction}", "end"]


def _scan_block(options: JobOptions) -> list[str]:
    coordinate = " ".join((options.scan_coordinate or "").split())
    if not coordinate:
        raise InputError(
            "A scan needs the coordinate to scan, for example "
            "'B 0 1 = 1.35, 1.10, 12' (bond between atoms 0 and 1, from 1.35 to "
            "1.10 Å in 12 steps)."
        )
    kind = coordinate.split()[0].upper()
    if kind not in {"B", "A", "D", "G"}:
        raise InputError(
            "A scan coordinate starts with B (bond), A (angle), D (dihedral) or "
            f"G (general internal coordinate), not {kind!r}."
        )
    if "=" not in coordinate:
        raise InputError(
            "A scan coordinate needs '=', for example 'B 0 1 = 1.35, 1.10, 12'."
        )
    return ["%geom", "  scan", f"    {coordinate}", "  end", "end"]


def _tddft_block(job: JobType, options: JobOptions) -> list[str]:
    roots = int(options.roots)
    if roots < 1:
        raise InputError("The number of excited states has to be 1 or more.")
    lines = ["%tddft", f"  NRoots {roots}"]
    if job.key == "tddft_fluorescence":
        root = int(options.excited_root)
        if root < 1:
            raise InputError("The excited state to optimise has to be 1 or more.")
        lines.append(f"  IRoot {root}")
    lines.append("end")
    return lines


def _eprnmr_block(options: JobOptions) -> list[str]:
    lines = ["%eprnmr"]
    for entry in options.nuclei:
        text = " ".join(entry.split())
        if not text:
            continue
        lowered = text.lower()
        if lowered.startswith("nuclei"):
            # Accept the line as ORCA writes it too, and normalise it.
            text = text[len("nuclei"):].lstrip(" =").strip()
        if not text:
            raise InputError("An NMR nuclei entry cannot be empty.")
        # It has to name something: 'all', or an element symbol, optionally
        # with an isotope in front, and optionally followed by { shift }.
        words = text.replace("{", " ").replace("}", " ").split()
        named = any(
            word.lower() == "all"
            or word in ATOMIC_NUMBER
            or (word.isdigit() and len(word) <= 3)
            for word in words
        )
        if not named:
            raise InputError(
                f"{text!r} does not name any nuclei. Write something like "
                "'all H { shift }' or '13 C { shift }'."
            )
        lines.append(f"  Nuclei = {text}")
    if len(lines) == 1:
        raise InputError("An NMR job needs at least one nuclei selection.")
    lines.append("end")
    return lines


def blocks_for(job: JobType, options: JobOptions | None = None) -> list[str]:
    """The %blocks a job type needs, in order, or [] for none."""
    if job.status == NOT_GROUNDED:
        raise InputError(f"{job.label} is not available yet: {job.reason}")
    options = options or JobOptions()
    lines: list[str] = []

    if "hessian" in job.needs and options.hessian:
        lines.extend(["%geom", "  Calc_Hess true", "end"])
    if "scan" in job.needs:
        lines.extend(_scan_block(options))
    if "irc_direction" in job.needs:
        lines.extend(_irc_block(options))
    if "roots" in job.needs:
        lines.extend(_tddft_block(job, options))
    if "nuclei" in job.needs:
        lines.extend(_eprnmr_block(options))
    return lines


def input_text(job: JobType, method: str, basis: str, extra: str, charge: int,
               multiplicity: int, atoms, options: JobOptions | None = None,
               comment: str = "") -> str:
    """The whole ORCA input file for a job type."""
    if not atoms:
        raise InputError("There is no geometry loaded, so there is nothing to run.")
    lines = [keyword_line(job, method, basis, extra)]
    blocks = blocks_for(job, options)
    if blocks:
        lines.append("")
        lines.extend(blocks)
    lines.append("")
    if comment:
        for part in comment.splitlines():
            lines.append("# " + part.strip())
        lines.append("")
    lines.append(f"* xyz {charge} {multiplicity}")
    lines.extend(atom.as_xyz_line() for atom in atoms)
    lines.append("*")
    return "\n".join(lines) + "\n"
