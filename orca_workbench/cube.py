"""Gaussian cube files: the grid ORCA's orca_plot writes.

A cube file holds a comment line, the number of atoms and the origin, one line
per atom, three lines giving the number of points and the step vector along each
axis, and then one value per grid point with the first axis slowest. All
coordinates and step vectors are in bohr.

Only what the renderer needs is read: the grid and the atoms. Nothing here
invents values; a file that does not parse raises CubeError with the line that
went wrong.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


class CubeError(ValueError):
    """The file is not a cube file this app can read."""


@dataclass
class Cube:
    """A volumetric grid with the atoms it belongs to."""

    origin: tuple[float, float, float]
    steps: np.ndarray          # shape (3, 3): the step vector of each axis
    counts: tuple[int, int, int]
    values: np.ndarray         # shape (nx, ny, nz), the first axis slowest
    atoms: list[tuple[int, float, float, float]]
    comment: str = ""
    # An orbital cube marks itself with a negative atom count and puts one line
    # after the atoms: how many datasets it holds and which orbital this is.
    datasets: int = 0
    orbital: int | None = None

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.values.shape

    @property
    def points(self) -> int:
        return int(self.values.size)

    def spacing(self) -> tuple[float, float, float]:
        return tuple(float(np.linalg.norm(step)) for step in self.steps)

    def position(self, i: int, j: int, k: int) -> np.ndarray:
        """The point in bohr for a grid index."""
        return (
            np.array(self.origin)
            + self.steps[0] * i
            + self.steps[1] * j
            + self.steps[2] * k
        )

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """The two opposite corners of the box, in bohr."""
        corner = np.array(self.origin)
        far = corner + self.steps[0] * (self.values.shape[0] - 1) \
            + self.steps[1] * (self.values.shape[1] - 1) \
            + self.steps[2] * (self.values.shape[2] - 1)
        low = np.minimum(corner, far)
        high = np.maximum(corner, far)
        return low, high

    def value_at(self, point: np.ndarray) -> float:
        """The field at a point in bohr, interpolated trilinearly."""
        inverse = np.linalg.inv(self.steps.T)
        index = inverse @ (np.asarray(point, dtype=float) - np.array(self.origin))
        return float(self._sample(index))

    def _sample(self, index: np.ndarray) -> float:
        shape = np.array(self.values.shape)
        clipped = np.clip(index, 0, shape - 1 - 1e-9)
        i0 = np.floor(clipped).astype(int)
        f = clipped - i0
        i1 = np.minimum(i0 + 1, shape - 1)
        c = self.values
        c00 = c[i0[0], i0[1], i0[2]] * (1 - f[0]) + c[i1[0], i0[1], i0[2]] * f[0]
        c10 = c[i0[0], i1[1], i0[2]] * (1 - f[0]) + c[i1[0], i1[1], i0[2]] * f[0]
        c01 = c[i0[0], i0[1], i1[2]] * (1 - f[0]) + c[i1[0], i0[1], i1[2]] * f[0]
        c11 = c[i0[0], i1[1], i1[2]] * (1 - f[0]) + c[i1[0], i1[1], i1[2]] * f[0]
        c0 = c00 * (1 - f[1]) + c10 * f[1]
        c1 = c01 * (1 - f[1]) + c11 * f[1]
        return float(c0 * (1 - f[2]) + c1 * f[2])


def _numbers(line: str) -> list[float]:
    try:
        return [float(value) for value in line.split()]
    except ValueError:
        return []


def _atom_from(line: str) -> tuple[int, float, float, float] | None:
    numbers = _numbers(line)
    if len(numbers) < 4:
        return None
    return (int(numbers[0]), numbers[-3], numbers[-2], numbers[-1])


def _axis_from(line: str) -> tuple[int, list[float]] | None:
    numbers = _numbers(line)
    if len(numbers) < 4:
        return None
    count = abs(int(numbers[0]))
    return count, numbers[1:4]


def read_cube(path: str) -> Cube:
    """Read a Gaussian or ORCA cube file.

    Two things differ between the writers and both are read here. ORCA puts the
    three grid-axis lines straight after the atom count and the atoms after
    them, where a Gaussian cube has the atoms first; and an orbital cube marks
    itself with a negative atom count and puts one line after the atoms naming
    the datasets and the orbital. Blank lines are not structure: a cube whose
    every line is followed by an empty one reads exactly like the same cube
    without them, and "line N" in a complaint means the Nth line with content.
    """
    with open(path, encoding="utf-8", errors="replace") as handle:
        raw = handle.read().splitlines()
    lines = [line for line in raw if line.strip()]
    if len(lines) < 6:
        raise CubeError(f"{path} is too short to be a cube file.")

    comment = lines[0].strip()
    # The header is a comment line and then the atom count with the origin, but
    # a file can carry more than one comment line: ORCA and other writers do
    # not agree on that, so the line is found rather than assumed.
    start = None
    natoms = 0
    signed_count = 0
    origin: tuple[float, ...] = ()
    for index in range(min(len(lines), 6)):
        parts = lines[index].split()
        if len(parts) < 4:
            continue
        try:
            signed_count = int(parts[0])
            values = tuple(float(value) for value in parts[1:4])
        except ValueError:
            continue
        start, natoms, origin = index, abs(signed_count), values
        break
    if start is None:
        raise CubeError(
            f"Line 2 of {path} should hold the number of atoms and the origin."
        )

    def layout(axes_first: bool):
        """(counts, steps, atoms, index of the first value line) for one order."""
        position = start + 1
        atoms: list[tuple[int, float, float, float]] = []
        counts: list[int] = []
        steps: list[list[float]] = []
        for step in range(2):
            if (step == 0) == axes_first:
                for axis in range(3):
                    if position >= len(lines):
                        return None
                    axis_values = _axis_from(lines[position])
                    if axis_values is None:
                        return None
                    counts.append(axis_values[0])
                    steps.append(axis_values[1])
                    position += 1
            else:
                for offset in range(natoms):
                    if position >= len(lines):
                        return None
                    atom = _atom_from(lines[position])
                    if atom is None:
                        return None
                    atoms.append(atom)
                    position += 1
        return counts, steps, atoms, position

    def value_start(position: int) -> int:
        """The line the grid values begin on, after an orbital cube's header."""
        if signed_count >= 0:
            return position
        return position + 1

    expected = None
    chosen = None
    for axes_first in (True, False):
        found = layout(axes_first)
        if found is None:
            continue
        counts, steps, atoms, position = found
        if min(counts) < 2:
            continue
        wanted = counts[0] * counts[1] * counts[2]
        available = sum(len(line.split()) for line in lines[value_start(position):])
        if available == wanted or expected is None:
            chosen = (axes_first, counts, steps, atoms, position, wanted)
            if available == wanted:
                break
    if chosen is None:
        raise CubeError(
            f"Line {start + 2} of {path} should hold an atom as 'Z charge x y z' "
            f"or a grid axis as 'count step-x step-y step-z'; it reads "
            f"{lines[start + 1].strip()[:60]!r}."
        )
    axes_first, counts, steps, atoms, position, expected = chosen

    datasets = 0
    orbital: int | None = None
    first_value_line = value_start(position)
    if signed_count < 0:
        if position >= len(lines):
            raise CubeError(f"{path} ends before its dataset line.")
        header = lines[position].split()
        try:
            datasets = int(header[0])
            orbital = int(header[1]) if len(header) > 1 else None
        except (IndexError, ValueError):
            raise CubeError(
                f"Line {position + 1} of {path} should hold the number of "
                f"datasets and the orbital as 'count orbital'; it reads "
                f"{lines[position].strip()[:60]!r}."
            ) from None

    # The values are whitespace-separated numbers from here to the end of the
    # file, however many the writer put on a line, and the grid's own count
    # decides where they stop. Only the first dataset is read.
    body = " ".join(lines[first_value_line:]).split()
    if len(body) < expected:
        raise CubeError(
            f"{path} should hold {expected} grid values but holds {len(body)}."
        )
    try:
        values = np.array(body[:expected], dtype=float).reshape(
            (counts[0], counts[1], counts[2])
        )
    except ValueError:
        raise CubeError(
            f"{path} holds something that is not a number where its grid values "
            "should be."
        ) from None
    return Cube(
        origin=(float(origin[0]), float(origin[1]), float(origin[2])),
        steps=np.array(steps, dtype=float),
        counts=(counts[0], counts[1], counts[2]),
        values=values,
        atoms=atoms,
        comment=comment,
        datasets=datasets,
        orbital=orbital,
    )


def synthetic_cube(function, counts: int = 40, half_width: float = 4.0,
                   comment: str = "synthetic") -> Cube:
    """A cube built from a function of (x, y, z) in bohr. Used by the tests."""
    step = 2 * half_width / (counts - 1)
    axis = np.linspace(-half_width, half_width, counts)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    values = function(x, y, z)
    return Cube(
        origin=(-half_width, -half_width, -half_width),
        steps=np.array([[step, 0.0, 0.0], [0.0, step, 0.0], [0.0, 0.0, step]]),
        counts=(counts, counts, counts),
        values=values,
        atoms=[(8, 0.0, 0.0, 0.0)],
        comment=comment,
    )


def cube_radius(cube: Cube) -> float:
    """Half the diagonal of the grid box, for framing a camera."""
    low, high = cube.bounds()
    return float(np.linalg.norm(high - low) / 2.0) or math.sqrt(3.0)
