"""Reading the numbers out of an ORCA output file.

Every function here takes the output text and returns either a value or None
when ORCA did not print it. None means "not reported" - callers show that in
words rather than putting a zero on screen. Nothing is estimated or inferred
from a neighbouring number.

No Qt in this module.
"""
from __future__ import annotations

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


def parse_orbital_energies(text: str) -> list[tuple[int, float, float, float]]:
    """Rows of the first ORBITAL ENERGIES table: (index, occupancy, Eh, eV).

    Returns an empty list when there is no table, and also when the table is
    spin-resolved (open shell), where a single HOMO/LUMO pair would be
    ambiguous.
    """
    start = text.find("ORBITAL ENERGIES")
    if start == -1:
        return []
    rows: list[tuple[int, float, float, float]] = []
    started = False
    for line in text[start:].splitlines()[1:]:
        if line.strip().startswith("SPIN DOWN"):
            return []
        match = _RE_ORBITAL_ROW.match(line)
        if match is not None:
            started = True
            rows.append(
                (
                    int(match.group(1)),
                    float(match.group(2)),
                    float(match.group(3)),
                    float(match.group(4)),
                )
            )
            continue
        if started:
            break
    return rows


def parse_homo_lumo_gap(text: str) -> Gap | None:
    """HOMO-LUMO gap from the printed orbital energies, or None.

    The gap is the difference between the printed LUMO and HOMO energies; it is
    not printed by ORCA as its own line, so the caller says where it came from.
    """
    rows = parse_orbital_energies(text)
    if not rows:
        return None
    homo = None
    lumo = None
    for index, occupancy, energy_eh, energy_ev in rows:
        if occupancy >= 0.5:
            homo = (energy_eh, energy_ev)
        elif homo is not None and lumo is None:
            lumo = (energy_eh, energy_ev)
            break
    if homo is None or lumo is None:
        return None
    return Gap(
        eh=lumo[0] - homo[0],
        ev=lumo[1] - homo[1],
        source="from the printed orbital energies",
    )


def parse_cartesian_coordinates(text: str) -> list[Atom] | None:
    """The last CARTESIAN COORDINATES (ANGSTROEM) block ORCA printed.

    That is the geometry ORCA says it used, so it is what a viewer should show
    after a job. Returns None when the block is not there.
    """
    matches = list(_RE_CARTESIANS.finditer(text))
    if not matches:
        return None
    atoms: list[Atom] = []
    for line in text[matches[-1].end():].splitlines():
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
    return atoms or None


def summarize(text: str) -> Summary:
    """Everything the summary panel shows, from one output text."""
    summary = Summary()
    summary.terminated_normally = parse_terminated_normally(text)
    summary.error_line = parse_error_termination(text)
    summary.final_energy_eh = parse_final_energy_eh(text)
    summary.scf = parse_scf(text)
    summary.wall_time = parse_wall_time(text)
    gap = parse_homo_lumo_gap(text)
    if gap is not None:
        summary.gap = gap
    elif not parse_orbital_energies(text):
        if "ORBITAL ENERGIES" in text:
            summary.gap_reason = (
                "ORCA printed orbital energies per spin (open shell), so no "
                "single HOMO-LUMO gap is shown."
            )
        else:
            summary.gap_reason = "ORCA did not print orbital energies for this run."
    else:
        summary.gap_reason = "The printed orbital energies did not show both a HOMO and a LUMO."
    return summary
