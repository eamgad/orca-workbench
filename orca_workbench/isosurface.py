"""The isosurface: one surface per sign of the field, ready to draw.

Surface nets is used rather than marching cubes because it gives one vertex per
cell, so the surface is small and smooth, and it is short enough to read: a cell
that straddles the level gets a vertex at the average of its edge crossings, and
every grid edge that crosses the level joins the four cells around it into a
quad.

The field comes from an ORCA cube; nothing here invents a surface, and a level
the field never reaches gives an empty surface rather than an error.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# The twelve edges of a cell, as pairs of corner indices. Corners are numbered
# so that bit 0 is x, bit 1 is y and bit 2 is z.
_CORNERS = np.array(
    [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0],
     [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]], dtype=np.int32
)
_EDGES = [(0, 1), (2, 3), (4, 5), (6, 7),
          (0, 2), (1, 3), (4, 6), (5, 7),
          (0, 4), (1, 5), (2, 6), (3, 7)]


@dataclass
class Surface:
    """A triangle mesh in the cube's own coordinates (bohr)."""

    vertices: np.ndarray      # (V, 3) positions
    normals: np.ndarray       # (V, 3) unit normals
    faces: np.ndarray         # (F, 3) vertex indices, counter-clockwise
    sign: float = 1.0         # +1 for the positive lobe, -1 for the negative

    @property
    def empty(self) -> bool:
        return self.faces.size == 0

    def bounds(self):
        if self.vertices.size == 0:
            return np.zeros(3), np.zeros(3)
        return self.vertices.min(axis=0), self.vertices.max(axis=0)


def surface_nets(cube, level: float, sign: float = 1.0, stride: int = 1) -> Surface:
    """Extract the surface where ``sign * value == level``.

    ``stride`` above one samples every second (or third) grid point, which is
    how the quick version used while dragging is made: fewer cells, same shape.
    """
    values = cube.values[::stride, ::stride, ::stride] * sign
    if values.size == 0:
        return Surface(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int), sign)

    field = values - level
    low = field < 0.0
    high = ~low
    shape = np.array(field.shape)

    # Cells that straddle the level: any corner below and any corner above.
    below = np.zeros(tuple(shape - 1), dtype=bool)
    above = np.zeros(tuple(shape - 1), dtype=bool)
    for corner in _CORNERS:
        block = low[corner[0]:shape[0] - 1 + corner[0],
                    corner[1]:shape[1] - 1 + corner[1],
                    corner[2]:shape[2] - 1 + corner[2]]
        below |= block
        above |= ~block
    active = below & above
    cells = np.argwhere(active)
    if cells.size == 0:
        return Surface(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int), sign)

    # One vertex per active cell, at the mean of its edge crossings.
    corner_values = np.stack(
        [field[cells[:, 0] + c[0], cells[:, 1] + c[1], cells[:, 2] + c[2]]
         for c in _CORNERS], axis=1
    )
    total = np.zeros((cells.shape[0], 3), dtype=float)
    count = np.zeros(cells.shape[0], dtype=float)
    for a, b in _EDGES:
        va, vb = corner_values[:, a], corner_values[:, b]
        crossing = (va < 0.0) != (vb < 0.0)
        denominator = np.where(crossing, va - vb, 1.0)
        t = np.where(crossing, va / denominator, 0.0)
        point = _CORNERS[a][None, :] + t[:, None] * (_CORNERS[b] - _CORNERS[a])[None, :]
        total += np.where(crossing[:, None], point, 0.0)
        count += crossing
    local = total / np.maximum(count, 1.0)[:, None]

    # Back to bohr.
    index = cells + local
    step = cube.steps * stride
    origin = np.asarray(cube.origin, dtype=float)
    vertices = origin + index @ step

    lookup = -np.ones(tuple(shape - 1), dtype=np.int64)
    lookup[cells[:, 0], cells[:, 1], cells[:, 2]] = np.arange(cells.shape[0])

    quads: list[np.ndarray] = []
    for axis in range(3):
        first = [slice(None)] * 3
        second = [slice(None)] * 3
        first[axis] = slice(0, shape[axis] - 1)
        second[axis] = slice(1, shape[axis])
        crossing = (field[tuple(first)] < 0.0) != (field[tuple(second)] < 0.0)
        edges = np.argwhere(crossing)
        if edges.size == 0:
            continue
        others = [d for d in range(3) if d != axis]
        quad = np.zeros((edges.shape[0], 4), dtype=np.int64)
        keep = np.ones(edges.shape[0], dtype=bool)
        # Round the edge, not across it: a "Z" order would make the two
        # triangles cross and leave holes between neighbouring quads.
        for position, (d1, d2) in enumerate([(-1, -1), (0, -1), (0, 0), (-1, 0)]):
            neighbour = edges.copy()
            neighbour[:, others[0]] += d1
            neighbour[:, others[1]] += d2
            inside = np.all((neighbour >= 0) & (neighbour < shape - 1), axis=1)
            keep &= inside
            clipped = np.clip(neighbour, 0, shape - 2)
            index_at = lookup[clipped[:, 0], clipped[:, 1], clipped[:, 2]]
            keep &= index_at >= 0
            quad[:, position] = np.where(index_at >= 0, index_at, 0)
        quads.append(quad[keep])

    if not quads:
        return Surface(vertices, _vertex_normals(cube, vertices, sign),
                       np.zeros((0, 3), int), sign)
    quad = np.concatenate(quads, axis=0)
    faces = np.concatenate([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]], axis=0)
    faces = _orient(faces, vertices)
    return Surface(vertices, _vertex_normals(cube, vertices, sign), faces, sign)


def _vertex_normals(cube, vertices: np.ndarray, sign: float) -> np.ndarray:
    """Normals from the field's gradient, so shading is smooth."""
    if vertices.size == 0:
        return np.zeros((0, 3))
    spacing = np.array(cube.spacing())
    gradient = np.stack(np.gradient(cube.values * sign), axis=-1)
    # gradient at a vertex, trilinear from the grid
    origin = np.asarray(cube.origin, dtype=float)
    index = (vertices - origin) @ np.linalg.inv(cube.steps)
    shape = np.array(cube.values.shape)
    clipped = np.clip(index, 0, shape - 1 - 1e-9)
    i0 = np.floor(clipped).astype(int)
    f = clipped - i0
    i1 = np.minimum(i0 + 1, shape - 1)
    fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
    weights = [
        (1 - fx) * (1 - fy) * (1 - fz),
        fx * (1 - fy) * (1 - fz),
        (1 - fx) * fy * (1 - fz),
        fx * fy * (1 - fz),
        (1 - fx) * (1 - fy) * fz,
        fx * (1 - fy) * fz,
        (1 - fx) * fy * fz,
        fx * fy * fz,
    ]
    places = [
        (i0[:, 0], i0[:, 1], i0[:, 2]),
        (i1[:, 0], i0[:, 1], i0[:, 2]),
        (i0[:, 0], i1[:, 1], i0[:, 2]),
        (i1[:, 0], i1[:, 1], i0[:, 2]),
        (i0[:, 0], i0[:, 1], i1[:, 2]),
        (i1[:, 0], i0[:, 1], i1[:, 2]),
        (i0[:, 0], i1[:, 1], i1[:, 2]),
        (i1[:, 0], i1[:, 1], i1[:, 2]),
    ]
    out = np.zeros_like(vertices)
    for weight, place in zip(weights, places):
        out += weight[:, None] * gradient[place[0], place[1], place[2]]
    # The gradient points towards increasing field, i.e. out of the negative
    # lobe; flip it for the positive one so both normals face outwards.
    out *= -1.0 if sign > 0 else 1.0
    length = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.maximum(length, 1e-12)


def _orient(faces: np.ndarray, vertices: np.ndarray) -> np.ndarray:
    """Make each triangle face away from the surface's centre."""
    if faces.size == 0:
        return faces
    centre = vertices.mean(axis=0)
    a, b, c = vertices[faces[:, 0]], vertices[faces[:, 1]], vertices[faces[:, 2]]
    normal = np.cross(b - a, c - a)
    outward = (a + b + c) / 3.0 - centre
    flip = np.einsum("ij,ij->i", normal, outward) < 0
    faces = faces.copy()
    faces[flip] = faces[flip][:, [0, 2, 1]]
    return faces
