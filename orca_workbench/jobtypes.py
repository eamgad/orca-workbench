"""Job types: the ORCA 7 input each one needs.

Every entry here was written against the ORCA 7.0 manual, and the section it
came from is named on the entry. A job type whose input I could not confirm is
listed with status "not-grounded" and a plain reason: the window shows it
disabled and will not write a half-input for it.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field, replace

from .geometry import ATOMIC_NUMBER
from .orca_input import InputError, check_method_and_basis, require_ascii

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
    note: str = ""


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
        "numfreq_raman", "NumFreq + Raman", ("NumFreq", "Raman"),
        source="5.19.4 Raman Spectra",
    ),
    JobType(
        "relaxed_scan", "Relaxed Scan", ("Opt",),
        needs=("scan",),
        source="4.2 Surface Scans",
    ),
    JobType(
        "unrelaxed_scan", "Unrelaxed Scan", (),
        needs=("scan",),
        source="2.3.3 Run Types (Table 2.5, RunTyp Scan), 4.2 Surface Scans",
        note=(
            "Unrelaxed scan. ORCA 7.0 has no Scan simple keyword - Table 2.4 "
            "lists Energy, EnGrad, Opt, MD and the rest, not Scan - so the run "
            "type is asked for in %method as RunTyp Scan (Table 2.5, alias "
            "Trajectory), and the coordinate is the same %geom scan line the "
            "relaxed scan uses (Table 4.6)."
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
        "esd_s0_opt", "ESD: S0 Opt + Hess", ("Opt", "Freq"),
        source="5.6.1 ESD: the ground-state Hessian",
    ),
    JobType(
        # The excited state's Hessian is numerical: 4.7 allows an analytic
        # Hessian for SCF methods and only for certain excited-state methods
        # under their own restrictions, while 5.7 promises analytic excited
        # state gradients, and the excited-state chapter points at a numerical
        # frequency calculation to verify an excited-state stationary point.
        "esd_s1_opt", "ESD: S1 Opt + Hess", ("Opt", "NumFreq"),
        needs=("roots", "excited_root"),
        source="5.6.1 ESD: the excited-state Hessian",
    ),
    JobType(
        "esd_t1_opt", "ESD: T1 Opt + Hess", ("Opt", "NumFreq"),
        needs=("roots",),
        source="5.6.3 ESD Phosphorescence: the triplet Hessian",
    ),
    JobType(
        "esd_absorption", "ESD Absorption (FC/HT)", ("ESD(ABS)",),
        needs=("roots", "gs_hessian", "es_hessian", "doht"),
        source="5.6.1 ESD Absorption Spectrum",
    ),
    JobType(
        "esd_fluorescence", "ESD Fluorescence (FC/HT)", ("ESD(FLUOR)",),
        needs=("roots", "gs_hessian", "es_hessian", "doht"),
        source="5.6.2 ESD Fluorescence Rates and Spectrum",
    ),
    JobType(
        "esd_phosphorescence", "ESD Phosphorescence (FC/HT + SOC)",
        ("ESD(PHOSP)",),
        needs=("roots", "gs_hessian", "ts_hessian", "doht"),
        source="5.6.3 ESD Phosphorescence Rates and Spectrum",
    ),
    JobType(
        "esd_isc", "ESD Intersystem Crossing (ISC)", ("ESD(ISC)",),
        needs=("isc_i_hessian", "isc_f_hessian", "dele", "socme"),
        source="5.6.4 ESD Intersystem Crossing",
    ),
    JobType(
        # The multiscale partition is not a run type of its own: the manual's
        # own example is "!QM/XTB BP86 def2-TZVP def2/J" with a normal run type
        # after it ("!Fast-NEB-TS NumFreq"), so the partition is a switch over
        # whichever job type is chosen. This entry is the single point on that
        # potential, and the switch is on for it.
        "oniom2", "Multiscale QM/XTB (ONIOM2)", (),
        needs=("qm_atoms", "oniom_level", "oniom_totals"),
        source="6.2.3 Subtractive QM/QM2 Method (ONIOM2)",
        note=(
            "The high-level atoms are the ones ticked in the QM column of the "
            "geometry table; everything else is left to the low level. The "
            "partition is linked to the job, not to this entry: tick Multiscale "
            "on any other job type to run that job on the same potential, for "
            "example Opt or NumFreq."
        ),
    ),
    JobType(
        # His own method, from his slide: the geometry optimised and the
        # frequencies (and so the thermochemistry) computed in each solvent,
        # one run per solvent, SMD.
        "logp", "Octanol/Water logP (SMD)", ("Opt", "NumFreq", "D4"),
        source="2.14 Implicit Solvation (CPCM/SMD); 4.7 Vibrational Frequencies",
        note=(
            "Two runs, one after the other: the same molecule optimised and its "
            "frequencies taken in 1-octanol, then in water, both with SMD. The "
            "number is the difference of the two Gibbs energies, so both runs "
            "are written from the settings on this form when you press Run."
        ),
    ),
    JobType(
        # The whole ESD chain in one entry: the ground state optimised with its
        # analytic Hessian, then the S1 (or T1) optimisation with its numerical
        # Hessian, then the spectrum, whose Hessian paths the chain fills in
        # from the files the earlier steps wrote. Nothing here asks for a file.
        "esd_chain", "ESD chain: Opt + Hess + spectrum", (),
        needs=("esd_chain",),
        source="5.6 Excited State Dynamics (5.6.1 to 5.6.4)",
        note=(
            "One chain, from the settings on this form: the ground state "
            "optimised and its Hessian taken, then the excited state optimised "
            "and its numerical Hessian taken, then the spectrum, with the "
            "Hessian paths filled in from the files those steps wrote. Choose "
            "which spectrum it ends with below; the T1 step is added only when "
            "that spectrum needs it."
        ),
    ),
    JobType(
        "optical_rotation", "Optical Rotation / ORD", (),
        status=NOT_GROUNDED,
        reason=(
            "ORCA 7 cannot compute optical rotation or an ORD curve: the "
            "manual's electrical-properties block (5.21), its TD-DFT chapter "
            "(5.7) and the manual's own index name no optical-rotation, specific-"
            "rotation or ORD keyword, and its tutorials cover ECD and VCD only. "
            "What ORCA does print is the rotatory strength of every TD-DFT "
            "transition, and TDDFT Absorption shows those."
        ),
        source="5.7 Excited States via RPA, CIS, TD-DFT (the CD spectrum it prints)",
    ),
)

# ORCA 7.0, section 6.2.2.1 and Table 6.8, "Options for QM2 for QM/QM2 and
# QM/QM2/MM methods available via simple keywords": the low-level method is
# carried by the run type itself, and the custom pair is QM/QM2 with the method
# and basis named in the %qmmm block.
MULTISCALE_LEVELS: tuple[tuple[str, str, str], ...] = (
    # key, the run type it writes, the words the form shows
    ("xtb", "QM/XTB", "XTB2 (GFN2-xTB)"),
    ("xtb1", "QM/XTB1", "XTB1 (GFN1-xTB)"),
    ("xtb0", "QM/XTB0", "XTB0 (GFN0-xTB)"),
    ("gxtb", "QM/g-XTB", "g-XTB"),
    ("gfnff", "QM/GFN-FF", "GFN-FF"),
    ("hf3c", "QM/HF-3C", "HF-3c"),
    ("pbeh3c", "QM/PBEH-3C", "PBEh-3c"),
    ("r2scan3c", "QM/R2SCAN-3C", "r2SCAN-3c"),
    ("pm3", "QM/PM3", "PM3"),
    ("am1", "QM/AM1", "AM1"),
    ("custom", "QM/QM2", "another method (QM/QM2)"),
)

MULTISCALE_RUN_TYPES = {key: run_type for key, run_type, _ in MULTISCALE_LEVELS}
MULTISCALE_LABELS = {key: label for key, _, label in MULTISCALE_LEVELS}

BY_KEY = {job.key: job for job in JOB_TYPES}

# What each "needs" entry means, in the words the form shows.
NEEDS_TEXT = {
    "hessian": "a Hessian for the TS search (Calc_Hess true)",
    "scan": "the coordinate to scan, for example 'B 0 1 = 1.35, 1.10, 12'",
    "irc_direction": "the IRC direction: both, forward or backward",
    "roots": "how many excited states to compute",
    "excited_root": "which excited state to optimise (1 = S1)",
    "nuclei": "which nuclei to shield, for example 'all H { shift }'",
    "qm_atoms": "the high-level atoms, ticked in the QM column of the table",
    "oniom_level": "the low-level method for the rest of the system",
    "oniom_totals": "the charge and multiplicity of the whole system",
    "gs_hessian": "the ground-state Hessian file",
    "es_hessian": "the excited-state Hessian file",
    "ts_hessian": "the triplet Hessian file",
    "isc_i_hessian": "the Hessian of the state the molecule starts in",
    "isc_f_hessian": "the Hessian of the state it ends in",
    "dele": "the energy difference between the two states, in cm**-1",
    "socme": "the spin-orbit coupling matrix element, real and imaginary parts",
    "doht": "whether to include the Herzberg-Teller part",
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
    # How many cores, and how much memory each of them may use (MB). 0 means
    # no %pal block, which is what the unit tests write; the window always sets
    # both, so every input it writes carries them.
    cores: int = 0
    maxcore: int = 0
    # ONIOM2: the partition, and whether this job runs on it
    multiscale: bool = False
    qm_atoms: list[int] = field(default_factory=list)
    oniom_low_level: str = "xtb"
    oniom_custom_method: str = ""
    oniom_custom_basis: str = ""
    total_charge: int = 0
    total_multiplicity: int = 1
    # ESD
    gs_hessian: str = ""
    es_hessian: str = ""
    ts_hessian: str = ""
    isc_i_hessian: str = ""
    isc_f_hessian: str = ""
    dele: str = ""
    socme_re: str = ""
    socme_im: str = ""
    doht: bool = False


def job_type(key: str) -> JobType:
    try:
        return BY_KEY[key]
    except KeyError as error:
        raise InputError(f"Unknown job type {key!r}.") from error


def multiscale_on(job: JobType, options: "JobOptions | None" = None) -> bool:
    """True when this job runs on a QM/XTB (ONIOM2) multiscale potential."""
    options = options or JobOptions()
    return job.key == "oniom2" or bool(options.multiscale)


def _multiscale_run_type(options: JobOptions) -> str:
    """The run type for the chosen low level, from the manual's Table 6.8."""
    run_type = MULTISCALE_RUN_TYPES.get(options.oniom_low_level or "xtb")
    if run_type is None:
        raise InputError(
            "The low level of a multiscale job has to be one of "
            + ", ".join(MULTISCALE_RUN_TYPES)
            + f", not {options.oniom_low_level!r}."
        )
    return run_type


def keyword_line(job: JobType, method: str, basis: str, extra: str = "",
                 options: "JobOptions | None" = None) -> str:
    """The ! line for a job type, without the coordinates."""
    options = options or JobOptions()
    parts = [method.strip(), basis.strip()]
    if multiscale_on(job, options):
        # 6.2.3: the run type comes first, then the high-level method and
        # basis, then whatever else the job type asks for:
        # "!QM/XTB BP86 def2-TZVP def2/J Fast-NEB-TS NumFreq".
        parts.insert(0, _multiscale_run_type(options))
    parts.extend(job.keywords)
    tail = " ".join(extra.split())
    if tail:
        parts.append(tail)
    return "! " + " ".join(part for part in parts if part)


# 2.14 Implicit Solvation: SMD takes the solvent by name, and ORCA's solvent
# table lists "1-octanol / octanol" and water. A partition job needs exactly
# these two; any other name is refused rather than written and hoped for.
LOGP_SOLVENTS = ("1-octanol", "water")
LOGP_KEYWORDS = ("Opt", "NumFreq", "D4")


def logp_inputs(method: str, basis: str, charge: int, multiplicity: int, atoms,
                extra: str = "", comment: str = "",
                solvents=LOGP_SOLVENTS,
                options: "JobOptions | None" = None) -> list[tuple[str, str]]:
    """The two inputs for a partition job, one per solvent.

    Both are written here, from one set of arguments, so the two runs cannot
    differ in method, basis, charge, multiplicity or geometry: the pairing is
    this function, not a promise. The second input is never rebuilt from the
    form, which may have moved on by the time the first run ends.
    """
    if not atoms:
        raise InputError("There is no geometry loaded, so there is nothing to run.")
    check_method_and_basis(method, basis)
    tail = " ".join((extra or "").split())
    inputs: list[tuple[str, str]] = []
    for solvent in solvents:
        if solvent not in LOGP_SOLVENTS:
            raise InputError(
                f"{solvent!r} is not one of the solvents this job knows "
                f"({', '.join(LOGP_SOLVENTS)})."
            )
        head = "! " + " ".join(
            part for part in (method.strip(), basis.strip(), *LOGP_KEYWORDS, tail) if part
        )
        lines = [head]
        parallel = parallel_block(options or JobOptions())
        if parallel:
            lines.append("")
            lines.extend(parallel)
        lines.extend(["", "%cpcm", "  smd true", f'  smdSolvent "{solvent}"', "end", ""])
        if comment:
            for part in comment.splitlines():
                lines.append("# " + part.strip())
            lines.append("")
        lines.append(f"* xyz {charge} {multiplicity}")
        lines.extend(atom.as_xyz_line() for atom in atoms)
        lines.append("*")
        text = "\n".join(lines) + "\n"
        require_ascii(text)
        inputs.append((solvent, text))
    return inputs


def logp_same_level(first: str, second: str) -> bool:
    """True when two partition inputs say the same method, basis and geometry."""
    def keyword_line_of(text: str) -> str:
        for line in text.splitlines():
            if line.startswith("!"):
                return " ".join(line.split())
        return ""

    def coordinates(text: str) -> list[str]:
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if line.startswith("* xyz"):
                block = [line]
                for following in lines[index + 1:]:
                    block.append(" ".join(following.split()))
                    if following.strip() == "*":
                        break
                return block
        return []

    return (keyword_line_of(first) == keyword_line_of(second)
            and coordinates(first) == coordinates(second))


# 5.6: which Hessians the chosen spectrum needs, and the job type it runs as.
# The chain runs exactly these, in this order, and nothing else.
ESD_CHAIN_SPECTRA: dict[str, tuple[str, tuple[str, ...]]] = {
    "absorption": ("esd_absorption", ("s0", "s1")),
    "fluorescence": ("esd_fluorescence", ("s0", "s1")),
    "phosphorescence": ("esd_phosphorescence", ("s0", "t1")),
    "isc": ("esd_isc", ("s1", "t1")),
}

ESD_CHAIN_STEP_LABELS = {
    "s0": "S0 Opt + Hess",
    "s1": "S1 Opt + Hess",
    "t1": "T1 Opt + Hess",
}

ESD_CHAIN_SPECTRUM_LABELS = {
    "absorption": "ESD Absorption (FC/HT)",
    "fluorescence": "ESD Fluorescence (FC/HT)",
    "phosphorescence": "ESD Phosphorescence (FC/HT + SOC)",
    "isc": "ESD Intersystem Crossing (ISC)",
}


def esd_chain_roles(spectrum: str) -> tuple[str, ...]:
    """The optimisation steps the chosen spectrum needs, in order."""
    if spectrum not in ESD_CHAIN_SPECTRA:
        raise InputError(
            f"The chain can end with {', '.join(ESD_CHAIN_SPECTRA)}, not "
            f"{spectrum!r}."
        )
    return ESD_CHAIN_SPECTRA[spectrum][1]


def esd_chain_step_input(role: str, method: str, basis: str, extra: str,
                         charge: int, multiplicity: int, atoms,
                         options: JobOptions, comment: str = "") -> str:
    """One optimisation step of the chain, with its own Hessian."""
    if role not in ESD_CHAIN_STEP_LABELS:
        raise InputError(f"{role!r} is not a step of the chain.")
    job = job_type("esd_" + role + "_opt")
    return input_text(job, method, basis, extra, charge, multiplicity, atoms,
                      options, comment=comment)


def esd_chain_spectrum_input(spectrum: str, method: str, basis: str, extra: str,
                             charge: int, multiplicity: int, atoms,
                             options: JobOptions, hessian_paths: dict[str, str],
                             comment: str = "") -> str:
    """The last step: the spectrum, with the Hessian paths the chain owns.

    ``hessian_paths`` maps the step that wrote each Hessian ("s0", "s1", "t1")
    to its file. Every path the chosen spectrum needs has to be there: the chain
    never falls back to a picker.
    """
    if spectrum not in ESD_CHAIN_SPECTRA:
        raise InputError(
            f"The chain can end with {', '.join(ESD_CHAIN_SPECTRA)}, not "
            f"{spectrum!r}."
        )
    job_key, roles = ESD_CHAIN_SPECTRA[spectrum]
    missing = [role for role in roles if not hessian_paths.get(role)]
    if missing:
        raise InputError(
            "The spectrum needs a Hessian from "
            + ", ".join(ESD_CHAIN_STEP_LABELS[role] for role in missing)
            + ", which this chain has not written."
        )
    filled = replace(options)
    if spectrum in ("absorption", "fluorescence"):
        filled.gs_hessian = hessian_paths["s0"]
        filled.es_hessian = hessian_paths["s1"]
    elif spectrum == "phosphorescence":
        filled.gs_hessian = hessian_paths["s0"]
        filled.ts_hessian = hessian_paths["t1"]
    else:  # isc
        filled.isc_i_hessian = hessian_paths["s1"]
        filled.isc_f_hessian = hessian_paths["t1"]
    return input_text(job_type(job_key), method, basis, extra, charge,
                      multiplicity, atoms, filled, comment=comment,
                      hessians_planned=True)


def esd_chain_same_level(inputs) -> bool:
    """True when every step runs at the same functional and basis.

    The grid travels in the extra keywords, so it is covered by the same
    comparison. The geometry is not compared: the spectrum run is deliberately
    given the ground-state geometry the first step produced.
    """
    heads = []
    for text in inputs:
        for line in text.splitlines():
            if line.startswith("!"):
                words = line[1:].split()
                heads.append(words[:2])
                break
        else:
            return False
    return all(head == heads[0] for head in heads)


def parallel_block(options: JobOptions) -> list[str]:
    """The %pal block and the %maxcore line, or [] when no core count is set.

    ORCA reads both before anything else, so they go at the top of the input,
    ahead of the job's own blocks, and every input the window writes carries
    them: one job, one chain step, one solvent run.
    """
    cores = int(options.cores or 0)
    if cores < 1:
        return []
    lines = ["%pal", f"  nprocs {cores}", "end"]
    if int(options.maxcore or 0) > 0:
        lines.append(f"%maxcore {int(options.maxcore)}")
    return lines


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


_SCAN_ATOM_COUNTS = {"B": 2, "A": 3, "D": 4}
_SCAN_NAMES = {"B": "A bond scan", "A": "An angle scan",
               "D": "A dihedral scan"}


def _scan_block(options: JobOptions, atom_count: int = 0) -> list[str]:
    """The %geom scan block, after refusing a coordinate ORCA cannot read.

    ORCA 7.0, 4.2: a scan line is "B 0 1 = 1.35, 1.10, 12" - the coordinate
    kind, then the atoms by their number in the table counting from zero, then
    the start, the end and how many points. A G line names a generalized
    internal coordinate from ADD_GIC by its own number, not an atom, so its
    index is not checked against the geometry.
    """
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
    named, _, scanned = coordinate.partition("=")
    named_atoms: list[int] = []
    for word in named.split()[1:]:
        try:
            named_atoms.append(int(word))
        except ValueError:
            raise InputError(
                "A scan coordinate names its atoms by their number in the "
                f"table, counting from 0, and {word!r} is not one. Write it as "
                "'B 0 1 = 1.35, 1.10, 12'."
            ) from None
    if kind == "G":
        if not named_atoms:
            raise InputError(
                "A G scan names the generalized internal coordinate that "
                "ADD_GIC defines, by its number: 'G 0 = -1.70, 1.70, 35'."
            )
    else:
        wanted = _SCAN_ATOM_COUNTS[kind]
        if len(named_atoms) != wanted:
            example = " ".join(str(number) for number in range(wanted))
            raise InputError(
                f"{_SCAN_NAMES[kind]} names {wanted} atoms, and this one "
                f"names {len(named_atoms)}. Write it as "
                f"'{kind} {example} = 1.0, 2.0, 10'."
            )
        for number in named_atoms:
            if atom_count and not 0 <= number < atom_count:
                raise InputError(
                    f"The scan names atom {number + 1}, and the geometry has "
                    f"{atom_count} atom(s). Atoms count from 0 in the input, so "
                    f"the last one is {atom_count - 1}."
                )
    values = [part.strip() for part in scanned.split(",")]
    if not values or any(not part for part in values):
        raise InputError(
            "A scan coordinate needs its numbers after '=', for example "
            "'B 0 1 = 1.35, 1.10, 12'."
        )
    for part in values:
        try:
            float(part)
        except ValueError:
            raise InputError(
                f"The scan values have to be numbers, and {part!r} is not. "
                "Write it as 'B 0 1 = 1.35, 1.10, 12'."
            ) from None
    if len(values) >= 3 and not (values[2].isdigit() and int(values[2]) >= 1):
        raise InputError(
            "The third number is how many points the scan takes, and "
            f"{values[2]!r} is not a whole number of them. Write it as "
            "'B 0 1 = 1.35, 1.10, 12'."
        )
    return ["%geom", "  scan", f"    {coordinate}", "  end", "end"]


def _tddft_block(job: JobType, options: JobOptions) -> list[str]:
    roots = int(options.roots)
    if roots < 1:
        raise InputError("The number of excited states has to be 1 or more.")
    lines = ["%tddft", f"  NRoots {roots}"]
    if job.key in ("tddft_fluorescence", "esd_s1_opt"):
        root = int(options.excited_root)
        if root < 1:
            raise InputError("The excited state to optimise has to be 1 or more.")
        lines.append(f"  IRoot {root}")
    if job.key == "esd_t1_opt":
        # 5.6.3: the triplet Hessian comes from an Opt + Freq on the triplets.
        lines.append("  IRootMult TRIPLET")
    lines.append("end")
    return lines


HESSIAN_TAG = "$orca_hessian_file"


def _hessian_head(path: str, lines: int = 8) -> list[str]:
    """The first lines of a file, for telling a Hessian from something else."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return [handle.readline() for _ in range(lines)]
    except OSError:
        return []


def _hessian_atom_count(path: str) -> int | None:
    """How many atoms the Hessian file says it is for, when it says.

    ORCA writes $orca_hessian_file, then a $atoms block whose first number is
    the atom count, then the $hessian block of 3N x 3N numbers. A file with
    only the $hessian block still gives N, because 9N**2 is a perfect square
    of a multiple of three.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read(400000).splitlines()
    except OSError:
        return None
    for position, line in enumerate(lines):
        tag = line.strip().lower()
        if tag == "$atoms":
            for later in lines[position + 1:position + 4]:
                word = later.split()
                if word and word[0].lstrip("+-").isdigit():
                    return int(word[0])
            return None
        if tag == "$hessian":
            for later in lines[position + 1:position + 3]:
                word = later.split()
                if word and word[0].isdigit():
                    total = int(word[0])
                    side = round(math.sqrt(total)) if total > 0 else 0
                    if side and side * side == total and side % 3 == 0:
                        return side // 3
                    return None
            return None
    return None


def _hessian_file(path: str, what: str, atom_count: int = 0,
                  planned: bool = False) -> str:
    """The Hessian path as ORCA wants it, after refusing what cannot work.

    Only what the file itself proves is refused: it is not there, it is not a
    file, it is not an ORCA Hessian, or it is one for a different number of
    atoms than the geometry on screen. Which geometry, method and basis wrote
    it cannot be read out of the file, so that stays the user's to vouch for.
    ``planned`` is for the chain's own files, which the step before writes, so
    one that is not there yet is not an error.
    """
    name = (path or "").strip()
    if not name:
        raise InputError(
            f"This job needs {what}. Pick the file, or run the job type that "
            "produces it first."
        )
    quoted = '"' + name.replace('"', "") + '"'
    sentence = what[0].upper() + what[1:]
    if not os.path.exists(name):
        if planned:
            return quoted
        raise InputError(
            f"{sentence} is not there: {name}. Pick the .hess file a Hessian "
            "run wrote, or run the job that writes it first."
        )
    if not os.path.isfile(name):
        raise InputError(
            f"{name} is not a file, so it cannot be a Hessian. Pick the .hess "
            "file a Hessian run wrote."
        )
    if not any(line.strip().lower() == HESSIAN_TAG for line in _hessian_head(name)):
        raise InputError(
            f"{name} is not an ORCA Hessian file: it does not start with "
            f"{HESSIAN_TAG}. Pick the .hess file a Hessian run wrote."
        )
    count = _hessian_atom_count(name)
    if atom_count and count is not None and count != atom_count:
        raise InputError(
            f"{name} is a Hessian for {count} atoms, and this geometry has "
            f"{atom_count}. Pick the Hessian written for this geometry."
        )
    return quoted


def qm_atom_expression(indices, atom_count: int = 0) -> str:
    """The brace expression QMAtoms takes, from the marked atoms.

    6.2.3 writes it as a list of atoms or of inclusive ranges, counting from
    zero: "{0:3}" is atoms 0 to 3, and "{0 1 2 27 28}" is the list form the
    additive example uses. Consecutive atoms are folded into a range so the
    line stays readable; both forms are the manual's own.
    """
    values = sorted({int(index) for index in indices})
    if not values:
        raise InputError(
            "ONIOM2 needs the high-level atoms. Tick them in the QM column of "
            "the geometry table; everything left unticked is treated at the "
            "low level."
        )
    if values[0] < 0:
        raise InputError(
            f"A QM layer cannot name atom {values[0] + 1}: atoms count from 1 "
            "in the table."
        )
    if atom_count and values[-1] >= atom_count:
        raise InputError(
            f"The QM layer names atom {values[-1] + 1}, and the geometry has "
            f"{atom_count} atom(s)."
        )
    runs: list[tuple[int, int]] = []
    start = previous = values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        runs.append((start, previous))
        start = previous = value
    runs.append((start, previous))
    written = [str(a) if a == b else f"{a}:{b}" for a, b in runs]
    return "{" + " ".join(written) + "}"


def _qmmm_block(options: JobOptions, atom_count: int = 0) -> list[str]:
    _multiscale_run_type(options)
    atoms = qm_atom_expression(options.qm_atoms, atom_count)
    lines = ["%qmmm", f"  QMAtoms {atoms} end"]
    if options.oniom_low_level == "custom":
        # 6.2.2.1: the method and the basis are separate keywords, each in
        # quotes; the basis may carry its auxiliary ("def2-SVP def2/J").
        method = " ".join((options.oniom_custom_method or "").split())
        if not method:
            raise InputError(
                "A custom low-level method needs its method keywords, for "
                "example 'PBE D3BJ'."
            )
        lines.append(f'  QM2CustomMethod "{method}"')
        basis = " ".join((options.oniom_custom_basis or "").split())
        if basis:
            lines.append(f'  QM2CustomBasis "{basis}"')
    lines.append(f"  Charge_Total {int(options.total_charge)}")
    lines.append(f"  Mult_Total {int(options.total_multiplicity)}")
    lines.append("end")
    return lines


def _esd_block(job: JobType, options: JobOptions, atom_count: int = 0,
               planned: bool = False) -> list[str]:
    """The %esd block, with the Hessian files the manual names for that job."""
    lines = ["%esd"]
    if job.key in ("esd_absorption", "esd_fluorescence"):
        lines.append(
            "  GSHESSIAN " + _hessian_file(options.gs_hessian,
                                           "the ground-state Hessian",
                                           atom_count, planned)
        )
        lines.append(
            "  ESHESSIAN " + _hessian_file(options.es_hessian,
                                           "the excited-state Hessian",
                                           atom_count, planned)
        )
    elif job.key == "esd_phosphorescence":
        lines.append(
            "  GSHESSIAN " + _hessian_file(options.gs_hessian,
                                           "the ground-state Hessian",
                                           atom_count, planned)
        )
        lines.append(
            "  TSHESSIAN " + _hessian_file(options.ts_hessian,
                                           "the triplet Hessian",
                                           atom_count, planned)
        )
    elif job.key == "esd_isc":
        lines.append(
            "  ISCISHESSIAN " + _hessian_file(options.isc_i_hessian,
                                               "the initial-state Hessian",
                                               atom_count, planned)
        )
        lines.append(
            "  ISCFSHESSIAN " + _hessian_file(options.isc_f_hessian,
                                               "the final-state Hessian",
                                               atom_count, planned)
        )
        # 5.6.11.3.2: DELE is not computed automatically and must be given.
        dele = (options.dele or "").strip()
        try:
            value = float(dele)
        except ValueError:
            raise InputError(
                "ISC needs the energy difference between the two states (DELE) "
                "in cm**-1; the manual says it is not computed automatically."
            ) from None
        lines.append(f"  DELE {value:g}")
        re_part = (options.socme_re or "").strip()
        im_part = (options.socme_im or "").strip()
        try:
            re_value = float(re_part)
            im_value = float(im_part or "0")
        except ValueError:
            raise InputError(
                "ISC needs the spin-orbit coupling matrix element as its real "
                "and imaginary parts, in atomic units, for example 0.0 and "
                "1.45e-5."
            ) from None
        lines.append(f"  SOCME {re_value:g}, {im_value:g}")
    if "doht" in job.needs and options.doht:
        lines.append("  DOHT true")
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


# ORCA 7.0 has no Scan simple keyword (Table 2.4), so a run type that is only
# a %method RunTyp value is written there instead of on the ! line.
METHOD_RUN_TYPES = {"unrelaxed_scan": "Scan"}


def blocks_for(job: JobType, options: JobOptions | None = None,
               atom_count: int = 0, hessians_planned: bool = False) -> list[str]:
    """The %blocks a job type needs, in order, or [] for none."""
    if job.status == NOT_GROUNDED:
        raise InputError(f"{job.label} is not available yet: {job.reason}")
    options = options or JobOptions()
    lines: list[str] = []
    run_type = METHOD_RUN_TYPES.get(job.key)
    if run_type:
        lines.extend(["%method", f"  RunTyp {run_type}", "end"])

    if "hessian" in job.needs and options.hessian:
        lines.extend(["%geom", "  Calc_Hess true", "end"])
    if "scan" in job.needs:
        lines.extend(_scan_block(options, atom_count))
    if "irc_direction" in job.needs:
        lines.extend(_irc_block(options))
    if "roots" in job.needs:
        lines.extend(_tddft_block(job, options))
    if multiscale_on(job, options):
        lines.extend(_qmmm_block(options, atom_count))
    if any(name.endswith("hessian") and name != "hessian" for name in job.needs) \
            or "socme" in job.needs:
        lines.extend(_esd_block(job, options, atom_count, hessians_planned))
    if "nuclei" in job.needs:
        lines.extend(_eprnmr_block(options))
    return lines


# ORCA reads these blocks only after it has the coordinates. %eprnmr selects
# nuclei by element ("all H"), so it has nothing to match until the atoms have
# been read, and ORCA 7 stops with "[EPRNMR] block: nuclear properties are
# requested but no coordinates have been read!" when it comes first.
#
# It is the only such block: the ORCA 7 NMR tutorial says "The %EPRNMR block
# must be placed after the coordinates specification!", the EPR tutorial says
# these "are the only options on the ORCA input that should come after the
# geometry section", and the OPI block model marks eprnmr, and no other block,
# as aftercoord = True. The blocks we write for %geom, %scan, %irc, %tddft,
# %qmmm and %esd stay where they are, which is also where the manual's own
# examples put them.
AFTER_COORDINATES = ("%eprnmr",)


def split_blocks(blocks) -> tuple[list[str], list[str]]:
    """The blocks ORCA reads before the coordinates, and those after them."""
    before: list[str] = []
    after: list[str] = []
    target = before
    for line in blocks:
        if line.startswith("%"):
            target = after if line.strip().lower() in AFTER_COORDINATES else before
        target.append(line)
    return before, after


def check_frequency_keywords(job: JobType, extra: str) -> None:
    """Refuse an analytic Hessian with RIJCOSX, which needs a %freq block.

    ORCA can do an analytic Hessian with RIJCOSX only with "%freq Hess2ElFlags
    1,2,2,1" in the input (ORCA Input Library, Vibrational Frequencies), and
    this window writes no %freq block: the extra keywords only reach the ! line.
    Written without it, the job is set up and then dies.
    """
    if "Freq" not in job.keywords:
        return
    words = [word.strip(" ,;()").upper() for word in (extra or "").split()]
    if any(word.startswith("RIJCOSX") for word in words):
        raise InputError(
            f"{job.label} asks for an analytic Hessian (Freq), and with RIJCOSX "
            "that needs a %freq Hess2ElFlags line in the input, which this "
            "window does not write. Use a job type that writes NumFreq, or take "
            "RIJCOSX off the extra keywords."
        )


def input_text(job: JobType, method: str, basis: str, extra: str, charge: int,
               multiplicity: int, atoms, options: JobOptions | None = None,
               comment: str = "", hessians_planned: bool = False) -> str:
    """The whole ORCA input file for a job type."""
    if not atoms:
        raise InputError("There is no geometry loaded, so there is nothing to run.")
    check_frequency_keywords(job, extra)
    options = options or JobOptions()
    before, after = split_blocks(
        blocks_for(job, options, len(atoms), hessians_planned)
    )
    lines = [keyword_line(job, method, basis, extra, options)]
    parallel = parallel_block(options)
    if parallel:
        lines.append("")
        lines.extend(parallel)
    if before:
        lines.append("")
        lines.extend(before)
    lines.append("")
    if comment:
        for part in comment.splitlines():
            lines.append("# " + part.strip())
        lines.append("")
    lines.append(f"* xyz {charge} {multiplicity}")
    lines.extend(atom.as_xyz_line() for atom in atoms)
    lines.append("*")
    if after:
        lines.append("")
        lines.extend(after)
    text = "\n".join(lines) + "\n"
    check_method_and_basis(method, basis)
    require_ascii(text)
    return text
