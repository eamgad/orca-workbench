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
        "unrelaxed_scan", "Unrelaxed Scan", ("Scan",),
        needs=("scan",),
        source="2.3.3 Run Types, 4.2 Surface Scans",
        note=(
            "The Scan run type is listed in the manual's keyword table as the "
            "unrelaxed geometry parameter scan, and the coordinate block is the "
            "same one the relaxed scan uses. The manual shows no worked "
            "unrelaxed example, so the keyword is confirmed but the behaviour "
            "is not demonstrated there."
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
        "oniom2", "Multiscale QM/XTB (ONIOM2)", ("QM/XTB",),
        needs=("qm_atoms", "oniom_level", "oniom_totals"),
        source="6.2.3 Subtractive QM/QM2 Method (ONIOM2)",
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
    "qm_atoms": "the high-level atoms, for example '{0:3}'",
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
    # ONIOM2
    qm_atoms: str = ""
    oniom_low_level: str = "XTB"
    oniom_custom_method: str = ""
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


def keyword_line(job: JobType, method: str, basis: str, extra: str = "",
                 options: "JobOptions | None" = None) -> str:
    """The ! line for a job type, without the coordinates."""
    if job.key == "oniom2":
        # ONIOM2 names its run type first, then the high-level method and
        # basis: "!QM/XTB BP86 def2-TZVP def2/J" or "!QM/QM2 <method> <basis>".
        options = options or JobOptions()
        run_type = "QM/QM2" if options.oniom_low_level == "custom" else "QM/XTB"
        parts = [run_type, method.strip(), basis.strip()]
        tail = " ".join(extra.split())
        if tail:
            parts.append(tail)
        return "! " + " ".join(part for part in parts if part)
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


def _quoted(path: str, what: str) -> str:
    name = (path or "").strip()
    if not name:
        raise InputError(
            f"This job needs {what}. Pick the file, or run the job type that "
            "produces it first."
        )
    return '"' + name.replace('"', "") + '"'


def _qmmm_block(options: JobOptions) -> list[str]:
    atoms = " ".join((options.qm_atoms or "").split())
    if not atoms:
        raise InputError(
            "ONIOM2 needs the high-level atoms, for example '{0:3}' or "
            "'{2:3} {6:13}' (atom indices counting from zero)."
        )
    if "{" not in atoms or "}" not in atoms:
        raise InputError(
            "The high-level atoms are written in braces, for example '{0:3}'."
        )
    lines = ["%qmmm", f"  QMAtoms {atoms} end"]
    if options.oniom_low_level == "custom":
        method = " ".join((options.oniom_custom_method or "").split())
        if not method:
            raise InputError(
                "A custom low-level method needs its keywords, for example "
                "'PBE D3BJ DEF2-SVP'."
            )
        lines.append(f'  QM2CustomMethod "{method}"')
    lines.append(f"  Charge_Total {int(options.total_charge)}")
    lines.append(f"  Mult_Total {int(options.total_multiplicity)}")
    lines.append("end")
    return lines


def _esd_block(job: JobType, options: JobOptions) -> list[str]:
    """The %esd block, with the Hessian files the manual names for that job."""
    lines = ["%esd"]
    if job.key in ("esd_absorption", "esd_fluorescence"):
        lines.append(f"  GSHESSIAN {_quoted(options.gs_hessian, 'the ground-state Hessian')}")
        lines.append(f"  ESHESSIAN {_quoted(options.es_hessian, 'the excited-state Hessian')}")
    elif job.key == "esd_phosphorescence":
        lines.append(f"  GSHESSIAN {_quoted(options.gs_hessian, 'the ground-state Hessian')}")
        lines.append(f"  TSHESSIAN {_quoted(options.ts_hessian, 'the triplet Hessian')}")
    elif job.key == "esd_isc":
        lines.append(
            f"  ISCISHESSIAN {_quoted(options.isc_i_hessian, 'the initial-state Hessian')}"
        )
        lines.append(
            f"  ISCFSHESSIAN {_quoted(options.isc_f_hessian, 'the final-state Hessian')}"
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
    if "qm_atoms" in job.needs:
        lines.extend(_qmmm_block(options))
    if any(name.endswith("hessian") and name != "hessian" for name in job.needs) \
            or "socme" in job.needs:
        lines.extend(_esd_block(job, options))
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
               comment: str = "") -> str:
    """The whole ORCA input file for a job type."""
    if not atoms:
        raise InputError("There is no geometry loaded, so there is nothing to run.")
    check_frequency_keywords(job, extra)
    before, after = split_blocks(blocks_for(job, options))
    lines = [keyword_line(job, method, basis, extra, options)]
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
