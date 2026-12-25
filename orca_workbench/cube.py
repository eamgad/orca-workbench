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


def read_cube(path: str) -> Cube:
    """Read a Gaussian cube file.

    Blank lines are not structure: a cube whose every line is followed by an
    empty one - what a doubled line ending produces - reads exactly like the
    same cube without them, and "line N" in a complaint means the Nth line
    that carries something.
    """
    with open(path, encoding="utf-8", errors="replace") as handle:
        raw = handle.read().splitlines()
    lines = [line for line in raw if line.strip()]
    if len(lines) < 6:
        raise CubeError(f"{path} is too short to be a cube file.")

    comment = lines[0].strip()
    # The header is a comment line and then the atom count with the origin, but
    # a file can carry more than one comment line: ORCA and other writers do
    # not agree on that, so the line is found rather than assumed. A cube that
    # reads this way is simply read; nothing is reported about its header.
    start = None
    natoms = 0
    origin: tuple[float, ...] = ()
    for index in range(min(len(lines), 6)):
        parts = lines[index].split()
        if len(parts) < 4:
            continue
        try:
            count = abs(int(parts[0]))
            values = tuple(float(value) for value in parts[1:4])
        except ValueError:
            continue
        start, natoms, origin = index, count, values
        break
    if start is None:
        raise CubeError(
            f"Line 2 of {path} should hold the number of atoms and the origin."
        )
    if len(origin) != 3:
        raise CubeError(f"Line 2 of {path} does not hold three origin values.")

    atoms: list[tuple[int, float, float, float]] = []
    for offset in range(natoms):
        position = start + 1 + offset
        if position >= len(lines):
            raise CubeError(f"{path} says {natoms} atoms but stops at {offset}.")
        parts = lines[position].split()
        try:
            # ORCA writes an atom line as "Z charge x y z"; Gaussian writes
            # "Z x y z". The coordinates are the last three columns either way.
            numbers = [float(value) for value in parts]
            if len(numbers) < 4:
                raise ValueError
            atoms.append((int(numbers[0]), numbers[-3], numbers[-2], numbers[-1]))
        except (IndexError, ValueError):
            raise CubeError(
                f"Line {position + 1} of {path} should hold an atom as "
                f"'Z x y z'; it reads {lines[position].strip()[:60]!r}."
            ) from None

    counts: list[int] = []
    steps: list[list[float]] = []
    for axis in range(3):
        position = start + 1 + natoms + axis
        parts = lines[position].split()
        try:
            counts.append(abs(int(parts[0])))
            steps.append([float(value) for value in parts[1:4]])
        except (IndexError, ValueError):
            raise CubeError(
                f"Line {position + 1} of {path} should hold a grid axis as "
                f"'count step-x step-y step-z'; it reads "
                f"{lines[position].strip()[:60]!r}."
            ) from None
    if min(counts) < 2:
        raise CubeError(f"{path} has a grid with fewer than two points on an axis.")

    body = " ".join(lines[start + 1 + natoms + 3:]).split()
    expected = counts[0] * counts[1] * counts[2]
    if len(body) < expected:
        raise CubeError(
            f"{path} should hold {expected} grid values but holds {len(body)}."
        )
    values = np.array(body[:expected], dtype=float).reshape(
        (counts[0], counts[1], counts[2])
    )
    return Cube(
        origin=(float(origin[0]), float(origin[1]), float(origin[2])),
        steps=np.array(steps, dtype=float),
        counts=(counts[0], counts[1], counts[2]),
        values=values,
        atoms=atoms,
        comment=comment,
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
