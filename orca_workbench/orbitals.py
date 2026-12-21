"""HOMO and LUMO pictures: ORCA's own plotting tool, then Avogadro.

The orbital itself is not in the output text. ORCA keeps the wavefunction in
the ``.gbw`` file it writes next to the input, and the output only carries the
energies and occupations. So a picture of an orbital is a two-step chain:

1. ``orca_plot`` reads the ``.gbw`` and writes a Gaussian cube file for one
   orbital.
2. Avogadro reads that cube and draws an isosurface of it.

The prompt sequence for step 1 is the one the ORCA 7.0 manual prints in its own
worked example, "orca_plot" -> "Perform Orbital Plots":
https://www.faccts.de/docs/orca/7.0/manual/contents/utilitiesvisualization/utilities.html
The manual documents the tool as an interactive program: it lists twelve
numbered options and you type the numbers. It documents no batch mode, so this
module feeds the answers to those prompts on standard input, in the order the
manual's transcript shows them, and then checks for the cube file the manual
says the run produces. Nothing here parses or invents orbital data.

The manual also documents the other way to get the same cube, from inside the
job: a ``%plots`` block with ``Format Gaussian_Cube`` and ``MO("file.cube", 20,
0)`` in the input file ("Orbital and Density Plots", same manual). That route
needs the job to run again, so the button uses the post-hoc one.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

MANUAL_SECTION = "orca_plot, 'Perform Orbital Plots'"
MANUAL_URL = (
    "https://www.faccts.de/docs/orca/7.0/manual/contents/"
    "utilitiesvisualization/utilities.html"
)
PLOTS_URL = (
    "https://www.faccts.de/docs/orca/7.0/manual/contents/"
    "utilitiesvisualization/plots.html"
)

# How many intervals per side the cube grid gets. The manual's own example uses
# 80; it is the resolution of the cube, not of the picture.
DEFAULT_NGRID = 80

# The manual's example answers option 5 (output format) and gets
# "File-Format is presently: 7 (7 - 3D Gaussian cube)", so the format is already
# the cube one and the sequence does not have to set it.
CUBE_FORMAT = 7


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


def find_orca_plot(orca_path: str | None) -> tuple[str | None, list[str]]:
    """orca_plot sits beside orca itself; look there and nowhere else."""
    tried: list[str] = []
    if not orca_path:
        return None, tried
    folder = os.path.dirname(os.path.abspath(orca_path))
    names = ["orca_plot.exe", "orca_plot"] if os.name == "nt" else ["orca_plot",
                                                                    "orca_plot.exe"]
    for name in names:
        candidate = os.path.join(folder, name)
        tried.append(candidate)
        if os.path.isfile(candidate):
            return candidate, tried
    return None, tried


def cube_name(gbw: str, index: int, operator: int = 0) -> str:
    """The cube file name orca_plot writes, as the manual's example shows it.

    ``pyridine_scf.gbw`` with orbital 20 and operator 0 gives
    ``pyridine_scf.mo20a.cube``.
    """
    stem = os.path.splitext(os.path.basename(gbw))[0]
    spin = "a" if operator == 0 else "b"
    return f"{stem}.mo{index}{spin}.cube"


def plot_sequence(index: int, operator: int = 0, ngrid: int = DEFAULT_NGRID) -> str:
    """The answers to orca_plot's prompts, in the manual's own order.

    2   no of orbital to plot        -> index
    3   operator of orbital          -> 0 alpha, 1 beta
    4   number of grid intervals     -> ngrid
    8   AO (1) vs MO (0) to plot     -> 0
    11  generate the plot
    12  exit
    """
    return "\n".join(
        ["2", str(int(index)), "3", str(int(operator)), "4", str(int(ngrid)),
         "8", "0", "11", "12", ""]
    )


def plot_orbital(
    orca_plot: str,
    gbw: str,
    index: int,
    ngrid: int = DEFAULT_NGRID,
    operator: int = 0,
    timeout: float = 300.0,
    run=subprocess.run,
) -> str:
    """Run orca_plot for one orbital and return the cube file it wrote."""
    folder = os.path.dirname(os.path.abspath(gbw))
    cube = os.path.join(folder, cube_name(gbw, index, operator))
    # A cube left over from an earlier press would otherwise pass for a new one.
    if os.path.isfile(cube):
        try:
            os.remove(cube)
        except OSError:
            pass
    try:
        completed = run(
            [orca_plot, gbw, "-i"],
            input=plot_sequence(index, operator, ngrid),
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise OrbitalPlotError(
            f"orca_plot could not be started from {orca_plot}."
        ) from None
    except subprocess.TimeoutExpired:
        raise OrbitalPlotError(
            f"orca_plot was still running after {timeout:.0f} s and was stopped."
        ) from None

    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if not os.path.isfile(cube):
        tail = "\n".join(output.splitlines()[-12:])
        raise OrbitalPlotError(
            f"orca_plot finished without writing {os.path.basename(cube)}.", tail
        )
    return cube


def plot_pair(
    orca_plot: str,
    gbw: str,
    homo: Orbital,
    lumo: Orbital | None,
    ngrid: int = DEFAULT_NGRID,
    timeout: float = 300.0,
    run=subprocess.run,
) -> list[tuple[Orbital, str]]:
    """The HOMO cube, and the LUMO cube when the run has one."""
    cubes = [(homo, plot_orbital(orca_plot, gbw, homo.index, ngrid, 0, timeout, run))]
    if lumo is not None:
        cubes.append(
            (lumo, plot_orbital(orca_plot, gbw, lumo.index, ngrid, 0, timeout, run))
        )
    return cubes


MISSING_GBW = (
    "This run's .gbw is not next to its output, and the orbital data lives only "
    "in that file: ORCA writes it beside the input while the job runs, and the "
    "output text holds the energies, not the orbitals. Looked for {path}. If it "
    "was deleted, or the output was copied here on its own, run the job again "
    "(any SCF job leaves a .gbw) and press this button on that run."
)

MISSING_ORCA_PLOT = (
    "orca_plot was not found beside orca: looked for {tried}. It ships with "
    "ORCA in the same folder as orca.exe, so either that folder is not the one "
    "in Settings > Programs, or this ORCA install is incomplete."
)
