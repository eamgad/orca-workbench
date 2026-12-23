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
    """Every CARTESIAN COORDINATES (ANGSTROEM) block ORCA printed, in order."""
    blocks: list[list[Atom]] = []
    for chunk in _RE_CARTESIANS.split(text)[1:]:
        atoms = parse_cartesian_coordinates(
            "CARTESIAN COORDINATES (ANGSTROEM)\n" + chunk
        )
        if atoms:
            blocks.append(atoms)
    return blocks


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


_RE_SHIELDING_ROW = re.compile(
    r"^\s*(\d+)\s+([A-Z][a-z]?)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s*$", re.M
)
_RE_ABSORPTION_ROW = re.compile(
    r"^\s*(\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+", re.M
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


def parse_tddft_states(text: str) -> list[ExcitedState] | None:
    """The absorption spectrum table: state, cm**-1, nm and oscillator strength."""
    start = text.find("ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS")
    if start == -1:
        return None
    block = text[start:]
    states = []
    for line in block.splitlines()[1:]:
        match = _RE_ABSORPTION_ROW.match(line)
        if not match:
            if states:
                break
            continue
        states.append(
            ExcitedState(
                int(match.group(1)), float(match.group(2)),
                float(match.group(3)), float(match.group(4)),
            )
        )
    return states or None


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
