"""Reading the numbers out of an ORCA output file.

Every function here takes the output text and returns either a value or None
when ORCA did not print it. None means "not reported" - callers show that in
words rather than putting a zero on screen. Nothing is estimated or inferred
from a neighbouring number.

No Qt in this module.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .geometry import Atom, GeometryError, normalize_symbol

# CODATA-2018 hartree-to-kcal/mol conversion, used only to show the same
# energy in a second unit.
EH_TO_KCAL_MOL = 627.5094740631

_RE_TERMINATED = re.compile(r"\*{4}\s*ORCA TERMINATED NORMALLY\s*\*{4}")
_RE_ABNORMAL = re.compile(r"\*{4}\s*ORCA TERMINATED ABNORMALLY\s*\*{4}")
_RE_ERROR_TERM = re.compile(r"^(.*error termination.*)$", re.IGNORECASE | re.MULTILINE)
_RE_ERROR_SUMMARY = re.compile(
    r"^(.*ORCA finished by error termination.*)$", re.IGNORECASE | re.MULTILINE
)
_RE_FINAL_ENERGY = re.compile(
    r"^\s*FINAL SINGLE POINT ENERGY\s+(-?\d+\.\d+)", re.MULTILINE
)
_RE_SCF_CONVERGED = re.compile(r"SCF CONVERGED AFTER\s+(\d+)\s+CYCLES")
_RE_SCF_NOT_CONVERGED = re.compile(
    r"SCF (?:NOT CONVERGED|did not converge|failed to converge)", re.IGNORECASE
)
_RE_WALL_TIME = re.compile(
    r"TOTAL RUN TIME:\s*(\d+)\s+days?\s+(\d+)\s+hours?\s+(\d+)\s+minutes?\s+"
    r"(\d+)\s+seconds?\s+(\d+)\s+msec"
)
_RE_CARTESIANS = re.compile(r"^CARTESIAN COORDINATES \(ANGSTROEM\)", re.MULTILINE)
_RE_CARTESIANS_AU = re.compile(r"^CARTESIAN COORDINATES \(A\.U\.\)", re.MULTILINE)
# ORCA's A.U. coordinates are Bohr; the viewer draws Angstrom.
BOHR_TO_ANGSTROM = 0.529177210903
_RE_DIPOLE_AU = re.compile(r"Magnitude \(a\.u\.\)\s*:\s*(-?\d+\.\d+)")
_RE_DIPOLE_DEBYE = re.compile(r"Magnitude \(Debye\)\s*:\s*(-?\d+\.\d+)")
_RE_ORBITAL_ROW = re.compile(
    r"^\s*(\d+)\s+([\d.]+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s*$"
)


@dataclass(frozen=True)
class ScfInfo:
    converged: bool | None
    cycles: int | None
    detail: str


@dataclass(frozen=True)
class WallTime:
    days: int
    hours: int
    minutes: int
    seconds: int
    milliseconds: int

    @property
    def total_seconds(self) -> float:
        return (
            self.days * 86400
            + self.hours * 3600
            + self.minutes * 60
            + self.seconds
            + self.milliseconds / 1000.0
        )

    def as_text(self) -> str:
        return f"{self.total_seconds:.3f} s"

    def as_orca_text(self) -> str:
        return (
            f"{self.days} days {self.hours} hours {self.minutes} minutes "
            f"{self.seconds} seconds {self.milliseconds} msec"
        )


@dataclass(frozen=True)
class Gap:
    eh: float
    ev: float
    source: str


@dataclass
class Summary:
    terminated_normally: bool = False
    error_line: str | None = None
    input_rejection: str = ""
    final_energy_eh: float | None = None
    scf: ScfInfo = field(
        default_factory=lambda: ScfInfo(None, None, "SCF convergence was not reported.")
    )
    gap: Gap | None = None
    gap_reason: str = "ORCA did not print orbital energies for this run."
    wall_time: WallTime | None = None

    @property
    def energy_kcal(self) -> float | None:
        if self.final_energy_eh is None:
            return None
        return self.final_energy_eh * EH_TO_KCAL_MOL


_INPUT_REJECTIONS = (
    (re.compile(r"non-ASCII character\(s\) found in words on line\s+(\d+)", re.I),
     "ORCA rejected the input before it started: it found a non-ASCII character "
     "on line {0} of the input file."),
    (re.compile(r"Unknown keyword\s*:?\s*(\S+)", re.I),
     "ORCA rejected the input before it started: it does not know the keyword "
     "{0}."),
    (re.compile(r"could not open the input file", re.I),
     "ORCA could not open the input file, so nothing ran."),
)


def parse_input_rejection(text: str) -> str:
    """ORCA's own words when it refused the input file, or an empty string.

    A rejected input means the run never started, which is a different thing
    from a calculation that stopped part-way, and the window says so.
    """
    if not text:
        return ""
    for pattern, sentence in _INPUT_REJECTIONS:
        match = pattern.search(text)
        if match:
            groups = [group for group in match.groups() if group]
            return sentence.format(*groups) if groups else sentence
    return ""


_RE_ATOM_COUNT = re.compile(r"^Number of atoms\s+\.\.\.\s+(\d+)", re.M)


def parse_atom_count(text: str) -> int | None:
    """The atom count ORCA prints in its input echo, or None if it says none.

    It is the file's own statement of how big the run was, so a geometry read
    from the same file that has a different number of atoms is a partial read,
    not a molecule.
    """
    match = _RE_ATOM_COUNT.search(text or "")
    return int(match.group(1)) if match else None


def parse_terminated_normally(text: str) -> bool:
    """True when ORCA printed its normal-termination banner."""
    return _RE_TERMINATED.search(text) is not None


def parse_abnormal_termination(text: str) -> bool:
    """True when ORCA printed its abnormal-termination banner."""
    return _RE_ABNORMAL.search(text) is not None


def parse_error_termination(text: str) -> str | None:
    """The line where ORCA reported an error termination, if any.

    ORCA's own closing summary ('ORCA finished by error termination in SCF') is
    preferred over the module line that came before it.
    """
    match = _RE_ERROR_SUMMARY.search(text) or _RE_ERROR_TERM.search(text)
    if match is None:
        return None
    return match.group(1).strip()


def parse_final_energy_eh(text: str) -> float | None:
    """The last FINAL SINGLE POINT ENERGY in the file, in Eh."""
    matches = _RE_FINAL_ENERGY.findall(text)
    if not matches:
        return None
    return float(matches[-1])


def parse_scf(text: str) -> ScfInfo:
    """Whether the SCF converged and after how many cycles."""
    converged = _RE_SCF_CONVERGED.findall(text)
    if converged:
        cycles = int(converged[-1])
        return ScfInfo(True, cycles, f"Converged after {cycles} cycles")
    if _RE_SCF_NOT_CONVERGED.search(text):
        return ScfInfo(False, None, "Not converged (ORCA reported an unconverged SCF)")
    return ScfInfo(None, None, "SCF convergence was not reported.")


def parse_wall_time(text: str) -> WallTime | None:
    """The TOTAL RUN TIME line, if ORCA printed one."""
    match = _RE_WALL_TIME.search(text)
    if match is None:
        return None
    days, hours, minutes, seconds, msec = (int(part) for part in match.groups())
    return WallTime(days, hours, minutes, seconds, msec)


@dataclass(frozen=True)
class Dipole:
    """The total dipole moment ORCA printed, in both of its units."""

    au: float
    debye: float
    source: str = "the DIPOLE MOMENT block"


def parse_dipole_moment(text: str) -> Dipole | None:
    """The last DIPOLE MOMENT block's magnitude, in a.u. and Debye.

    ORCA prints one such block per converged SCF, so the last one is the one
    that belongs to the final energy. None when the block or either magnitude
    is not there.
    """
    start = text.rfind("DIPOLE MOMENT")
    if start == -1:
        return None
    block = text[start:start + 2000]
    au = _RE_DIPOLE_AU.search(block)
    debye = _RE_DIPOLE_DEBYE.search(block)
    if au is None or debye is None:
        return None
    return Dipole(float(au.group(1)), float(debye.group(1)))


@dataclass
class OrbitalTable:
    """One ORBITAL ENERGIES table: its spin, and its rows in order.

    ``spin`` is "restricted" for a closed-shell run, and "alpha" or "beta" for
    the two blocks of an unrestricted one. Rows are (index, occupancy, Eh, eV).
    """

    spin: str
    rows: list[tuple[int, float, float, float]] = field(default_factory=list)
    # How many ORBITAL ENERGIES blocks of this spin the file printed, so the
    # screen can say which one the numbers are from.
    blocks: int = 1

    @property
    def source(self) -> str:
        """Which block the rows came from, in words for the screen."""
        if self.blocks <= 1:
            return "the only ORBITAL ENERGIES block in the file"
        return (
            f"the last of {self.blocks} ORBITAL ENERGIES blocks, the one for "
            "the geometry the run ended on"
        )

    @property
    def label(self) -> str:
        return {"alpha": "SPIN UP", "beta": "SPIN DOWN"}.get(self.spin, "")

    @property
    def unrestricted(self) -> bool:
        return self.spin in ("alpha", "beta")

    def homo(self) -> tuple[int, float, float, float] | None:
        """The last occupied orbital, by the table's own order."""
        occupied = [row for row in self.rows if is_occupied(row)]
        return occupied[-1] if occupied else None

    def lumo(self) -> tuple[int, float, float, float] | None:
        """The first empty orbital that follows the HOMO."""
        homo = self.homo()
        if homo is None:
            return None
        for row in self.rows:
            if row[0] > homo[0] and not is_occupied(row):
                return row
        return None

    def gap_ev(self) -> float | None:
        homo, lumo = self.homo(), self.lumo()
        if homo is None or lumo is None:
            return None
        return lumo[3] - homo[3]


# The block header, the spin markers above a block, and the note ORCA prints
# where it stopped listing virtuals. A real table has blank lines between its
# rows and ends on the note rather than on a blank line, so neither can be
# what tells the parser the table is over.
_RE_ORBITAL_HEADER = re.compile(r"^\s*ORBITAL ENERGIES\s*$")
# An unrestricted run heads each block "SPIN UP ORBITALS" or "SPIN DOWN
# ORBITALS"; a bare "SPIN UP" is the same marker in other ORCA sections.
_RE_SPIN_MARK = re.compile(r"^\s*SPIN\s+(UP|DOWN)\b")
_RE_ORBITAL_NOTE = re.compile(r"^\s*\*")


# One rule for every place that asks which orbitals are occupied: a row is
# occupied when the table gives it more than half an electron. The HOMO, the
# LUMO, the MO table's role column and the gap all use it, so a run with a
# fractional occupation cannot be read two ways.
OCCUPIED_ABOVE = 0.5

# A frequency run prints its vibrational section after the electronic structure
# is finished, and a numerical Hessian prints a whole SCF at every displaced
# geometry after it. Those tables are not the geometry the run ended on, so the
# orbital table that counts is the last one before this line.
_RE_VIBRATIONAL_SECTION = re.compile(r"^\s*VIBRATIONAL FREQUENCIES\s*$")


def _before_the_vibrations(text: str) -> list[str]:
    """The output's lines up to its vibrational section, or all of them."""
    lines = text.splitlines()
    for position, line in enumerate(lines):
        if _RE_VIBRATIONAL_SECTION.match(line.rstrip("\r")):
            return lines[:position]
    return lines


def is_occupied(row) -> bool:
    """Whether an orbital table row holds more than half an electron."""
    return row[1] > OCCUPIED_ABOVE


def parse_orbital_tables(text: str) -> list[OrbitalTable]:
    """Every ORBITAL ENERGIES table in the text, one per spin.

    A closed-shell run prints one table, an unrestricted run prints two, and a
    long table can be split across blocks: rows are collected per spin and
    merged by orbital index, so a table in pieces still reads as one. Blank
    lines between rows are skipped and the table ends where ORCA stops printing
    rows, which is usually its "*Only the first 10 virtual orbitals" note.
    """
    tables: dict[str, dict[int, tuple[int, float, float, float]]] = {}
    order: list[str] = []
    blocks: dict[str, int] = {}
    spin = "restricted"
    in_table = False
    for raw in _before_the_vibrations(text):
        line = raw.rstrip("\r")
        stripped = line.strip()
        if not stripped:
            continue
        if _RE_ORBITAL_HEADER.match(stripped):
            in_table = True
            blocks[spin] = blocks.get(spin, 0) + 1
            continue
        mark = _RE_SPIN_MARK.match(stripped)
        if mark is not None:
            spin = "alpha" if mark.group(1).upper() == "UP" else "beta"
            continue
        if not in_table:
            continue
        if _RE_ORBITAL_NOTE.match(stripped):
            continue
        match = _RE_ORBITAL_ROW.match(line)
        if match is None:
            # The column headings and the rule under them are part of the
            # table; anything else means the table is over.
            if "OCC" in stripped or set(stripped) <= {"-"}:
                continue
            in_table = False
            continue
        if spin not in tables:
            tables[spin] = {}
            order.append(spin)
        # The later value wins. A run that optimises prints one table per
        # geometry it passed through, and the table that belongs to the geometry
        # the run ended on is the later one; a block that only continues the
        # indices fills in the rest of a table printed in pieces and leaves the
        # rows it does not repeat alone.
        tables[spin][int(match.group(1))] = (
            int(match.group(1)),
            float(match.group(2)),
            float(match.group(3)),
            float(match.group(4)),
        )
    return [
        OrbitalTable(spin_name, [tables[spin_name][index]
                                 for index in sorted(tables[spin_name])],
                     blocks=blocks.get(spin_name, 1))
        for spin_name in order
    ]


def parse_orbital_energies(text: str) -> list[tuple[int, float, float, float]]:
    """Rows of the first ORBITAL ENERGIES table: (index, occupancy, Eh, eV).

    An unrestricted run prints two tables; this returns the first of them, and
    parse_orbital_tables is what says which spin each one is.
    """
    tables = parse_orbital_tables(text)
    return list(tables[0].rows) if tables else []


def parse_homo_lumo_gap(text: str) -> Gap | None:
    """HOMO-LUMO gap from the printed orbital energies, or None.

    The gap is the difference between the printed LUMO and HOMO energies; it is
    not printed by ORCA as its own line, so the caller says where it came from.
    """
    tables = parse_orbital_tables(text)
    if not tables:
        return None
    # Two blocks are two spins, and one gap would be a mix of them: the summary
    # says so rather than reporting half of it.
    if len(tables) > 1:
        return None
    table = tables[0]
    homo, lumo = table.homo(), table.lumo()
    if homo is None or lumo is None:
        return None
    return Gap(
        eh=lumo[2] - homo[2],
        ev=lumo[3] - homo[3],
        source=(
            "the printed LUMO energy minus the printed HOMO energy, from "
            f"{table.source}"
        ),
    )


# A closed-shell row is "index element : charge". An open-shell run prints
# "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS" and adds a second number on
# every row, the spin population, after the charge. Only the first number is a
# charge, so the second is matched and dropped.
_RE_MULLIKEN_ROW = re.compile(
    r"^\s*(\d+)\s+([A-Z][a-z]?)\s*:\s*(-?\d+\.\d+)"
    r"(?:\s+-?\d+\.\d+)?\s*$",
    re.MULTILINE,
)
_RE_GOAT_ROW = re.compile(
    r"^\s*(\d+)\s+(-?\d+\.\d+)\s+(\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class MullikenCharge:
    index: int
    symbol: str
    charge: float


def parse_mulliken_charges(text: str) -> list[MullikenCharge] | None:
    """The last MULLIKEN ATOMIC CHARGES table: index, element, charge.

    ORCA prints one such table per converged SCF, so the last one is the one
    that belongs to the final energy. None when the table is not there.

    An open-shell run, which a doublet cation and a doublet anion both are,
    heads the same table "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS" and
    prints the spin population beside each charge. The header still contains
    the closed-shell wording, and the charge is the first number on the row, so
    both tables read the same way and the spin column is ignored here.
    """
    start = text.rfind("MULLIKEN ATOMIC CHARGES")
    if start == -1:
        return None
    block = text[start:start + 20000]
    rows: list[MullikenCharge] = []
    for line in block.splitlines()[1:]:
        if rows and "Sum of atomic charges" in line:
            break
        match = _RE_MULLIKEN_ROW.match(line)
        if match is not None:
            rows.append(MullikenCharge(int(match.group(1)), match.group(2),
                                       float(match.group(3))))
        elif rows and line.strip() and not line.startswith("-"):
            break
    return rows or None


_ERROR_LINES = ("error termination", "aborting", "aborted", "fatal error",
                "scf not converged", "not converged", "error")
_SOFT_LINES = ("warning", "charge", "multiplicity", "electrons")
_GENERIC_ERRORS = ("finished by error termination", "aborting the run")


def diagnose_output(text: str) -> str:
    """Why an output holds no population analysis, in one sentence.

    ORCA says what went wrong in its own words, so the reader is given the last
    line it printed rather than being sent to open the file.
    """
    if not text.strip():
        return "The file is empty: the run wrote nothing into it."
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if "ORCA TERMINATED NORMALLY" in text:
        return ("ORCA terminated normally, so the run finished, but it printed no "
                "MULLIKEN ATOMIC CHARGES table. That happens when the population "
                "analysis was switched off, or when the run is a job type that "
                "prints no SCF.")
    errors = [line for line in lines
              if any(marker in line.lower() for marker in _ERROR_LINES)]
    # "ORCA finished by error termination" is the generic closing line; the
    # specific complaint above it is the one worth quoting.
    specific = [line for line in errors
                if not any(generic in line.lower() for generic in _GENERIC_ERRORS)]
    for group in (specific, errors):
        if group:
            return (f"ORCA did not terminate normally. The line it printed about "
                    f"it is: {group[-1][:200]}")
    soft = [line for line in lines
            if any(marker in line.lower() for marker in _SOFT_LINES)]
    if soft:
        return (f"ORCA did not terminate normally. The last line it printed about "
                f"it is: {soft[-1][:200]}")
    return (f"ORCA did not terminate normally and printed no error line. The "
            f"file ends with: {lines[-1][:200]}")


def output_completeness(text: str) -> str:
    """Whether an output looks finished, in words, for a refusal message.

    A file with no population analysis can be a finished run that printed none
    or a file that was cut off while it was being written, and those need
    different answers: one is re-run, the other is re-picked. The banner ORCA
    prints as its last line is the difference.
    """
    if not text.strip():
        return "the file is empty, so there is nothing in it to read"
    if "ORCA TERMINATED NORMALLY" in text:
        return ("the file is complete, since it ends with ORCA TERMINATED "
                "NORMALLY, so that run printed no population analysis and "
                "running it again would print none either")
    if not text.endswith("\n"):
        return ("the file looks half written: it stops mid-line and has no ORCA "
                "TERMINATED NORMALLY line, so re-run that job")
    return ("the file looks half written: it has no ORCA TERMINATED NORMALLY "
            "line, so the run did not finish, and re-running it is the fix")


_RE_TOTAL_CHARGE = re.compile(r"^\s*Total Charge\s+Charge\s+\.\.\.\.\s+(-?\d+)\s*$",
                               re.MULTILINE)
_RE_MULTIPLICITY = re.compile(r"^\s*Multiplicity\s+Mult\s+\.\.\.\.\s+(\d+)\s*$",
                              re.MULTILINE)
_RE_ECHO_XYZ = re.compile(r"^\|\s*\d+>\s*\*\s*xyz\s+(-?\d+)\s+(\d+)\s*$",
                          re.MULTILINE)


def parse_charge_multiplicity(text: str) -> tuple[int, int] | None:
    """The charge and multiplicity ORCA used, or None when it printed neither.

    The SCF settings block states both, and ORCA prints one such block per SCF,
    so the last block is the state the final numbers belong to. A run that
    stopped before the SCF still echoes its input, and the echoed
    ``* xyz <charge> <multiplicity>`` line carries the same two numbers, so that
    is the fallback.
    """
    charges = list(_RE_TOTAL_CHARGE.finditer(text))
    if charges:
        last = charges[-1]
        multiplicity = _RE_MULTIPLICITY.search(text, last.end())
        if multiplicity is not None:
            return int(last.group(1)), int(multiplicity.group(1))
    echoes = list(_RE_ECHO_XYZ.finditer(text))
    if echoes:
        return int(echoes[-1].group(1)), int(echoes[-1].group(2))
    return None


@dataclass(frozen=True)
class Conformer:
    index: int
    relative_kcal: float
    degeneracy: int
    percent: float          # ORCA's own share of the ensemble, per cent
    cumulative: float


@dataclass
class Ensemble:
    conformers: list[Conformer] = field(default_factory=list)
    lowest_energy_eh: float | None = None
    temperature: float | None = None
    sconf: float | None = None        # cal/(mol K)
    gconf: float | None = None        # kcal/mol
    below_3: int | None = None
    ensemble_file: str = ""
    note: str = ""


def parse_goat_ensemble(text: str) -> Ensemble | None:
    """The GOAT final ensemble table, as ORCA 7 prints it.

    The table gives the relative energy of each conformer in kcal/mol, its
    degeneracy and ORCA's own share of the ensemble at ORCA's own temperature.
    None when the run printed no such table, which is what a job without GOAT
    looks like.
    """
    start = text.rfind("# Final ensemble info #")
    if start == -1:
        return None
    block = text[start:]
    ensemble = Ensemble()
    in_table = False
    for line in block.splitlines():
        match = _RE_GOAT_ROW.match(line)
        if match is not None:
            in_table = True
            ensemble.conformers.append(Conformer(
                int(match.group(1)), float(match.group(2)), int(match.group(3)),
                float(match.group(4)), float(match.group(5)),
            ))
            continue
        if in_table and line.strip() and not line.strip().startswith("-"):
            # The table ends at the first line after it that is not a row.
            if "Conformer" in line or "Energy" in line:
                continue
        stripped = line.strip()
        if stripped.startswith("Conformers below"):
            try:
                ensemble.below_3 = int(stripped.rsplit(":", 1)[1].strip())
            except (IndexError, ValueError):
                pass
        elif stripped.startswith("Lowest energy conformer"):
            ensemble.lowest_energy_eh = _last_float(stripped)
        elif stripped.startswith("Sconf at"):
            ensemble.sconf = _last_float(stripped)
            ensemble.temperature = _temperature_of(stripped)
        elif stripped.startswith("Gconf at"):
            ensemble.gconf = _last_float(stripped)
        elif stripped.startswith("Writing final ensemble to"):
            ensemble.ensemble_file = stripped.split(" to ", 1)[-1].strip()
    if not ensemble.conformers:
        return None
    return ensemble


def _last_float(text: str) -> float | None:
    matches = re.findall(r"-?\d+\.\d+", text)
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None


def _temperature_of(text: str) -> float | None:
    match = re.search(r"at\s+(\d+(?:\.\d+)?)\s*K", text)
    return float(match.group(1)) if match else None


def parse_esd_spectrum_reference(text: str) -> tuple[str, str] | None:
    """The kind of ESD spectrum ORCA wrote and the file it wrote it to.

    ORCA prints a line such as "The fluorescence spectrum was saved in
    water.spectrum"; the curve itself is in that file.
    """
    matches = _RE_ESD_SPECTRUM.findall(text)
    if not matches:
        return None
    kind, path = matches[-1]
    return kind.lower(), path


@dataclass
class EsdSpectrum:
    """One of ORCA's own spectrum files, read as columns."""

    path: str
    header: tuple[str, ...] = ()
    unit: str = ""
    columns: list[list[float]] = field(default_factory=list)
    labels: tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class BandPeak:
    """A spectrum's band maximum, and the rule that found it."""

    cm: float
    nm: float
    ev: float
    index: int
    rule: str


# How far from the run's own 0-0 transition a peak may sit and still be called
# the band. Wide enough for a few vibrational quanta either side, narrow enough
# to exclude a different electronic state's band.
BAND_WINDOW_CM = 8000.0


def _to_cm(value: float, unit: str) -> float:
    """One axis value in cm**-1, from whichever unit the file was written in."""
    if unit == "nm":
        return NM_CM / value if value else 0.0
    if unit == "eV":
        return value * CM_PER_EV
    return value


def band_peak(xs, ys, unit: str = "", origin_cm: float = 0.0,
              window_cm: float = BAND_WINDOW_CM) -> tuple[BandPeak | None, str]:
    """The band's own maximum, never the edge of the grid.

    A vibronic file can span far more than the band: ORCA's default range runs
    past 130000 cm**-1 for a band at 40000, and the TotalSpectrum column's
    largest value can sit on the last row, where the grid stops rather than
    where the molecule absorbs. So only a local maximum counts, and a value on
    the first or last row never does. Among the local maxima the one nearest the
    run's own 0-0 transition wins when it is within ``window_cm`` of it, and the
    largest one wins otherwise. The rule travels back so the screen can say which
    was used, and when there is no peak the returned sentence says why.
    """
    points = []
    for index, (x, y) in enumerate(zip(xs or [], ys or [])):
        if x is None or y is None:
            continue
        x_cm = _to_cm(float(x), unit)
        if not math.isfinite(x_cm) or not math.isfinite(float(y)):
            continue
        points.append((index, x_cm, float(y)))
    if len(points) < 3:
        return None, (
            "The spectrum file has fewer than three rows, so it cannot hold a "
            "peak to report."
        )
    peaks = [
        position for position in range(1, len(points) - 1)
        if points[position][2] > points[position - 1][2]
        and points[position][2] >= points[position + 1][2]
    ]
    if not peaks:
        return None, (
            "The spectrum file's TotalSpectrum column has no peak: its largest "
            "value is at the edge of the grid, where the file stops, so there is "
            "no band maximum to report."
        )
    rule = "the largest peak in the file"
    chosen = max(peaks, key=lambda position: points[position][2])
    if origin_cm:
        near = [position for position in peaks
                if abs(points[position][1] - origin_cm) <= window_cm]
        if near:
            chosen = min(near, key=lambda position: abs(points[position][1] - origin_cm))
            rule = (
                f"the peak nearest the 0-0 transition at {origin_cm:.0f} cm**-1 "
                f"(within {window_cm:.0f} cm**-1)"
            )
        else:
            rule = (
                "the largest peak in the file: none lies within "
                f"{window_cm:.0f} cm**-1 of the 0-0 transition at "
                f"{origin_cm:.0f} cm**-1"
            )
    index, cm, _value = points[chosen]
    return BandPeak(
        cm=cm,
        nm=NM_CM / cm if cm else 0.0,
        ev=cm / CM_PER_EV,
        index=index,
        rule=rule,
    ), ""


def read_esd_spectrum(path: str) -> EsdSpectrum | None:
    """Read a BASENAME.spectrum file: a table of numbers, first column the x axis.

    ORCA writes the vibronic spectrum to that file rather than into the output,
    and the manual fixes only that it is a table with the total, FC and HT parts
    told apart, not how many columns that makes. So the columns are read as they
    come: the first is the abscissa, every other one is a trace. None when the
    file holds no numbers.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return None
    header: list[str] = []
    rows: list[list[float]] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") or stripped[0].isalpha():
            header.append(stripped.lstrip("# ").strip())
            continue
        parts = stripped.replace(",", " ").split()
        try:
            values = [float(part) for part in parts]
        except ValueError:
            continue
        if not rows:
            rows = [[] for _ in values]
        if len(values) != len(rows):
            continue
        for index, value in enumerate(values):
            rows[index].append(value)
    if not rows or not rows[0]:
        return None
    # A header whose words line up one-for-one with the columns names them;
    # anything else (no header, or words that do not match) leaves the plain
    # column numbers, which are what the caption refers to.
    labels = tuple(f"column {index + 1}" for index in range(len(rows)))
    for text in header:
        words = text.split()
        if len(words) == len(rows):
            labels = tuple(words)
            break
    unit = ""
    for text in header:
        lowered = text.lower()
        if "nm" in lowered and "cm" not in lowered:
            unit = "nm"
        elif "cm" in lowered:
            unit = "cm**-1"
        elif "ev" in lowered:
            unit = "eV"
    return EsdSpectrum(path=path, header=tuple(header), unit=unit,
                       columns=rows, labels=labels,
                       note="Read from ORCA's own spectrum file.")


def _read_cartesian_block(text: str, start: int) -> list[Atom]:
    """The atoms of the block whose heading ends at ``start``.

    A blank line inside the block does not end it: an output that has been
    through a Windows text mode can carry a doubled line ending between every
    row, and stopping there would keep the first atom and throw the rest away.
    The block ends at the first non-blank line that is not a row.
    """
    atoms: list[Atom] = []
    for line in text[start:].splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 4:
            if atoms:
                break
            continue
        try:
            symbol = normalize_symbol(parts[0])
            x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
        except (GeometryError, ValueError):
            break
        atoms.append(Atom(symbol, x, y, z))
    return atoms


def _read_au_block(text: str, start: int) -> list[Atom]:
    """The atoms of a CARTESIAN COORDINATES (A.U.) block, in Angstrom.

    ORCA prints this block beside the Angstrom one. Its rows are wider - an
    atom number, the element, ZA, the fragment and the mass come before the
    three coordinates - and the coordinates are in Bohr, so the last three
    columns are the ones to read, converted.
    """
    atoms: list[Atom] = []
    for line in text[start:].splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 4 or not parts[0].isdigit():
            if atoms:
                break
            continue
        try:
            symbol = normalize_symbol(parts[1])
            x, y, z = (float(value) * BOHR_TO_ANGSTROM for value in parts[-3:])
        except (GeometryError, ValueError):
            if atoms:
                break
            continue
        atoms.append(Atom(symbol, x, y, z))
    return atoms


def parse_geometry_blocks(text: str) -> list[list[Atom]]:
    """Every geometry the output prints, in order, in Angstrom.

    The Angstrom blocks are the geometries. The A.U. block that sits beside
    one is the same geometry in other units, so it is not a second one and is
    read only when the file has no Angstrom block at all.
    """
    blocks = []
    for match in _RE_CARTESIANS.finditer(text or ""):
        atoms = _read_cartesian_block(text, match.end())
        if atoms:
            blocks.append(atoms)
    if blocks:
        return blocks
    for match in _RE_CARTESIANS_AU.finditer(text or ""):
        atoms = _read_au_block(text, match.end())
        if atoms:
            blocks.append(atoms)
    return blocks


def _element_formula(symbols: list[str]) -> str:
    """The molecule in one short word, e.g. C6H6, for saying which one it is."""
    counts: dict[str, int] = {}
    for symbol in symbols:
        counts[symbol] = counts.get(symbol, 0) + 1
    return "".join(
        symbol if count == 1 else f"{symbol}{count}"
        for symbol, count in counts.items()
    )


def pick_run_geometry(
    text: str, expected: list[str] | None = None
) -> tuple[list[Atom] | None, str]:
    """The geometry the run ended with, read from the output alone.

    The first CARTESIAN COORDINATES block in an ORCA output is the geometry the
    run started from, so it gives the atom count and the element sequence the
    run is about. The final geometry is the last later block that agrees with
    it: an output prints other coordinate blocks too (a fragment, a reference
    geometry, a single displaced atom at the end), and any of those would draw a
    different molecule. Nothing has to be loaded first for this to work.

    ``expected`` is the element sequence of the molecule on screen. When the
    output's own first block is about a different one, the output still wins -
    it is the run being shown - but the returned problem says so, with both
    molecules, so the pane can tell him instead of quietly replacing the table.
    """
    blocks = parse_geometry_blocks(text)
    if not blocks:
        return None, ""
    reference = blocks[0]
    wanted = [atom.symbol.capitalize() for atom in reference]
    problem = ""
    if expected:
        wanted_expected = [symbol.capitalize() for symbol in expected]
        if wanted_expected != wanted:
            problem = (
                "This output is about another molecule than the table held: the "
                f"output has {_element_formula(wanted)} ({len(wanted)} atoms) "
                f"and the table had {_element_formula(wanted_expected)} "
                f"({len(wanted_expected)} atoms). The pane shows the output's "
                "geometry, and the table follows it."
            )
    later = blocks[1:]
    if not later:
        return reference, problem
    matches = [
        block for block in later
        if [atom.symbol.capitalize() for atom in block] == wanted
    ]
    if matches:
        return matches[-1], problem
    # No later block agrees with the run's own geometry (an output can end with
    # a displaced atom or a fragment). The first block is still the molecule the
    # run was on, and it is whole, so that is what is drawn: never a fragment.
    return reference, problem


def parse_cartesian_coordinates(text: str) -> list[Atom] | None:
    """The last CARTESIAN COORDINATES (ANGSTROEM) block ORCA printed.

    That is the geometry ORCA says it used, so it is what a viewer should show
    after a job. Returns None when the block is not there. Callers that know
    which molecule the run was for should use pick_run_geometry, which refuses
    a block that belongs to a different one.
    """
    blocks = parse_geometry_blocks(text)
    return blocks[-1] if blocks else None


_RE_OPT_CONVERGED = re.compile(r"THE OPTIMIZATION HAS CONVERGED")
_RE_OPT_RUN_DONE = re.compile(r"\*\*\*\s*OPTIMIZATION RUN DONE\s*\*\*\*")
_RE_OPT_NOT_YET = re.compile(r"The optimization has not yet converged", re.IGNORECASE)
_RE_THERMO = {
    "electronic": re.compile(r"^Electronic energy\s+\.\.\.\s+(-?\d+\.\d+)\s+Eh", re.M),
    "zpe": re.compile(r"^Zero point energy\s+\.\.\.\s+(-?\d+\.\d+)\s+Eh", re.M),
    "thermal_correction": re.compile(r"^Total thermal correction\s+(-?\d+\.\d+)\s+Eh", re.M),
    "enthalpy": re.compile(r"^Total Enthalpy\s+\.\.\.\s+(-?\d+\.\d+)\s+Eh", re.M),
    "entropy": re.compile(r"^Total entropy correction\s+\.\.\.\s+(-?\d+\.\d+)\s+Eh", re.M),
    "gibbs": re.compile(r"^Final Gibbs free energy\s+\.\.\.\s+(-?\d+\.\d+)\s+Eh", re.M),
}
_RE_FREQUENCY_ROW = re.compile(r"^\s*\d+:\s+(-?\d+\.\d+)\s+cm\*\*-1", re.M)


@dataclass(frozen=True)
class OptInfo:
    converged: bool | None
    run_done: bool
    detail: str


@dataclass(frozen=True)
class Thermo:
    electronic: float | None = None
    zpe: float | None = None
    thermal_correction: float | None = None
    enthalpy: float | None = None
    entropy: float | None = None
    gibbs: float | None = None

    @property
    def any_value(self) -> bool:
        return any(
            value is not None
            for value in (self.electronic, self.zpe, self.thermal_correction,
                          self.enthalpy, self.entropy, self.gibbs)
        )


@dataclass(frozen=True)
class Frequencies:
    values: tuple[float, ...]

    @property
    def imaginary(self) -> tuple[float, ...]:
        return tuple(value for value in self.values if value < 0)

    @property
    def real_modes(self) -> tuple[float, ...]:
        """The modes above the six zero ones ORCA prints for translations and
        rotations of a non-linear molecule."""
        return tuple(value for value in self.values if value > 0.5)


def parse_all_cartesian_coordinates(text: str) -> list[list[Atom]]:
    """Every geometry ORCA printed, in order, as parse_geometry_blocks reads it."""
    return parse_geometry_blocks(text)


def parse_optimization(text: str) -> OptInfo:
    """Whether a geometry optimisation converged."""
    if _RE_OPT_CONVERGED.search(text):
        return OptInfo(True, bool(_RE_OPT_RUN_DONE.search(text)), "Converged")
    if _RE_OPT_NOT_YET.search(text):
        return OptInfo(False, bool(_RE_OPT_RUN_DONE.search(text)), "Not converged")
    return OptInfo(None, bool(_RE_OPT_RUN_DONE.search(text)),
                   "Optimisation convergence was not reported.")


def parse_thermochemistry(text: str) -> Thermo:
    """The thermochemistry block, value by value, or None where absent."""
    values: dict[str, float | None] = {}
    for key, pattern in _RE_THERMO.items():
        match = pattern.search(text)
        values[key] = float(match.group(1)) if match else None
    return Thermo(**values)


def parse_frequencies(text: str) -> Frequencies | None:
    """The printed vibrational frequencies in cm**-1, or None."""
    start = text.find("VIBRATIONAL FREQUENCIES")
    if start == -1:
        return None
    block = text[start:]
    end = block.find("NORMAL MODES")
    if end != -1:
        block = block[:end]
    values = tuple(float(match) for match in _RE_FREQUENCY_ROW.findall(block))
    if not values:
        return None
    return Frequencies(values)


@dataclass(frozen=True)
class NormalModes:
    """The mode vectors ORCA printed, one Cartesian triplet per atom per mode.

    ORCA prints them mass-weighted by M(i,i) = 1/sqrt(m_i), in columns of six
    modes at a time, one numbered row per Cartesian coordinate: rows 0, 1, 2 are
    atom 0's x, y and z. The vectors here are exactly as printed; undoing the
    weight is the caller's job, because it needs the masses.
    """

    atom_count: int
    modes: dict
    named: tuple

    def displacement(self, mode: int):
        """One mode's vectors, per atom, or None when the block lacks it."""
        return self.modes.get(mode)

    def complete(self, mode: int) -> bool:
        vectors = self.modes.get(mode)
        return vectors is not None and len(vectors) == self.atom_count


def _is_int(token: str) -> bool:
    return token.lstrip("+-").isdigit()


def _normal_mode_chunks(lines, start):
    """Yield (mode indices, coordinate rows) for each column group in the block."""
    index = start
    chunk = []
    rows = []
    while index < len(lines):
        tokens = lines[index].split()
        index += 1
        if not tokens:
            if rows:
                yield chunk, rows
                chunk, rows = [], []
            continue
        if all(_is_int(token) for token in tokens) and 1 <= len(tokens) <= 6:
            if rows:
                yield chunk, rows
                rows = []
            chunk = [int(token) for token in tokens]
            continue
        if chunk and _is_int(tokens[0]) and len(tokens) == len(chunk) + 1:
            try:
                values = [float(token) for token in tokens[1:]]
            except ValueError:
                if rows:
                    yield chunk, rows
                return
            rows.append((int(tokens[0]), values))
            continue
        if rows:
            yield chunk, rows
            return
        # Nothing has been read yet: the block's own preamble lines, and the
        # rule under its title, are skipped rather than ending it.
        continue
    if chunk and rows:
        yield chunk, rows


def parse_normal_modes(text: str):
    """The NORMAL MODES block, or None when the output has none.

    The block follows VIBRATIONAL FREQUENCIES: a header line naming the modes in
    that column group, then one row per Cartesian coordinate. A mode is kept
    only when all 3N coordinates were printed for it, so a truncated block gives
    fewer complete modes rather than a vector with holes.
    """
    lines = (text or "").splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == "NORMAL MODES":
            start = index + 1
            break
    if start is None:
        return None
    collected = {}
    named = []
    atom_count = 0
    for chunk, rows in _normal_mode_chunks(lines, start):
        if not chunk or not rows:
            continue
        named.extend(chunk)
        for coordinate, values in rows:
            atom_count = max(atom_count, coordinate // 3 + 1)
            for position, mode in enumerate(chunk):
                if position >= len(values):
                    continue
                collected.setdefault(mode, {})[coordinate] = values
    if not collected:
        return None
    modes = {}
    for mode, coordinates in collected.items():
        if len(coordinates) < atom_count * 3:
            continue
        vectors = []
        for atom in range(atom_count):
            base = atom * 3
            vectors.append((
                float(coordinates[base][0]),
                float(coordinates[base + 1][0]),
                float(coordinates[base + 2][0]),
            ))
        modes[mode] = tuple(vectors)
    return NormalModes(atom_count=atom_count, modes=modes,
                       named=tuple(sorted(set(named))))


def cartesian_displacements(modes, mode: int, symbols):
    """One mode's vectors with ORCA's 1/sqrt(m_i) weight undone.

    Returns (vectors, True) when every atom's mass is known, so the arrows are
    true Cartesian displacements, and (vectors, False) when one is not, in which
    case the vectors stay as ORCA printed them and the caller must say so.
    """
    from .geometry import atomic_mass

    vectors = modes.displacement(mode)
    if vectors is None:
        return None, False
    masses = [atomic_mass(symbol) for symbol in symbols]
    if len(masses) != len(vectors) or any(mass is None for mass in masses):
        return list(vectors), False
    # v_printed = u / sqrt(m)  ->  u = v_printed * sqrt(m)
    scaled = [
        (vector[0] * math.sqrt(mass), vector[1] * math.sqrt(mass),
         vector[2] * math.sqrt(mass))
        for vector, mass in zip(vectors, masses)
    ]
    return scaled, True


_RE_SHIELDING_ROW = re.compile(
    r"^\s*(\d+)\s+([A-Z][a-z]?)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s*$", re.M
)
_RE_ABSORPTION_ROW = re.compile(
    r"^\s*(\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+", re.M
)

# One CD spectrum row: "0-1A1 -> 0-1A2  4.040866  32591.8  306.8  -0.00000 ...".
# The four numbers after the arrow are the energy in eV, the energy in cm**-1,
# the wavelength in nm and the rotatory strength R.
_RE_CD_ROW = re.compile(
    r"^\s*(\S+)\s*->\s*(\S+)\s+"
    r"(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)",
    re.M,
)
_RE_ESD_RATE = re.compile(
    r"The calculated\s+(\w+)\s+rate constant is\s+(-?[\d.]+(?:[eE][-+]?\d+)?)\s+s-1"
)
_RE_ESD_SPLIT = re.compile(
    r"with\s+(\d+(?:\.\d+)?)%\s+from FC and\s+(\d+(?:\.\d+)?)%\s+from HT"
)
_RE_ESD_SPECTRUM = re.compile(r"The (\w+) spectrum was saved in\s+(\S+)")


_RE_RAMAN_ROW = re.compile(
    r"^\s*(\d+):\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)", re.M
)


@dataclass(frozen=True)
class RamanMode:
    mode: int
    frequency: float
    activity: float
    depolarization: float


_RE_IR_ROW = re.compile(
    r"^\s*(\d+):\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)",
    re.M,
)


@dataclass(frozen=True)
class IrMode:
    mode: int
    frequency: float
    epsilon: float
    intensity: float          # km/mol, the column ORCA labels "Int"
    t2: float


def parse_ir_spectrum(text: str) -> list[IrMode] | None:
    """The IR SPECTRUM table: mode, cm**-1, eps, intensity in km/mol, T**2."""
    start = text.find("IR SPECTRUM")
    if start == -1:
        return None
    block = text[start:]
    end = block.find("THERMOCHEMISTRY")
    if end != -1:
        block = block[:end]
    rows = [
        IrMode(int(mode), float(freq), float(eps), float(intensity), float(t2))
        for mode, freq, eps, intensity, t2 in _RE_IR_ROW.findall(block)
    ]
    return rows or None


_RE_COUPLING_PAIR = re.compile(
    r"NUCLEUS A =\s*([A-Z][a-z]?)\s+(\d+)\s+NUCLEUS B =\s*([A-Z][a-z]?)\s+(\d+)"
)
_RE_COUPLING_TOTAL = re.compile(
    r"J\[\d+,\d+\]\(Total\)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+"
    r"(-?\d+\.\d+)\s+iso=\s+(-?\d+\.\d+)"
)
_RE_COUPLING_R = re.compile(r"r\(AB\)\s*=\s*(-?\d+\.\d+)")


@dataclass(frozen=True)
class Coupling:
    element_a: str
    index_a: int
    element_b: str
    index_b: int
    j_iso: float
    j_x: float
    j_y: float
    j_z: float
    distance: float | None


def parse_coupling_constants(text: str) -> list[Coupling] | None:
    """The spin-spin coupling constants, one row per nucleus pair."""
    start = text.find("NMR SPIN-SPIN COUPLING CONSTANTS")
    if start == -1:
        return None
    block = text[start:]
    pairs = list(_RE_COUPLING_PAIR.finditer(block))
    if not pairs:
        return None
    rows: list[Coupling] = []
    for position, match in enumerate(pairs):
        end = pairs[position + 1].start() if position + 1 < len(pairs) else len(block)
        chunk = block[match.end():end]
        total = _RE_COUPLING_TOTAL.search(chunk)
        if not total:
            continue
        distance = _RE_COUPLING_R.search(chunk)
        rows.append(
            Coupling(
                match.group(1), int(match.group(2)), match.group(3), int(match.group(4)),
                float(total.group(4)), float(total.group(1)), float(total.group(2)),
                float(total.group(3)),
                float(distance.group(1)) if distance else None,
            )
        )
    return rows or None


def parse_raman_spectrum(text: str) -> list[RamanMode] | None:
    """The RAMAN SPECTRUM table: mode, cm**-1, activity, depolarization."""
    start = text.find("RAMAN SPECTRUM")
    if start == -1:
        return None
    block = text[start:]
    rows = [
        RamanMode(int(mode), float(freq), float(activity), float(depol))
        for mode, freq, activity, depol in _RE_RAMAN_ROW.findall(block)
    ]
    return rows or None


@dataclass(frozen=True)
class Shielding:
    index: int
    element: str
    isotropic: float
    anisotropy: float


@dataclass(frozen=True)
class ExcitedState:
    state: int
    energy_cm: float
    wavelength_nm: float
    fosc: float
    energy_ev: float = 0.0


# One electron volt in wavenumbers (CODATA 2018: 8065.544 004 cm**-1), and the
# wavenumber-to-wavelength product, so the three units ORCA prints agree here.
CM_PER_EV = 8065.544
NM_CM = 1.0e7


@dataclass(frozen=True)
class CdTransition:
    """One row of ORCA's CD spectrum: the rotatory strength of a transition.

    ORCA prints R in 1e-40 cgs (esu**2 cm**2), the unit its own column header
    names, and that is the number kept here.
    """

    transition: str
    energy_ev: float
    energy_cm: float
    wavelength_nm: float
    rotatory: float


@dataclass(frozen=True)
class EsdResult:
    kind: str | None
    rate: float | None
    fc_percent: float | None
    ht_percent: float | None
    spectrum: str | None


def parse_nmr_shieldings(text: str) -> list[Shielding] | None:
    """The per-nucleus isotropic and anisotropic shieldings, or None."""
    start = text.find("CHEMICAL SHIELDING SUMMARY (ppm)")
    if start == -1:
        return None
    block = text[start:]
    end = block.find("NMR SPIN-SPIN COUPLING CONSTANTS")
    if end != -1:
        block = block[:end]
    rows = [
        Shielding(int(index), element, float(isotropic), float(anisotropy))
        for index, element, isotropic, anisotropy in _RE_SHIELDING_ROW.findall(block)
    ]
    return rows or None


_ABSORPTION_HEADER = "ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS"
# A real ORCA absorption row: "1-1A  ->  1-1A   5.232648   42204.2   236.9   0.0000000".
# The three numbers after the arrow are the energy in eV and in cm**-1 and the
# wavelength in nm, and the fourth is the oscillator strength. Which of the
# first two is which is settled by their size rather than by column order: ORCA
# has printed both, and 5.23 eV is never 42204 cm**-1.
_RE_ARROW_ROW = re.compile(r"^\s*(\S+)\s*->\s*(\S+)\s+(.*)$")
_RE_FLOAT = re.compile(r"-?\d+\.\d+(?:[eE][-+]?\d+)?")
# The fallback: "STATE  1:  E=   0.192321 au   5.2334 eV   42208.5 cm**-1".
_RE_EXCITED_STATE = re.compile(
    r"STATE\s+\d+:\s+E=\s*(-?\d+\.\d+)\s+au\s+"
    r"(-?\d+\.\d+)\s+eV\s+(-?\d+\.\d+)\s+cm\*\*-1", re.I
)


def _state_from_arrow_row(line: str, number: int) -> ExcitedState | None:
    match = _RE_ARROW_ROW.match(line)
    if match is None:
        return None
    values = [float(item) for item in _RE_FLOAT.findall(match.group(3))]
    if len(values) < 3:
        return None
    first, second = values[0], values[1]
    if first < 100.0 and second > 500.0:
        ev, cm = first, second
    else:
        cm, ev = first, second
    nm = values[2] if values[2] > 0.0 else (NM_CM / cm if cm else 0.0)
    fosc = values[3] if len(values) > 3 else 0.0
    return ExcitedState(number, cm, nm, fosc, ev)


def _state_from_plain_row(line: str) -> ExcitedState | None:
    match = _RE_ABSORPTION_ROW.match(line)
    if match is None:
        return None
    cm = float(match.group(2))
    return ExcitedState(
        int(match.group(1)), cm, float(match.group(3)), float(match.group(4)),
        cm / CM_PER_EV if CM_PER_EV else 0.0,
    )


_RE_SCF_CYCLE = re.compile(
    r"^\s*(\d+)\s+(-?\d+\.\d{6,})\s+(-?\d+\.\d+)\s", re.M
)


def parse_scf_cycles(text: str) -> list[tuple[int, float]]:
    """Every SCF cycle and its total energy, from the SCF ITERATIONS table.

    The last table wins, as with the excited states: an optimisation prints one
    per geometry, and the last is the one the run ended on.
    """
    start = text.rfind("SCF ITERATIONS")
    if start == -1:
        return []
    cycles: list[tuple[int, float]] = []
    for line in text[start:].splitlines()[1:]:
        match = _RE_SCF_CYCLE.match(line)
        if match is None:
            if cycles:
                break
            continue
        cycles.append((int(match.group(1)), float(match.group(2))))
    return cycles


def parse_tddft_states(text: str) -> list[ExcitedState] | None:
    """The last absorption spectrum table ORCA printed.

    The last one, not the first: in an excited-state optimisation ORCA prints a
    table at every geometry it tries, and only the final table describes the
    geometry the run converged to. Each state carries its energy in cm**-1, in
    eV and as a wavelength in nm, and its oscillator strength.
    """
    start = text.rfind(_ABSORPTION_HEADER)
    if start != -1:
        states: list[ExcitedState] = []
        for line in text[start:].splitlines()[1:]:
            state = _state_from_arrow_row(line, len(states) + 1)
            if state is None:
                state = _state_from_plain_row(line)
            if state is None:
                if states:
                    break
                continue
            states.append(state)
        sane = _sane_states(states)
        if sane:
            return sane
    # No absorption table: the excited-state block names the same transitions,
    # and its first line is the first transition.
    states = []
    for match in _RE_EXCITED_STATE.finditer(text):
        ev, cm = float(match.group(2)), float(match.group(3))
        states.append(ExcitedState(
            len(states) + 1, cm, NM_CM / cm if cm else 0.0, 0.0, ev,
        ))
    return _sane_states(states)


def _state_is_sane(state: ExcitedState) -> bool:
    """True when a parsed transition's own numbers agree and are possible.

    An excitation is a positive energy above the ground state, and its three
    units describe the same photon. A row that came out as 0.0 cm**-1, or as a
    0.1 nm wavelength, is a line read wrongly - a state 5.36 eV above the
    ground state cannot be 0 cm**-1 - and reporting it wrote "lowest
    excitation 0.0 cm**-1 (0.1 nm)" into a chain record.
    """
    if state.energy_cm <= 1.0 or state.energy_ev <= 0.0:
        return False
    if abs(state.energy_cm / CM_PER_EV - state.energy_ev) > 0.05:
        return False
    if state.wavelength_nm > 0.0:
        expected = NM_CM / state.energy_cm
        if abs(state.wavelength_nm - expected) > max(1.0, 0.02 * expected):
            return False
    return True


def _sane_states(states: list[ExcitedState]) -> list[ExcitedState] | None:
    """The transitions that survived their own arithmetic, or None."""
    kept = [state for state in states if _state_is_sane(state)]
    return kept or None




def parse_cd_spectrum(text: str) -> list[CdTransition] | None:
    """ORCA's CD spectrum table: the rotatory strength of each transition.

    The table is the one ORCA prints under "CD SPECTRUM VIA TRANSITION
    ELECTRIC DIPOLE MOMENTS"; it is not an optical rotation, which ORCA does
    not compute, but its R column is the quantity optical rotation is built
    from. Returns None when the output has no such table.
    """
    start = text.find("CD SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS")
    if start == -1:
        return None
    block = text[start:]
    end = block.find("CD SPECTRUM VIA TRANSITION VELOCITY DIPOLE MOMENTS")
    if end != -1:
        block = block[:end]
    rows = []
    for match in _RE_CD_ROW.finditer(block):
        rows.append(
            CdTransition(
                transition=f"{match.group(1)} -> {match.group(2)}",
                energy_ev=float(match.group(3)),
                energy_cm=float(match.group(4)),
                wavelength_nm=float(match.group(5)),
                rotatory=float(match.group(6)),
            )
        )
    return rows or None


def parse_esd(text: str) -> EsdResult:
    """The rate constant ORCA_ESD printed at the end of the run, if any."""
    rate_match = _RE_ESD_RATE.search(text)
    split_match = _RE_ESD_SPLIT.search(text)
    spectrum_match = _RE_ESD_SPECTRUM.search(text)
    return EsdResult(
        kind=rate_match.group(1) if rate_match else None,
        rate=float(rate_match.group(2)) if rate_match else None,
        fc_percent=float(split_match.group(1)) if split_match else None,
        ht_percent=float(split_match.group(2)) if split_match else None,
        spectrum=f"{spectrum_match.group(1)} ({spectrum_match.group(2)})"
        if spectrum_match else None,
    )


def summarize(text: str) -> Summary:
    """Everything the summary panel shows, from one output text."""
    summary = Summary()
    summary.terminated_normally = parse_terminated_normally(text)
    summary.input_rejection = parse_input_rejection(text)
    summary.error_line = parse_error_termination(text)
    summary.final_energy_eh = parse_final_energy_eh(text)
    summary.scf = parse_scf(text)
    summary.wall_time = parse_wall_time(text)
    gap = parse_homo_lumo_gap(text)
    if gap is not None:
        summary.gap = gap
    else:
        tables = parse_orbital_tables(text)
        if len(tables) > 1:
            summary.gap_reason = (
                "ORCA printed orbital energies per spin (open shell), so no "
                "single HOMO-LUMO gap is shown."
            )
        elif not tables:
            if "ORBITAL ENERGIES" in text:
                summary.gap_reason = (
                    "ORCA printed an orbital energies table, but no rows of it "
                    "could be read."
                )
            else:
                summary.gap_reason = "ORCA did not print orbital energies for this run."
        else:
            summary.gap_reason = (
                "The printed orbital energies did not show both a HOMO and a LUMO."
            )
    return summary
