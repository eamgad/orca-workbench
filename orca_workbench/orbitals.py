"""HOMO and LUMO pictures: ORCA's own plotting tool, then Avogadro.

The orbital itself is not in the output text. ORCA keeps the wavefunction in
the ``.gbw`` file it writes next to the input, and the output only carries the
energies and occupations. So a picture of an orbital is a two-step chain:

1. ``orca_plot`` reads the ``.gbw`` and writes a Gaussian cube file for one
   orbital.
2. Avogadro reads that cube and draws an isosurface of it.

How step 1 is driven. The ORCA 7.0 manual documents two forms, and only one of
them is a batch form:

* ``orca_plot <gbw> <inputfile>``, with a fixed-syntax input file: manual
  section 9.2.7.7, "Running orca_plot via input file"
  (https://www.faccts.de/docs/orca/7.0/manual/contents/utilitiesvisualization/utilities.html).
  This module writes that input file and calls it this way.
* ``orca_plot <gbw> -i``, the interactive menu, where you type the numbered
  options. The manual documents it as interactive only and says nothing about
  piping the answers in, which is what an earlier build of this app did.

The other documented route is inside the job itself: a ``%plots`` block with
``Format Gaussian_Cube`` and ``MO("file.cube", n, op)`` in the input file
(section 9.1.2, "Orbital and Density Plots"). That one writes the cubes during
a run, so it needs a run; this module can write such an input file for a single
point on the finished geometry, which is one SCF rather than a whole job.
"""
from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass

from .geometry import ATOMIC_NUMBER, Atom

MANUAL_SECTION = "9.2.7.7, 'Running orca_plot via input file'"
MANUAL_URL = (
    "https://www.faccts.de/docs/orca/7.0/manual/contents/"
    "utilitiesvisualization/utilities.html"
)
PLOTS_URL = (
    "https://www.faccts.de/docs/orca/7.0/manual/contents/"
    "utilitiesvisualization/plots.html"
)

# How many intervals per side the cube grid gets. The manual's example input
# file uses 100; the manual's interactive example uses 80.
DEFAULT_NGRID = 80

# The manual's input file example pads the box by this much beyond the atoms
# ("add 7 bohrs to each dimension", section 9.1.2).
BOX_PADDING_BOHR = 7.0

BOHR_PER_ANGSTROM = 1.8897261246257702


class OrbitalPlotError(Exception):
    """orca_plot did not produce the cube, with what it printed kept."""

    def __init__(self, message: str, output: str = "") -> None:
        super().__init__(message)
        self.output = output


@dataclass(frozen=True)
class Orbital:
    """One orbital the MO table marks, with the numbers that identify it."""

    role: str                  # "HOMO" or "LUMO"
    index: int                 # the orbital number ORCA printed
    energy_eh: float
    energy_ev: float

    @property
    def label(self) -> str:
        return (
            f"{self.role}: orbital {self.index}, "
            f"{self.energy_eh:.6f} Eh ({self.energy_ev:.4f} eV)"
        )


@dataclass(frozen=True)
class DerivedIndices:
    """Orbital numbers worked out from the electron count.

    ``reason`` says why there are none when there are none, in words that can
    be shown to the user unchanged.
    """

    homo: int | None = None
    lumo: int | None = None
    operator: int = 0
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.homo is not None


def electrons_for(atoms, charge: int) -> int:
    """The electron count from the atoms and the charge.

    Exact for an all-electron calculation. For an element whose basis carries an
    effective core potential this overcounts, because ORCA then has only the
    valence electrons; the orbital table in the output is the authority in that
    case.
    """
    total = 0
    for atom in atoms or []:
        symbol = atom.symbol.strip().capitalize()
        if symbol not in ATOMIC_NUMBER:
            raise ValueError(f"unknown element {atom.symbol!r}")
        total += ATOMIC_NUMBER[symbol]
    return total - int(charge)


def homo_lumo_indices(electrons: int, multiplicity: int) -> DerivedIndices:
    """HOMO and LUMO orbital numbers from the electron count.

    ORCA numbers orbitals from zero, so a closed-shell system with N electrons
    has orbitals 0 to N/2-1 occupied: the HOMO is N/2-1 and the LUMO N/2. That
    is the only case this will answer. An open-shell system has separate alpha
    and beta sets whose printed numbering this cannot pin down without the
    table, and an odd electron count cannot be a closed shell at all.
    """
    if multiplicity < 1:
        return DerivedIndices(reason=f"a multiplicity of {multiplicity} is not valid.")
    if multiplicity > 1:
        return DerivedIndices(
            reason=(
                "This is an open-shell calculation (multiplicity "
                f"{multiplicity}), so the HOMO sits in either the alpha or the "
                "beta set and the orbital numbering depends on the table ORCA "
                "printed. The table's own marking is used instead."
            )
        )
    if electrons % 2:
        return DerivedIndices(
            reason=(
                f"{electrons} electrons with multiplicity 1 is not a closed "
                "shell, so the orbital numbers cannot be worked out from the "
                "count. The table's own marking is used instead."
            )
        )
    occupied = electrons // 2
    if occupied < 1:
        return DerivedIndices(reason="There are no occupied orbitals to plot.")
    return DerivedIndices(homo=occupied - 1, lumo=occupied, operator=0)


# ----------------------------------------------------------------------
# files
# ----------------------------------------------------------------------
def gbw_path(output_path: str | None) -> str | None:
    """The .gbw ORCA leaves beside the output, or None when it is not there."""
    if not output_path:
        return None
    stem, _ = os.path.splitext(output_path)
    for suffix in (".gbw", ".GBW"):
        candidate = stem + suffix
        if os.path.isfile(candidate):
            return candidate
    return None


def expected_gbw(output_path: str | None) -> str:
    """Where the .gbw would be, whether or not it exists."""
    if not output_path:
        return ""
    return os.path.splitext(output_path)[0] + ".gbw"


def _as_paths(orca_paths) -> list[str]:
    if not orca_paths:
        return []
    if isinstance(orca_paths, str):
        return [orca_paths]
    return [path for path in orca_paths if path]


def find_orca_plot(orca_paths) -> tuple[str | None, list[str]]:
    """orca_plot sits beside orca itself: look beside every orca we know about.

    ``orca_paths`` is one path or several: the orca.exe in Settings, the one the
    runner actually found, and the usual install locations. Returns the path it
    used and every place it looked, in the order it looked, so the window can
    name them.
    """
    tried: list[str] = []
    seen: set[str] = set()
    for orca_path in _as_paths(orca_paths):
        folder = os.path.dirname(os.path.abspath(orca_path))
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        names = (["orca_plot.exe", "orca_plot"] if os.name == "nt"
                 else ["orca_plot", "orca_plot.exe"])
        for name in names:
            candidate = os.path.join(folder, name)
            tried.append(candidate)
            if os.path.isfile(candidate):
                return candidate, tried
    return None, tried


def cube_name(gbw: str, index: int, operator: int = 0) -> str:
    """The cube file name this app asks orca_plot for."""
    stem = os.path.splitext(os.path.basename(gbw))[0]
    spin = "a" if operator == 0 else "b"
    return f"{stem}.mo{index}{spin}.cube"


def box_extents(atoms, padding: float = BOX_PADDING_BOHR):
    """The cube box: the atoms plus the manual's 7 bohr, in bohr."""
    if not atoms:
        raise OrbitalPlotError(
            "The cube needs a geometry to size it, and no coordinates were read "
            "from this output."
        )
    xs = [atom.x * BOHR_PER_ANGSTROM for atom in atoms]
    ys = [atom.y * BOHR_PER_ANGSTROM for atom in atoms]
    zs = [atom.z * BOHR_PER_ANGSTROM for atom in atoms]
    return (
        (min(xs) - padding, max(xs) + padding),
        (min(ys) - padding, max(ys) + padding),
        (min(zs) - padding, max(zs) + padding),
    )


def plot_input_text(
    index: int,
    operator: int,
    cube_file: str,
    ngrid: int = DEFAULT_NGRID,
    extents=None,
) -> str:
    """The orca_plot input file, in the order the manual's example gives.

    Section 9.2.7.7 lists the lines in this order: plot type, plot format,
    orbital and operator, state, input file, output file, contours, contour
    mode, skeleton, spheres, colour, the three grid dimensions, the three
    min/max pairs, the three orientation atoms and the three orientation
    vectors.
    """
    if extents is None:
        extents = ((-20.0, 20.0), (-20.0, 20.0), (-20.0, 20.0))
    (x0, x1), (y0, y1), (z0, z1) = extents
    lines = [
        "1",                        # plot type: 1 = molecular orbital
        "7",                        # plot format: 7 = Gaussian cube
        f"{int(index)} {int(operator)}",   # orbital number, operator
        "0",                        # state the density belongs to
        "-",                        # input file (none)
        cube_file,                  # output file
        "10",                       # number of contours
        "0",                        # contour mode
        "0",                        # draw a skeleton?
        "0",                        # draw atoms as spheres?
        "0",                        # use colour?
        f"{int(ngrid)} {int(ngrid)} {int(ngrid)}",
        f"{x0:.6f} {x1:.6f}",
        f"{y0:.6f} {y1:.6f}",
        f"{z0:.6f} {z1:.6f}",
        "0 1 2",                    # orientation atoms
        "1.0 0.0 0.0",
        "0.0 1.0 0.0",
        "0.0 0.0 1.0",
    ]
    return "\n".join(lines) + "\n"


def plot_input_path(gbw: str, index: int, operator: int = 0) -> str:
    stem = os.path.splitext(os.path.basename(gbw))[0]
    spin = "a" if operator == 0 else "b"
    return os.path.join(os.path.dirname(os.path.abspath(gbw)),
                        f"{stem}.mo{index}{spin}.plotinp")


def plot_orbital(
    orca_plot: str,
    gbw: str,
    index: int,
    atoms=None,
    ngrid: int = DEFAULT_NGRID,
    operator: int = 0,
    timeout: float = 600.0,
    run=subprocess.run,
    log=None,
) -> str:
    """Run orca_plot for one orbital and return the cube file it wrote.

    ``log`` is called with lines describing exactly what was done: the command,
    the working directory, the input file, the exit code and everything the
    program printed. That is what gets sent back when a step fails.
    """
    folder = os.path.dirname(os.path.abspath(gbw))
    cube = os.path.join(folder, cube_name(gbw, index, operator))
    input_path = plot_input_path(gbw, index, operator)
    text = plot_input_text(index, operator, cube, ngrid, box_extents(atoms))
    with open(input_path, "w", encoding="utf-8") as handle:
        handle.write(text)

    command = [orca_plot, gbw, input_path]
    if log:
        log(f"command: {subprocess.list2cmdline(command)}")
        log(f"working directory: {folder}")
        log(f"orca_plot input file {os.path.basename(input_path)}:")
        for line in text.splitlines():
            log(f"  {line}")

    # A cube left over from an earlier press would otherwise pass for a new one.
    if os.path.isfile(cube):
        try:
            os.remove(cube)
        except OSError:
            pass

    started = time.time()
    try:
        completed = run(
            command,
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        if log:
            log(f"result: {orca_plot} could not be started")
        raise OrbitalPlotError(
            f"orca_plot could not be started from {orca_plot}."
        ) from None
    except subprocess.TimeoutExpired as error:
        if log:
            log(f"result: still running after {timeout:.0f} s, stopped")
            log(f"stdout so far:\n{error.stdout or ''}")
        raise OrbitalPlotError(
            f"orca_plot was still running after {timeout:.0f} s and was stopped."
        ) from None

    elapsed = time.time() - started
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if log:
        log(f"exit code: {completed.returncode} after {elapsed:.1f} s")
        log(f"stdout:\n{completed.stdout or '(empty)'}")
        log(f"stderr:\n{completed.stderr or '(empty)'}")
    if not os.path.isfile(cube):
        if log:
            log(f"result: no cube at {cube}")
        tail = "\n".join(output.splitlines()[-12:])
        raise OrbitalPlotError(
            f"orca_plot finished without writing {os.path.basename(cube)}.", tail
        )
    if log:
        log(f"result: {os.path.basename(cube)}, {os.path.getsize(cube)} bytes")
    return cube


def plot_pair(
    orca_plot: str,
    gbw: str,
    homo: Orbital,
    lumo: Orbital | None,
    atoms=None,
    ngrid: int = DEFAULT_NGRID,
    timeout: float = 600.0,
    run=subprocess.run,
    log=None,
) -> list[tuple[Orbital, str]]:
    """The HOMO cube, and the LUMO cube when the run has one."""
    cubes = [(homo, plot_orbital(orca_plot, gbw, homo.index, atoms, ngrid, 0,
                                 timeout, run, log))]
    if lumo is not None:
        cubes.append(
            (lumo, plot_orbital(orca_plot, gbw, lumo.index, atoms, ngrid, 0,
                                timeout, run, log))
        )
    return cubes


# ----------------------------------------------------------------------
# the %plots route
# ----------------------------------------------------------------------
def plots_block(homo: int, lumo: int | None, operator: int = 0,
                ngrid: int = DEFAULT_NGRID, stem: str = "plot") -> str:
    """A ``%plots`` block that has ORCA write both cubes during the run.

    Syntax from section 9.1.2 of the manual: ``Format Gaussian_Cube`` and one
    ``MO("file.cube", orbital, operator);`` per orbital, with ``dim1`` to
    ``dim3`` for the resolution. The min/max lines are left out, which the
    manual says makes ORCA size the box from the atoms plus 7 bohr.
    """
    spin = "a" if operator == 0 else "b"
    lines = [
        "%plots",
        "  Format Gaussian_Cube",
        f"  dim1 {int(ngrid)}",
        f"  dim2 {int(ngrid)}",
        f"  dim3 {int(ngrid)}",
        f'  MO("{stem}.mo{homo}{spin}.cube", {int(homo)}, {int(operator)})',
    ]
    if lumo is not None:
        lines.append(f'  MO("{stem}.mo{lumo}{spin}.cube", {int(lumo)}, {int(operator)})')
    lines.append("end")
    return "\n".join(lines)


def input_echo(output_text: str) -> list[str]:
    """The input file ORCA echoes at the top of its output, without the "|  n>"."""
    lines = (output_text or "").splitlines()
    start = None
    for position, line in enumerate(lines):
        if line.strip().upper().startswith("INPUT FILE"):
            start = position + 1
            break
    if start is None:
        return []
    echoed: list[str] = []
    for line in lines[start:]:
        stripped = line.rstrip()
        if stripped.startswith("====") or not stripped.strip():
            if echoed:
                break
            continue
        marker = stripped.find(">")
        if marker > 0 and "|" in stripped[:marker]:
            echoed.append(stripped[marker + 1:].strip())
        elif echoed:
            break
    return echoed


def charge_and_multiplicity(echoed: list[str]) -> tuple[int, int] | None:
    """Charge and multiplicity from the echoed ``* xyz <charge> <mult>`` line."""
    for line in echoed:
        parts = line.replace("*", " ").split()
        if len(parts) >= 3 and parts[0].lower() == "xyz":
            try:
                return int(parts[1]), int(parts[2])
            except ValueError:
                return None
    return None


def _job_keywords() -> set[str]:
    from . import jobtypes

    words: set[str] = set()
    for job in jobtypes.JOB_TYPES:
        words.update(word.lower() for word in job.keywords)
    return words


def plot_job_input(output_text: str, atoms, homo: int, lumo: int | None,
                   ngrid: int = DEFAULT_NGRID, stem: str = "plot",
                   operator: int = 0) -> str | None:
    """A single-point input that writes both cubes, or None with no echo.

    The keyword line and the charge come from the input file ORCA echoed into
    the output, so the method and basis are the run's own. Job-type keywords are
    dropped, because this job is a single point: the cubes need the wavefunction
    and nothing else.
    """
    echoed = input_echo(output_text)
    if not echoed:
        return None
    charges = charge_and_multiplicity(echoed)
    if charges is None:
        return None
    charge, multiplicity = charges

    kept: list[str] = []
    dropped: list[str] = []
    job_words = _job_keywords()
    for line in echoed:
        if not line.lstrip().startswith("!"):
            continue
        words = line.lstrip()[1:].split()
        for word in words:
            if word.lower() in job_words or word.lower() in {
                "opt", "freq", "numfreq", "raman", "sp", "tightopt", "looseopt",
                "verytightopt",
            }:
                if word not in dropped:
                    dropped.append(word)
                continue
            if word not in kept:
                kept.append(word)

    header = "! " + " ".join(kept + ["SP"]) if kept else "! SP"
    parts = [
        f"# Plot job written by ORCA Workbench for orbitals {homo}"
        + (f" and {lumo}" if lumo is not None else ""),
        "# Single point on the finished geometry, with a %plots block so ORCA",
        "# writes the cubes itself. The method and basis are the run's own.",
    ]
    if dropped:
        parts.append(f"# Job-type keywords dropped from the original: {' '.join(dropped)}")
    parts.append(header)
    parts.append(plots_block(homo, lumo, operator, ngrid, stem))
    parts.append(f"* xyz {charge} {multiplicity}")
    for atom in atoms or []:
        parts.append(atom.as_xyz_line())
    parts.append("*")
    return "\n".join(parts) + "\n"


MISSING_GBW = (
    "This run's .gbw is not next to its output, and the orbital data lives only "
    "in that file: ORCA writes it beside the input while the job runs, and the "
    "output text holds the energies, not the orbitals. Looked for {path}. If it "
    "was deleted, or the output was copied here on its own, run the job again "
    "(any SCF job leaves a .gbw) and press this button on that run."
)

def missing_orca_plot_message(tried: list[str], orca_paths) -> str:
    """What to say when no orca_plot was found: where, and what to do instead."""
    places = "\n".join(f"  {path}" for path in tried) if tried else "  (nowhere: no ORCA path is known yet)"
    used = ", ".join(_as_paths(orca_paths)) or "none"
    return (
        "orca_plot was not found. This window looked beside the ORCA program it "
        f"knows about ({used}), at these files:\n{places}\n\n"
        "orca_plot ships in the same folder as orca.exe. If ORCA is installed "
        "somewhere else, set the orca.exe path in Settings > Programs and press "
        "Draw both again.\n\n"
        "You do not need orca_plot at all for the other route: press "
        "Write a plot job... below. That writes a single-point input with a "
        "%plots block, so ORCA itself writes both cubes when you run it."
    )

NO_GEOMETRY = (
    "This output has no coordinates this window could read, and the cube box is "
    "sized from them. Open the run that produced the orbitals, not a copied "
    "fragment of it."
)
