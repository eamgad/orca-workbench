"""Drawing an orbital's isosurface in the window, with no other program.

The cube ORCA's orca_plot writes holds a regular grid of values; the surface
where the field reaches the isovalue is extracted once (isosurface.py) and then
drawn here as shaded triangles with a depth sort. Everything is CPU and Qt
painting, so it cannot fail the way an OpenGL context can.

The camera is the same object for both panels: the window keeps one, so the HOMO
and the LUMO can never end up at different angles.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from . import cube as cube_module
from . import isosurface

POSITIVE = QColor(64, 112, 224)
NEGATIVE = QColor(214, 78, 62)
LIGHT = np.array([0.45, 0.55, 0.70])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


@dataclass
class Camera:
    """Turntable angles plus a zoom, shared by both panels."""

    yaw: float = 0.55
    pitch: float = 0.32
    roll: float = 0.0
    zoom: float = 1.0

    def copy(self) -> "Camera":
        return Camera(self.yaw, self.pitch, self.roll, self.zoom)

    def rotation(self) -> np.ndarray:
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        cr, sr = math.cos(self.roll), math.sin(self.roll)
        yaw = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        pitch = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        roll = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
        return roll @ pitch @ yaw


class OrbitalCanvas(QWidget):
    """One panel: an isosurface and the atoms, drawn from any angle."""

    view_changed = Signal()

    def __init__(self, camera: Camera | None = None, parent=None) -> None:
        super().__init__(parent)
        self.camera = camera or Camera()
        self.cube = None
        self.surfaces: dict[float, list[isosurface.Surface]] = {}
        self.isovalue = 0.03
        self.centre = np.zeros(3)
        self.radius = 4.0
        self.atoms: list[tuple[int, np.ndarray]] = []
        self.setMinimumSize(240, 220)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._drag_from: QPoint | None = None
        self._drag_mode = "rotate"
        self._image = QImage()
        self.last_render_ms = 0.0

    # -- data ----------------------------------------------------------
    def set_cube(self, cube, isovalue: float) -> None:
        self.cube = cube
        self.centre = (np.array(cube.bounds()[0]) + np.array(cube.bounds()[1])) / 2.0
        self.radius = cube_module.cube_radius(cube)
        self.atoms = [(z, np.array([x, y, zz])) for z, x, y, zz in cube.atoms]
        self.set_isovalue(isovalue)

    def set_isovalue(self, isovalue: float) -> None:
        self.isovalue = float(isovalue)
        if self.cube is None:
            return
        self.surfaces = {}
        for stride in (1, 2):
            surface_list = []
            for sign in (1.0, -1.0):
                surface = isosurface.surface_nets(
                    self.cube, self.isovalue, sign=sign, stride=stride
                )
                if not surface.empty:
                    surface_list.append(surface)
            self.surfaces[stride] = surface_list
        self.update()

    @property
    def has_surface(self) -> bool:
        return bool(self.surfaces.get(1))

    # -- camera --------------------------------------------------------
    def set_camera(self, camera: Camera) -> None:
        self.camera = camera
        self.update()

    def reset_view(self) -> None:
        self.camera.yaw = 0.55
        self.camera.pitch = 0.32
        self.camera.roll = 0.0
        self.camera.zoom = 1.0
        self.update()
        self.view_changed.emit()

    # -- drawing -------------------------------------------------------
    def render_image(self, width: int, height: int, stride: int = 1,
                     supersample: int = 1) -> QImage:
        """Paint the panel at a given size; used for the widget and for saving."""
        w, h = max(1, int(width)), max(1, int(height))
        image = QImage(w * supersample, h * supersample, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        try:
            self._paint(painter, w * supersample, h * supersample, stride)
        finally:
            painter.end()
        if supersample > 1:
            image = image.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        return image

    def _paint(self, painter: QPainter, width: int, height: int, stride: int) -> None:
        surfaces = self.surfaces.get(stride) or self.surfaces.get(1) or []
        if not surfaces:
            painter.setPen(QPen(QColor(90, 90, 90)))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "No surface at this isovalue.")
            return
        rotation = self.camera.rotation()
        # Frame the surface itself, not the whole cube box: an orbital usually
        # fills a small part of the grid, and framing the box would leave it a
        # dot in the middle.
        centre, radius = self._framing(surfaces)
        scale = (min(width, height) * 0.42) / max(radius, 1e-6) * self.camera.zoom
        distance = 4.0 * max(radius, 1e-6)

        def project(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            local = (points - centre) @ rotation.T
            depth = local[:, 2] + distance
            depth = np.maximum(depth, 1e-3)
            factor = scale * distance / depth
            sx = width / 2.0 + local[:, 0] * factor
            sy = height / 2.0 - local[:, 1] * factor
            return np.stack([sx, sy], axis=1), depth

        screens: list[np.ndarray] = []
        faces_all: list[np.ndarray] = []
        depth_all: list[np.ndarray] = []
        colour_all: list[np.ndarray] = []
        offset = 0
        for surface in surfaces:
            if surface.faces.size == 0:
                continue
            screen, depth = project(surface.vertices)
            screens.append(screen)
            faces = surface.faces + offset
            offset += len(surface.vertices)
            face_depth = depth[surface.faces].mean(axis=1)
            normals = surface.normals[surface.faces].mean(axis=1)
            length = np.linalg.norm(normals, axis=1, keepdims=True)
            normals = normals / np.maximum(length, 1e-12)
            lambert = np.abs(normals @ LIGHT)
            # A little specular keeps the surface from looking like flat paint.
            view = np.array([0.0, 0.0, -1.0])
            halfway = LIGHT + view
            halfway = halfway / np.linalg.norm(halfway)
            specular = np.clip(np.abs(normals @ halfway), 0, 1) ** 16
            shade = 0.28 + 0.62 * lambert + 0.35 * specular
            base = np.array(POSITIVE.getRgb()[:3] if surface.sign > 0
                            else NEGATIVE.getRgb()[:3], dtype=float)
            colour = np.clip(base[None, :] * shade[:, None], 0, 255).astype(np.uint8)
            faces_all.append(faces)
            depth_all.append(face_depth)
            colour_all.append(colour)

        if not faces_all:
            return
        screen = np.concatenate(screens)
        faces = np.concatenate(faces_all)
        face_depth = np.concatenate(depth_all)
        colour = np.concatenate(colour_all)

        order = np.argsort(-face_depth)
        faces = faces[order]
        colour = colour[order]

        self._paint_atoms(painter, width, height, project)
        # Antialiasing is off while the triangles go down: antialiased edges
        # between adjacent triangles leave a lattice of pale seams. Sharp edges
        # plus supersampling give a clean surface instead.
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for triangle, rgb in zip(faces, colour):
            polygon = QPolygonF([
                QPointF_(screen[triangle[0]]), QPointF_(screen[triangle[1]]),
                QPointF_(screen[triangle[2]]),
            ])
            paint = QColor(int(rgb[0]), int(rgb[1]), int(rgb[2]))
            # A pen of the same colour closes the hairline seams that antialiased
            # adjacent triangles otherwise leave between them.
            painter.setPen(QPen(paint, 1))
            painter.setBrush(paint)
            painter.drawPolygon(polygon)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        self._paint_atoms_done = True

    def _framing(self, surfaces) -> tuple[np.ndarray, float]:
        lows, highs = [], []
        for surface in surfaces:
            if surface.empty:
                continue
            low, high = surface.bounds()
            lows.append(low)
            highs.append(high)
        if not lows:
            return self.centre, self.radius
        low = np.min(np.stack(lows), axis=0)
        high = np.max(np.stack(highs), axis=0)
        centre = (low + high) / 2.0
        radius = float(np.linalg.norm(high - low) / 2.0)
        return centre, max(radius, 0.5)

    def _paint_atoms(self, painter, width, height, project) -> None:
        if not self.atoms:
            return
        # An atom inside the isosurface is hidden by it; one sticking out is
        # drawn on top, which is what a solid surface would do.
        visible = []
        for atomic_number, position in self.atoms:
            if self.cube is not None:
                try:
                    if abs(self.cube.value_at(position)) >= self.isovalue:
                        continue
                except (ValueError, np.linalg.LinAlgError):
                    pass
            visible.append((atomic_number, position))
        if not visible:
            return
        points = np.array([position for _, position in visible])
        screen, depth = project(points)
        radii = {1: 2.6, 6: 3.8, 7: 4.0, 8: 4.2, 9: 3.8, 15: 4.6, 16: 4.8,
                 17: 4.8, 35: 5.0, 53: 5.2}
        order = np.argsort(-depth)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for index in order:
            atomic_number = visible[index][0]
            radius = radii.get(atomic_number, 4.0)
            x, y = screen[index]
            gradient = QRadialGradient(x - radius * 0.3, y - radius * 0.3, radius * 1.6)
            gradient.setColorAt(0.0, QColor(248, 248, 248))
            gradient.setColorAt(0.6, QColor(150, 150, 155))
            gradient.setColorAt(1.0, QColor(70, 70, 75))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawEllipse(QPointF_(np.array([x, y])), radius, radius)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt's name
        import time

        started = time.monotonic()
        image = self.render_image(self.width(), self.height(),
                                  stride=self._stride())
        self.last_render_ms = (time.monotonic() - started) * 1000.0
        self._image = image
        painter = QPainter(self)
        painter.drawImage(0, 0, image)
        painter.end()

    def _stride(self) -> int:
        return 2 if self._dragging else 1

    # -- interaction ---------------------------------------------------
    @property
    def _dragging(self) -> bool:
        return self._drag_from is not None

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._drag_from = event.position().toPoint()
        middle = event.button() == Qt.MouseButton.MiddleButton
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self._drag_mode = "roll" if (middle or shift) else "rotate"
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self._drag_from is None:
            return
        point = event.position().toPoint()
        dx = point.x() - self._drag_from.x()
        dy = point.y() - self._drag_from.y()
        self._drag_from = point
        if self._drag_mode == "roll":
            self.camera.roll += dx * 0.01
        else:
            self.camera.yaw += dx * 0.01
            self.camera.pitch = max(-1.5, min(1.5, self.camera.pitch + dy * 0.01))
        self.view_changed.emit()
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._drag_from = None
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt's name
        steps = event.angleDelta().y() / 120.0
        self.camera.zoom = max(0.25, min(4.0, self.camera.zoom * (1.12 ** steps)))
        self.view_changed.emit()
        self.update()


def QPointF_(point) -> "QPolygonF":  # noqa: N802 - small helper, Qt-like name
    from PySide6.QtCore import QPointF

    return QPointF(float(point[0]), float(point[1]))
