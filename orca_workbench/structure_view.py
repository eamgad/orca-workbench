"""The structure in 3D, drawn in the window, with no other program.

Avogadro is a separate program with its own viewport, so a window can only show
a picture of what it draws, and turning the molecule means going to Avogadro's
window and asking for a new picture. This module is the other way: the atoms and
bonds are projected, lit and painted here, on the CPU, so a drag turns the
molecule straight away and nothing has to be installed for it to work.

The drawing is ball and stick. Every atom is a shaded sphere sized from its van
der Waals radius, every bond a cylinder between two atoms, split at the middle
and coloured by the atom on each side. Bonds a file states (.mol, .sdf, PDB) are
used as they are, double and triple bonds drawn as parallel sticks; a geometry
that came without bonds (.xyz, pasted coordinates, an ORCA output) has them
perceived from the distances, which is what every viewer does with a bare set of
coordinates.

The camera is a turntable: left-drag turns the molecule about the screen's own
axes, shift-drag, middle-drag or right-drag pans it, the wheel zooms, and
double-click or Reset view puts it back where it started.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .geometry import Atom

# A dark slate keeps every element readable on it, grey carbon included. The
# colour can be changed from the view itself and is remembered (settings.py).
DEFAULT_BACKGROUND = "#1b1f27"
HINT_ON_DARK = QColor(148, 156, 168)
HINT_ON_LIGHT = QColor(62, 68, 78)

DEFAULT_YAW = 0.55
DEFAULT_PITCH = 0.32

# How big the balls are, as a fraction of the element's van der Waals radius.
# A quarter keeps the sticks visible between them, which is what a ball and
# stick picture is for.
BALL_SCALE = 0.27
# Radius of a stick, in Angstrom.
BOND_RADIUS = 0.105

# Two atoms are bonded when they are closer than this many times the sum of
# their covalent radii. 1.30 is the usual tolerance: it catches every normal
# single bond and leaves a hydrogen bond (about 1.8 A for O-H...O) alone.
BOND_TOLERANCE = 1.30
MIN_BOND_LENGTH = 0.40

ZOOM_MIN = 0.20
ZOOM_MAX = 8.00
PAN_LIMIT = 4000.0


@dataclass(frozen=True)
class ElementStyle:
    """How one element is coloured and how big it is."""

    colour: tuple[int, int, int]
    covalent: float   # Angstrom, decides what is bonded to what
    vdw: float        # Angstrom, decides how big the ball is


# Jmol's colours, which is what most viewers show and what a chemist expects to
# see: oxygen red, nitrogen blue, sulphur yellow, carbon grey rather than black
# so it stays visible on a dark background.
ELEMENTS: dict[str, ElementStyle] = {
    "H": ElementStyle((255, 255, 255), 0.31, 1.20),
    "He": ElementStyle((217, 255, 255), 0.28, 1.40),
    "Li": ElementStyle((204, 128, 255), 1.28, 1.82),
    "Be": ElementStyle((194, 255, 0), 0.96, 1.53),
    "B": ElementStyle((255, 181, 181), 0.84, 1.92),
    "C": ElementStyle((144, 144, 144), 0.76, 1.70),
    "N": ElementStyle((48, 80, 248), 0.71, 1.55),
    "O": ElementStyle((255, 13, 13), 0.66, 1.52),
    "F": ElementStyle((144, 224, 80), 0.57, 1.47),
    "Ne": ElementStyle((179, 227, 245), 0.58, 1.54),
    "Na": ElementStyle((171, 92, 242), 1.66, 2.27),
    "Mg": ElementStyle((138, 255, 0), 1.41, 1.73),
    "Al": ElementStyle((191, 166, 166), 1.21, 1.84),
    "Si": ElementStyle((240, 200, 160), 1.11, 2.10),
    "P": ElementStyle((255, 128, 0), 1.07, 1.80),
    "S": ElementStyle((255, 255, 48), 1.05, 1.80),
    "Cl": ElementStyle((31, 240, 31), 1.02, 1.75),
    "Ar": ElementStyle((128, 209, 227), 1.06, 1.88),
    "K": ElementStyle((143, 64, 212), 2.03, 2.75),
    "Ca": ElementStyle((61, 255, 0), 1.76, 2.31),
    "Ti": ElementStyle((191, 194, 199), 1.60, 2.15),
    "Mn": ElementStyle((156, 122, 199), 1.39, 2.05),
    "Fe": ElementStyle((224, 102, 51), 1.32, 2.00),
    "Co": ElementStyle((240, 144, 160), 1.26, 2.00),
    "Ni": ElementStyle((80, 208, 80), 1.24, 1.63),
    "Cu": ElementStyle((200, 128, 51), 1.32, 1.40),
    "Zn": ElementStyle((125, 128, 176), 1.22, 1.39),
    "As": ElementStyle((189, 128, 227), 1.19, 1.85),
    "Se": ElementStyle((255, 161, 0), 1.20, 1.90),
    "Br": ElementStyle((166, 41, 41), 1.20, 1.85),
    "Mo": ElementStyle((84, 181, 181), 1.54, 2.10),
    "Ag": ElementStyle((192, 192, 192), 1.45, 1.72),
    "I": ElementStyle((148, 0, 148), 1.39, 1.98),
    "Au": ElementStyle((255, 209, 35), 1.36, 1.66),
    "Hg": ElementStyle((184, 184, 208), 1.32, 1.55),
    "Pb": ElementStyle((87, 89, 97), 1.46, 2.02),
}

UNKNOWN = ElementStyle((205, 125, 205), 0.80, 1.80)


def element_style(symbol: str) -> ElementStyle:
    """The style for an element symbol, with a plain default for the rest."""
    return ELEMENTS.get(symbol, UNKNOWN)


def covalent_radius(symbol: str) -> float:
    return element_style(symbol).covalent


def perceive_bonds(
    atoms: list[Atom],
    tolerance: float = BOND_TOLERANCE,
    minimum: float = MIN_BOND_LENGTH,
) -> tuple[tuple[int, int, int], ...]:
    """Bonds from the distances alone, as (first, second, order) from zero.

    A bond is a pair closer than ``tolerance`` times the sum of the two covalent
    radii, and further apart than ``minimum`` so that two atoms sitting on top
    of each other (a bad file) do not become a bond of length zero. Every bond
    found this way is a single bond: distances cannot tell a double bond from a
    single one, and guessing would be worse than saying nothing.
    """
    count = len(atoms)
    if count < 2:
        return ()
    coordinates = np.array([[atom.x, atom.y, atom.z] for atom in atoms], dtype=float)
    radii = np.array([covalent_radius(atom.symbol) for atom in atoms], dtype=float)
    limits = tolerance * (radii[:, None] + radii[None, :])
    found: list[tuple[int, int, int]] = []
    # In blocks of rows, so a 5000-atom protein does not build a 5000x5000x3
    # difference array in one go.
    for start in range(0, count, 256):
        stop = min(start + 256, count)
        difference = coordinates[start:stop, None, :] - coordinates[None, :, :]
        distance = np.sqrt(np.einsum("ijk,ijk->ij", difference, difference))
        close = (distance <= limits[start:stop]) & (distance > minimum)
        rows, columns = np.nonzero(close)
        for row, column in zip(rows.tolist(), columns.tolist()):
            first = start + row
            if column > first:
                found.append((first, column, 1))
    return tuple(found)


@dataclass
class Camera:
    """Turntable angles, a zoom and a pan, all in the widget's own units."""

    yaw: float = DEFAULT_YAW
    pitch: float = DEFAULT_PITCH
    zoom: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0

    def rotation(self) -> np.ndarray:
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        yaw = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
        pitch = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]])
        return pitch @ yaw

    def reset(self) -> None:
        self.yaw = DEFAULT_YAW
        self.pitch = DEFAULT_PITCH
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

    def fit(self) -> None:
        """Frame whatever is loaded now, at the angle it is already seen from.

        A molecule that arrives after another one was zoomed into or pushed
        aside has to come up framed, or the view looks broken and Reset is the
        only way to find it. The angle is the one thing worth keeping: it is
        the part a user sets on purpose.
        """
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0


def _mix(colour: QColor, other: QColor, amount: float) -> QColor:
    """``colour`` moved ``amount`` of the way towards ``other``."""
    return QColor(
        int(round(colour.red() + (other.red() - colour.red()) * amount)),
        int(round(colour.green() + (other.green() - colour.green()) * amount)),
        int(round(colour.blue() + (other.blue() - colour.blue()) * amount)),
    )


WHITE = QColor(255, 255, 255)
BLACK = QColor(0, 0, 0)
# The mode arrows: an amber line with a dark halo under it, so they read on a
# dark background and on a light one, and cannot be mistaken for a bond.
ARROW_COLOUR = QColor(255, 176, 32)
ARROW_HALO = QColor(24, 20, 10, 190)


def describe_geometry(count: int, bonds: int, source: str) -> str:
    """One line: how many atoms, how many bonds, and where the bonds came from."""
    atoms = f"{count} atom" if count == 1 else f"{count} atoms"
    if bonds == 0:
        sticks = "no bonds found"
    else:
        sticks = f"{bonds} bond" if bonds == 1 else f"{bonds} bonds"
        if source == "distances":
            sticks += ", from the distances"
    return f"{atoms}, {sticks}"


class StructureCanvas(QWidget):
    """The molecule itself: painted here, turned with the mouse."""

    view_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.camera = Camera()
        self.background = QColor(DEFAULT_BACKGROUND)
        self.atoms: list[Atom] = []
        self.bonds: tuple[tuple[int, int, int], ...] = ()
        self.bond_source = "none"
        # One displacement per atom, in Angstrom, drawn as an arrow from the
        # atom when a normal mode is selected. Empty means no mode is shown.
        self.arrows: list[tuple[float, float, float]] = []
        self.hint = "No geometry loaded yet."
        # The canvas is what gives way when the pane is short: it can be small,
        # and the buttons and the caption keep their own heights.
        self.setMinimumSize(180, 60)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._drag_from: QPointF | None = None
        self._drag_mode = "rotate"
        self._dragging = False
        self.last_render_ms = 0.0
        self._image = QImage()

    # -- the geometry --------------------------------------------------
    def set_geometry(self, atoms, bonds=None, perceive: bool = True,
                     refit: bool = True) -> None:
        """Show these atoms; bonds come from the file, or from the distances.

        A geometry that arrives is framed: the zoom and the pan go back to the
        fit, and only the angle the molecule is seen from is kept. Switching
        between a run's geometry and the loaded one is not a new geometry, so
        those calls pass refit=False and leave the view where the user put it.
        """
        self.atoms = list(atoms or [])
        stated = tuple(
            (int(first), int(second), int(order) if int(order) in (1, 2, 3) else 1)
            for first, second, order in (bonds or ())
            if 0 <= int(first) < len(self.atoms) and 0 <= int(second) < len(self.atoms)
            and int(first) != int(second)
        )
        if stated:
            self.bonds = stated
            self.bond_source = "file"
        elif perceive and len(self.atoms) > 1:
            self.bonds = perceive_bonds(self.atoms)
            self.bond_source = "distances"
        else:
            self.bonds = ()
            self.bond_source = "none"
        if refit:
            self.camera.fit()
        self.update()

    def clear(self) -> None:
        self.atoms = []
        self.bonds = ()
        self.bond_source = "none"
        self.update()

    @property
    def has_geometry(self) -> bool:
        return bool(self.atoms)

    def bond_count(self) -> int:
        return len(self.bonds)

    def reset_view(self) -> None:
        self.camera.reset()
        self.update()
        self.view_changed.emit()

    def set_background(self, colour) -> None:
        """The colour behind the molecule."""
        colour = QColor(colour)
        if not colour.isValid():
            return
        self.background = colour
        self.update()

    @property
    def hint_colour(self) -> QColor:
        """Grey text that can be read on whatever colour is behind it."""
        if self.background.lightness() < 128:
            return HINT_ON_DARK
        return HINT_ON_LIGHT

    # -- the camera ----------------------------------------------------
    def _frame(self) -> tuple[np.ndarray, float]:
        """What the view has to hold: the atoms, and the arrows when they show.

        An arrow as long as the molecule itself leaves the canvas if the frame
        is fitted to the atoms alone, which is what happened to the hydrogens'
        arrows in a mode that points away from the centre.
        """
        coordinates = np.array(
            [[atom.x, atom.y, atom.z] for atom in self.atoms], dtype=float
        )
        points = coordinates
        tips = self._arrow_tips()
        if tips is not None:
            points = np.vstack([coordinates, tips])
        low = points.min(axis=0)
        high = points.max(axis=0)
        centre = (low + high) / 2.0
        radius = float(np.linalg.norm(points - centre, axis=1).max())
        # A little air, so an arrow's head is not drawn on the edge of the view.
        return centre, max(radius * (1.12 if tips is not None else 1.0), 0.8)

    def _molecule_radius(self) -> float:
        """The atoms alone, so the arrows' own length does not depend on them."""
        coordinates = np.array(
            [[atom.x, atom.y, atom.z] for atom in self.atoms], dtype=float
        )
        centre = (coordinates.min(axis=0) + coordinates.max(axis=0)) / 2.0
        return max(float(np.linalg.norm(coordinates - centre, axis=1).max()), 0.8)

    def _arrow_tips(self):
        """Where the arrows end, in the molecule's own coordinates."""
        if not self.arrows or len(self.arrows) != len(self.atoms):
            return None
        lengths = [math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) for v in self.arrows]
        longest = max(lengths, default=0.0)
        if longest <= 1e-9:
            return None
        scale = (1.60 * self._molecule_radius()) / longest
        starts = np.array([[a.x, a.y, a.z] for a in self.atoms], dtype=float)
        return starts + np.array(self.arrows, dtype=float) * scale

    def set_arrows(self, displacements) -> None:
        """One displacement per atom, in Angstrom, or an empty list to clear."""
        self.arrows = [tuple(float(value) for value in vector)
                       for vector in (displacements or ())]
        self.update()

    def _project_points(self, coordinates, width: int, height: int):
        """Screen positions, depths and the scale factor of these points."""
        centre, radius = self._frame()
        rotation = self.camera.rotation()
        scale = (min(width, height) * 0.46) / max(radius, 1e-6) * self.camera.zoom
        distance = 4.0 * max(radius, 1e-6)
        coordinates = np.asarray(coordinates, dtype=float)
        local = (coordinates - centre) @ rotation.T
        depth = local[:, 2] + distance
        depth = np.maximum(depth, 1e-3)
        factor = scale * distance / depth
        screen = np.stack(
            [
                width / 2.0 + local[:, 0] * factor + self.camera.pan_x,
                height / 2.0 - local[:, 1] * factor + self.camera.pan_y,
            ],
            axis=1,
        )
        return screen, depth, factor

    def _project(self, width: int, height: int):
        """Screen positions, depths and the scale factor of every atom."""
        coordinates = np.array(
            [[atom.x, atom.y, atom.z] for atom in self.atoms], dtype=float
        )
        return self._project_points(coordinates, width, height)

    # -- painting ------------------------------------------------------
    def render_image(self, width: int, height: int, supersample: int = 1,
                     fast: bool = False) -> QImage:
        """Paint the molecule at a given size, for the widget or for saving."""
        w = max(1, int(width))
        h = max(1, int(height))
        ss = max(1, int(supersample))
        image = QImage(w * ss, h * ss, QImage.Format.Format_ARGB32)
        painter = QPainter(image)
        try:
            self._paint(painter, w * ss, h * ss, fast=fast)
        finally:
            painter.end()
        if ss > 1:
            image = image.scaled(
                w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        return image

    def _paint(self, painter: QPainter, width: int, height: int,
               fast: bool = False) -> None:
        # The colour chosen is the colour in the middle of the view; the
        # gradient is a shade above and below it, which is what stops a flat
        # fill looking like a hole in the window.
        shade = QLinearGradient(0, 0, 0, height)
        shade.setColorAt(0.0, _mix(self.background, WHITE, 0.06))
        shade.setColorAt(1.0, _mix(self.background, BLACK, 0.22))
        painter.fillRect(0, 0, width, height, shade)
        if not self.atoms:
            painter.setPen(QPen(self.hint_colour))
            # The hint is as tall as it wraps to in this canvas and is centred
            # on it, so a long one is whole instead of losing its last line.
            box_width = int(width * 0.8)
            metrics = painter.fontMetrics()
            box = metrics.boundingRect(
                QRect(0, 0, max(box_width, 40), 10000),
                Qt.TextFlag.TextWordWrap, self.hint,
            )
            hint_height = max(box.height(), metrics.height())
            painter.drawText(
                int(width * 0.1), max(0, int((height - hint_height) / 2)),
                box_width, hint_height,
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self.hint,
            )
            return

        screen, depth, factor = self._project(width, height)
        spread = float(depth.max() - depth.min())
        fade = (depth - depth.min()) / spread if spread > 1e-6 else np.zeros_like(depth)
        radii = np.array(
            [element_style(atom.symbol).vdw * BALL_SCALE * factor[i]
             for i, atom in enumerate(self.atoms)],
            dtype=float,
        )

        items: list[tuple[float, int, object]] = []
        for first, second, order in self.bonds:
            for segment in self._bond_segments(
                    screen, depth, factor, fade, first, second, order):
                items.append((segment[0], 0, segment[1:]))
        for index in range(len(self.atoms)):
            items.append((float(depth[index]), 1, index))
        # Farthest first, so nearer things paint over them. Each half of a bond
        # is placed at the depth of the atom it belongs to, and bonds sort
        # before atoms at the same depth, so a stick always goes down before the
        # ball it runs into and never lies over it. Sorting each half on its own
        # midpoint instead would put a stick in front of the far atom's ball,
        # because half a bond towards a nearer atom really is nearer than the
        # atom it starts at.
        items.sort(key=lambda item: (-item[0], item[1]))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for _, kind, payload in items:
            if kind == 0:
                # Not `width`: that name is the canvas's own size here, and the
                # arrows below are projected with it.
                start, end, colour, stick_width = payload
                self._cylinder(painter, start, end, stick_width, colour, fast)
            else:
                self._paint_atom(painter, screen, fade, radii, payload, fast)
        if self.arrows and len(self.arrows) == len(self.atoms):
            self._paint_arrows(painter, width, height, fast=fast)

    def _paint_arrows(self, painter: QPainter, width: int, height: int,
                      fast: bool = False) -> None:
        """The selected normal mode, as one arrow from each atom.

        The longest arrow is drawn a little longer than the molecule's own
        radius, so it clears the balls it starts on and still reads as the same
        length whether the molecule is large or small.
        """
        lengths = [math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) for v in self.arrows]
        longest = max(lengths, default=0.0)
        if longest <= 1e-9:
            return
        scale = (1.60 * self._molecule_radius()) / longest
        starts = np.array([[a.x, a.y, a.z] for a in self.atoms], dtype=float)
        tips = starts + np.array(self.arrows, dtype=float) * scale
        start_screen, _depth, start_factor = self._project_points(starts, width, height)
        tip_screen, _depth2, _factor2 = self._project_points(tips, width, height)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for index in range(len(self.atoms)):
            sx, sy = float(start_screen[index][0]), float(start_screen[index][1])
            tx, ty = float(tip_screen[index][0]), float(tip_screen[index][1])
            dx, dy = tx - sx, ty - sy
            length = math.hypot(dx, dy)
            if length < 1e-6:
                continue
            # Start the arrow at the ball's own edge and give it room past it:
            # an arrow drawn from the centre of a ball is mostly hidden by the
            # ball, which is what a mode on a small molecule looked like.
            ball = (element_style(self.atoms[index].symbol).vdw * BALL_SCALE
                    * float(start_factor[index]))
            ux, uy = dx / length, dy / length
            inner = ball + 3.0
            reach = max(length, inner + 26.0)
            sx, sy = float(start_screen[index][0]) + ux * inner, \
                float(start_screen[index][1]) + uy * inner
            tx, ty = float(start_screen[index][0]) + ux * reach, \
                float(start_screen[index][1]) + uy * reach
            # A dark halo under the coloured line, so the arrow reads on a dark
            # background and on a light one without changing its colour.
            for colour, width_pt in ((ARROW_HALO, 6.5), (ARROW_COLOUR, 3.0)):
                painter.setPen(QPen(colour, width_pt, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(sx, sy), QPointF(tx, ty))
            angle = math.atan2(ty - sy, tx - sx)
            reach = math.hypot(tx - sx, ty - sy)
            head = max(10.0, min(20.0, reach * 0.42))
            for turn in (math.radians(152), math.radians(-152)):
                for colour, width_pt in ((ARROW_HALO, 6.5), (ARROW_COLOUR, 3.0)):
                    painter.setPen(QPen(colour, width_pt, Qt.PenStyle.SolidLine,
                                        Qt.PenCapStyle.RoundCap))
                    painter.drawLine(
                        QPointF(tx, ty),
                        QPointF(tx + head * math.cos(angle + turn),
                                ty + head * math.sin(angle + turn)),
                    )

    def _atom_colour(self, index: int, fade: float) -> QColor:
        style = element_style(self.atoms[index].symbol)
        base = QColor(*style.colour)
        # Depth cue: the far side of the molecule is dimmed towards the
        # background, which is what makes a flat picture read as a solid one.
        dim = 0.74 + 0.26 * (1.0 - float(fade))
        # The far side of the molecule is dimmed, and what it is dimmed towards
        # depends on what is behind it: towards a dark background on dark, but
        # towards black on a light one, where fading towards the background
        # would wash the white hydrogen out of sight.
        if self.background.lightness() < 128:
            return _mix(base, self.background, 1.0 - dim)
        return _mix(base, BLACK, (1.0 - dim) * 0.85)

    def _paint_atom(self, painter, screen, fade, radii, index, fast) -> None:
        x, y = float(screen[index][0]), float(screen[index][1])
        radius = float(radii[index])
        if radius < 0.8:
            radius = 0.8
        colour = self._atom_colour(index, fade[index])
        if radius < 2.0 or fast:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            painter.drawEllipse(QPointF(x, y), radius, radius)
            return
        light = _mix(colour, WHITE, 0.80)
        dark = _mix(colour, BLACK, 0.66)
        gradient = QRadialGradient(x - radius * 0.33, y - radius * 0.35, radius * 1.18)
        gradient.setColorAt(0.0, light)
        gradient.setColorAt(0.36, colour)
        gradient.setColorAt(1.0, dark)
        painter.setPen(QPen(_mix(colour, BLACK, 0.55), 1.0))
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(x, y), radius, radius)

    def _bond_segments(self, screen, depth, factor, fade,
                       first, second, order) -> list[tuple]:
        """The sticks of one bond, each half its own segment and depth.

        A bond is split at its middle and coloured by the atom on each side, so
        it reads as two atoms sharing a pair of electrons rather than as a line
        drawn between two dots.
        """
        ax, ay = float(screen[first][0]), float(screen[first][1])
        bx, by = float(screen[second][0]), float(screen[second][1])
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 0.5:
            return []
        px, py = -dy / length, dx / length
        mean_factor = (float(factor[first]) + float(factor[second])) / 2.0
        width = max(1.4, 2.0 * BOND_RADIUS * mean_factor)
        middle_x = (ax + bx) / 2.0
        middle_y = (ay + by) / 2.0
        mean_fade = (float(fade[first]) + float(fade[second])) / 2.0
        colour_first = self._atom_colour(first, mean_fade)
        colour_second = self._atom_colour(second, mean_fade)
        if order == 2:
            width *= 0.58
            offsets = (-0.5 * width * 1.45, 0.5 * width * 1.45)
        elif order >= 3:
            width *= 0.52
            offsets = (-width * 1.45, 0.0, width * 1.45)
        else:
            offsets = (0.0,)
        segments: list[tuple] = []
        for offset in offsets:
            ox, oy = px * offset, py * offset
            start = QPointF(ax + ox, ay + oy)
            middle = QPointF(middle_x + ox, middle_y + oy)
            end = QPointF(bx + ox, by + oy)
            segments.append((float(depth[first]), start, middle,
                             colour_first, width))
            segments.append((float(depth[second]), middle, end,
                             colour_second, width))
        return segments

    def _cylinder(self, painter, start: QPointF, end: QPointF, width: float,
                  colour: QColor, fast: bool) -> None:
        """One stick: a dark edge, the colour, and a highlight along the top.

        Three strokes rather than a gradient because a pen is a rectangle, and
        a lit cylinder is the thing that stops a bond looking like a drawn line.
        """
        dark = _mix(colour, BLACK, 0.50)
        painter.setPen(QPen(dark, width, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(start, end)
        painter.setPen(QPen(colour, width * 0.74, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(start, end)
        if fast or width < 2.6:
            return
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        # The light comes from the upper left, so the highlight sits on the
        # side of the stick that faces it.
        nx, ny = -dy / length, dx / length
        if nx * -0.7 + ny * -0.7 < 0:
            nx, ny = -nx, -ny
        shift = width * 0.20
        light = _mix(colour, WHITE, 0.34)
        painter.setPen(QPen(light, width * 0.26, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(
            QPointF(start.x() + nx * shift, start.y() + ny * shift),
            QPointF(end.x() + nx * shift, end.y() + ny * shift),
        )

    def showEvent(self, event) -> None:  # noqa: N802 - Qt's name
        # The fit is worked out at paint time from the size the canvas has
        # then, so a geometry loaded while the pane was behind the Avogadro
        # page is framed when the page comes up rather than at the old size.
        super().showEvent(event)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt's name
        import time

        started = time.monotonic()
        image = self.render_image(self.width(), self.height(), fast=self._dragging)
        self.last_render_ms = (time.monotonic() - started) * 1000.0
        self._image = image
        painter = QPainter(self)
        painter.drawImage(0, 0, image)
        painter.end()

    # -- interaction ---------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._drag_from = event.position()
        modifiers = event.modifiers()
        pans = (
            event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton)
            or bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        )
        self._drag_mode = "pan" if pans else "rotate"
        self._dragging = True
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self._drag_from is None:
            return
        point = event.position()
        dx = point.x() - self._drag_from.x()
        dy = point.y() - self._drag_from.y()
        self._drag_from = point
        if self._drag_mode == "pan":
            self.camera.pan_x = max(-PAN_LIMIT, min(PAN_LIMIT, self.camera.pan_x + dx))
            self.camera.pan_y = max(-PAN_LIMIT, min(PAN_LIMIT, self.camera.pan_y + dy))
        else:
            self.camera.yaw += dx * 0.01
            self.camera.pitch = max(-1.55, min(1.55, self.camera.pitch + dy * 0.01))
        self.view_changed.emit()
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._drag_from = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.reset_view()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt's name
        steps = event.angleDelta().y() / 120.0
        if not steps:
            return
        self.camera.zoom = max(
            ZOOM_MIN, min(ZOOM_MAX, self.camera.zoom * (1.12 ** steps))
        )
        self.view_changed.emit()
        self.update()


class StructureWindow(QDialog):
    """The structure on its own, in a window that can be as big as the screen.

    The tab in the main window is for seeing what is loaded while working on the
    job; this is for looking at the molecule. It shares the tab's camera, so the
    angle it opens at is the angle the tab is showing.
    """

    background_changed = Signal(object)

    def __init__(self, atoms=None, bonds=None, label: str = "",
                 background=None, parent=None) -> None:
        super().__init__(parent)
        self.label = label
        self.setWindowTitle("3D structure")
        self.resize(900, 700)

        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.heading = QLabel("3D structure")
        self.heading.setObjectName("analysisHeading")
        controls.addWidget(self.heading, 1)
        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset_view)
        controls.addWidget(self.reset_button)
        self.background_button = QPushButton("Background…")
        self.background_button.setToolTip(
            "The colour behind the molecule. It is remembered, and the main "
            "window's view changes with it."
        )
        self.background_button.clicked.connect(self.choose_background)
        controls.addWidget(self.background_button)
        self.save_button = QPushButton("Save PNG...")
        self.save_button.setToolTip(
            "Write the view as it is on screen, at twice its size."
        )
        self.save_button.clicked.connect(self.save_png)
        controls.addWidget(self.save_button)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        controls.addWidget(close_button)
        layout.addLayout(controls)

        self.canvas = StructureCanvas()
        self.canvas.setMinimumSize(420, 360)
        if background is not None:
            self.canvas.set_background(background)
        layout.addWidget(self.canvas, 1)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setObjectName("summaryNote")
        layout.addWidget(self.status)

        if atoms:
            self.set_geometry(atoms, bonds, label)
        else:
            self._update_text()

    # -- what is on screen ---------------------------------------------
    def set_geometry(self, atoms, bonds=None, label: str | None = None) -> None:
        if label is not None:
            self.label = label
        # It shares the pane's camera, so a refit here would move the pane too.
        self.canvas.set_geometry(atoms, bonds, refit=False)
        self._update_text()

    def set_label(self, label: str) -> None:
        self.label = label
        self._update_text()

    def _update_text(self) -> None:
        described = describe_geometry(
            len(self.canvas.atoms), self.canvas.bond_count(), self.canvas.bond_source
        )
        title = f"3D structure - {self.label}" if self.label else "3D structure"
        self.setWindowTitle(title)
        self.heading.setText(f"{self.label or '3D structure'} - {described}"
                             if self.label else f"3D structure - {described}")
        self.status.setText(
            "Drag to turn the molecule, wheel to zoom, shift-drag or middle-drag "
            "to move it, double-click or Reset view to put it back."
        )

    def reset_view(self) -> None:
        self.canvas.reset_view()

    # -- the background ------------------------------------------------
    def set_background(self, colour) -> None:
        self.canvas.set_background(colour)

    def choose_background(self) -> None:
        colour = QColorDialog.getColor(
            self.canvas.background, self, "The colour behind the molecule"
        )
        if not colour.isValid():
            return
        self.canvas.set_background(colour)
        self.background_changed.emit(colour)

    # -- saving --------------------------------------------------------
    def compose_image(self, supersample: int = 2) -> QImage:
        return self.canvas.render_image(
            max(640, self.canvas.width()), max(480, self.canvas.height()),
            supersample=supersample,
        )

    def save_png(self) -> None:
        if not self.canvas.has_geometry:
            return
        stem = os.path.splitext(self.label)[0] if self.label else "structure"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the 3D structure", f"{stem or 'structure'}.png",
            "PNG image (*.png)",
        )
        if path:
            self.save_png_to(path)

    def save_png_to(self, path: str) -> bool:
        return self.compose_image().save(path, "PNG")


class StructurePane(QWidget):
    """The 3D structure tab: the canvas, its buttons and what it is showing."""

    def __init__(self, settings=None, parent=None) -> None:
        super().__init__(parent)
        # Tall enough for the two button rows, a small canvas and the caption
        # under it; below that the layout runs out of room and the caption is
        # drawn over the molecule.
        self.setMinimumHeight(140)
        self.settings = settings
        self.loaded: tuple[list[Atom], tuple, str] | None = None
        self.run_geometry: tuple[list[Atom], str] | None = None
        self.showing = "loaded"
        self.big_window: StructureWindow | None = None
        # What the arrows are, and the one sentence shown when they cannot be
        # drawn. Both are part of the caption under the molecule.
        self.mode_caption = ""
        self.mode_problem = ""

        layout = QVBoxLayout(self)
        # A little air above the buttons: they used to sit against the tab row.
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Two rows, so the strip still fits when the column is dragged to its
        # minimum width: the source switch has a line of its own, and the three
        # view buttons share the next one.
        source_row = QHBoxLayout()
        source_row.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.source_button = QPushButton("Run's geometry")
        self.source_button.setToolTip(
            "Switch between the geometry ORCA reported in the finished run's "
            "output and the one that was loaded: the run's is the geometry an "
            "optimisation moved to."
        )
        self.source_button.clicked.connect(self.toggle_source)
        self.source_button.hide()
        self.reset_button = QPushButton("Reset")
        self.reset_button.setToolTip(
            "Put the molecule back at the starting angle and size. Double-click "
            "the view does the same."
        )
        self.reset_button.clicked.connect(self.reset_view)
        self.open_button = QPushButton("Larger…")
        self.open_button.setToolTip(
            "The same molecule in its own window, as big as you like, with a "
            "PNG to save. Both views turn together."
        )
        self.open_button.clicked.connect(self.open_window)
        self.background_button = QPushButton("Background…")
        self.background_button.setToolTip(
            "The colour behind the molecule. It is remembered between sessions."
        )
        self.background_button.clicked.connect(self.choose_background)
        source_row.addWidget(self.source_button)
        source_row.addStretch(1)
        layout.addLayout(source_row)
        row.addStretch(1)
        row.addWidget(self.background_button)
        row.addWidget(self.open_button)
        row.addWidget(self.reset_button)
        layout.addLayout(row)

        self.canvas = StructureCanvas()
        self.canvas.set_background(self.saved_background())
        layout.addWidget(self.canvas, 1)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setObjectName("paneStatus")
        self.status.setProperty("tone", "idle")
        layout.addWidget(self.status)
        self._update_status()

    # -- what is on screen ---------------------------------------------
    def set_geometry(self, atoms, bonds=None, label: str = "") -> None:
        """The geometry the window has loaded: a file, a paste, an output."""
        atoms = list(atoms or [])
        if not atoms:
            self.clear()
            return
        self.loaded = (atoms, tuple(bonds or ()), label)
        self.run_geometry = None
        self.run_problem = ""
        self.clear_mode()
        self.showing = "loaded"
        self.canvas.set_geometry(atoms, bonds)
        self._update_status()

    def set_run_geometry(self, atoms, label: str = "") -> None:
        """The final geometry a finished run reported, shown until told not to."""
        atoms = list(atoms or [])
        if not atoms:
            return
        self.run_problem = ""
        self.clear_mode()
        self.run_geometry = (atoms, label)
        self.showing = "run"
        self.canvas.set_geometry(atoms, None)
        self._update_status()

    def show_mode(self, displacements, caption: str) -> None:
        """Draw one normal mode's displacements on the atoms, with its caption."""
        self.mode_problem = ""
        self.mode_caption = caption
        self.canvas.set_arrows(displacements)
        self._update_status()

    def clear_mode(self) -> None:
        """No arrows: the geometry is being shown on its own again."""
        self.mode_caption = ""
        self.mode_problem = ""
        self.canvas.set_arrows([])
        self._update_status()

    def set_mode_problem(self, text: str) -> None:
        """The mode cannot be drawn: one sentence, and nothing drawn."""
        self.mode_caption = ""
        self.mode_problem = text
        self.canvas.set_arrows([])
        self._update_status()

    def set_run_problem(self, text: str) -> None:
        """The run printed no final geometry this window can trust: say why.

        Nothing partial is drawn: the pane keeps the geometry that was loaded,
        and the caption carries the reason instead of a molecule that is not
        the one the run used.
        """
        self.run_problem = text
        self.run_geometry = None
        if self.loaded is not None:
            atoms, bonds, _label = self.loaded
            self.showing = "loaded"
            self.canvas.set_geometry(atoms, bonds, refit=False)
        self._update_status()

    def show_loaded(self) -> None:
        if self.loaded is None:
            return
        atoms, bonds, _label = self.loaded
        self.showing = "loaded"
        self.canvas.set_geometry(atoms, bonds, refit=False)
        self._update_status()

    def show_run(self) -> None:
        if self.run_geometry is None:
            return
        atoms, _label = self.run_geometry
        self.showing = "run"
        self.canvas.set_geometry(atoms, None, refit=False)
        self._update_status()

    def toggle_source(self) -> None:
        if self.showing == "run":
            self.show_loaded()
        else:
            self.show_run()

    def clear(self) -> None:
        self.loaded = None
        self.run_geometry = None
        self.run_problem = ""
        self.clear_mode()
        self.showing = "loaded"
        self.canvas.clear()
        self._update_status()

    def reset_view(self) -> None:
        self.canvas.reset_view()

    # -- the background ------------------------------------------------
    def saved_background(self) -> QColor:
        """The colour this window was left with, or the default."""
        name = ""
        if self.settings is not None:
            try:
                name = self.settings.structure_background()
            except AttributeError:
                name = ""
        colour = QColor(name) if name else QColor()
        return colour if colour.isValid() else QColor(DEFAULT_BACKGROUND)

    def set_background(self, colour, remember: bool = True) -> None:
        colour = QColor(colour)
        if not colour.isValid():
            return
        self.canvas.set_background(colour)
        if self.big_window is not None:
            self.big_window.set_background(colour)
        if remember and self.settings is not None:
            self.settings.set_structure_background(colour.name())

    def choose_background(self) -> None:
        colour = QColorDialog.getColor(
            self.canvas.background, self, "The colour behind the molecule"
        )
        if colour.isValid():
            self.set_background(colour)

    def _background_from_window(self, colour) -> None:
        self.set_background(colour)

    # -- the window of its own -----------------------------------------
    def open_window(self) -> StructureWindow:
        """The same molecule in its own window, sharing this tab's view."""
        if self.big_window is None:
            self.big_window = StructureWindow(
                background=self.canvas.background, parent=self.window()
            )
            self.big_window.canvas.camera = self.canvas.camera
            self.big_window.canvas.view_changed.connect(self.canvas.update)
            self.canvas.view_changed.connect(self.big_window.canvas.update)
            self.big_window.background_changed.connect(self._background_from_window)
        self._sync_window()
        self.big_window.show()
        self.big_window.raise_()
        self.big_window.activateWindow()
        return self.big_window

    def _sync_window(self) -> None:
        if self.big_window is None:
            return
        bonds = self.canvas.bonds if self.canvas.bond_source == "file" else None
        self.big_window.set_geometry(list(self.canvas.atoms), bonds, self._label())
        self.big_window.set_background(self.canvas.background)
        self.big_window.canvas.update()

    def _label(self) -> str:
        if self.showing == "run" and self.run_geometry is not None:
            atoms, label = self.run_geometry
            return f"final geometry from {label}" if label else "final geometry"
        if self.loaded is not None:
            return self.loaded[2]
        return ""

    # -- words ---------------------------------------------------------
    def status_text(self) -> str:
        return self.status.text()

    def atom_count(self) -> int:
        return len(self.canvas.atoms)

    def _update_status(self) -> None:
        bonds = self.canvas.bond_count()
        if getattr(self, "run_problem", ""):
            text = self.run_problem
            if self.loaded is not None:
                text += (" The table and the view still hold the geometry you "
                         "loaded.")
            self.status.setText(text)
            self.status.setToolTip(text)
            self.status.setProperty("tone", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return
        if self.showing == "run" and self.run_geometry is not None:
            atoms, label = self.run_geometry
            where = f" in {label}" if label else ""
            text = (
                f"Final geometry from the run's output{where} - "
                f"{describe_geometry(len(atoms), bonds, self.canvas.bond_source)}."
            )
        elif self.loaded is not None:
            atoms, _bonds, label = self.loaded
            where = f"{label} - " if label else ""
            text = (f"{where}"
                    f"{describe_geometry(len(atoms), bonds, self.canvas.bond_source)}.")
        else:
            text = (
                "No geometry loaded yet. Open a geometry, paste one, or run a "
                "job, and it appears here."
            )
        if self.mode_caption:
            text = f"{text} {self.mode_caption}"
        if self.mode_problem:
            text = f"{text} {self.mode_problem}"
        self.status.setText(text)
        self.status.setToolTip(text)
        tone = "error" if self.mode_problem else (
            "ok" if self.canvas.has_geometry else "idle")
        self.status.setProperty("tone", tone)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

        both = self.loaded is not None and self.run_geometry is not None
        self.source_button.setVisible(both)
        if both:
            self.source_button.setText(
                "Loaded geometry" if self.showing == "run"
                else "Run's geometry"
            )
        self._sync_window()
