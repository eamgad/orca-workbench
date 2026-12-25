"""The HOMO and LUMO window: two cubes from orca_plot, drawn by Avogadro.

Nothing here draws an orbital. The chain is ORCA's own orca_plot writing a cube
from the run's .gbw, then Avogadro reading that cube and drawing its isosurface
over its RPC socket. What this window adds is the part that must not be guessed:
which two orbitals the MO table marked, what the files are called, an isovalue
you can change, and a plain sentence when a step cannot happen.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QRect, QSize, QThread, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QSizePolicy,
    QStackedWidget,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import cube as cube_module
from . import orbitals
from .orbital_view import Camera, OrbitalCanvas

DEFAULT_ISOVALUE = 0.03

NO_AVOGADRO = (
    "This window has no Avogadro link to use, so there is no picture yet. The "
    "cube files were written; open the main window's 3D pane and press Draw "
    "again."
)


class _PlotWorker(QThread):
    """Runs orca_plot off the window thread; it can take a few seconds."""

    done = Signal(object)     # list[(Orbital, cube path)]
    failed = Signal(str, str)  # message, what orca_plot printed

    def __init__(self, job, parent=None) -> None:
        super().__init__(parent)
        self._job = job

    def run(self) -> None:  # pragma: no cover - exercised through the window
        try:
            self.done.emit(self._job())
        except orbitals.OrbitalPlotError as error:
            self.failed.emit(str(error), error.output)
        except Exception as error:  # noqa: BLE001 - reported, never swallowed
            self.failed.emit(str(error), "")


STILL_PICTURE = (
    "Still picture from Avogadro: dragging does nothing here. Choose "
    "\"This window\" in Draw with and press Draw both to get panels you can turn."
)


class PictureLabel(QLabel):
    """The Avogadro picture: a still image, and it says so when clicked."""

    clicked = Signal()

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        # The picture as it came, so a resize can redraw it at the new size
        # instead of leaving it the size the window happened to be when it
        # arrived.
        self.source = QPixmap()

    def set_picture(self, picture: QPixmap) -> None:
        self.source = picture
        self._fit()

    def _fit(self) -> None:
        if self.source.isNull():
            return
        self.setPixmap(self.source.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        self._fit()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.clicked.emit()
        super().mousePressEvent(event)


class OrbitalPanel(QWidget):
    """One orbital: its name and numbers, then the picture Avogadro drew."""

    def __init__(self, orbital: orbitals.Orbital, parent=None) -> None:
        super().__init__(parent)
        self.orbital = orbital
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title = QLabel(orbital.label)
        title.setObjectName("analysisHeading")
        title_row.addWidget(title, 1)
        # One orbital across the whole window: the same panels and the same
        # camera, so the angle and the isovalue carry over untouched.
        self.large_button = QPushButton("Large")
        self.large_button.setToolTip(
            "Show this orbital on its own, across the whole window."
        )
        title_row.addWidget(self.large_button)
        layout.addLayout(title_row)

        self.image = PictureLabel("Not drawn yet.")
        self.image.clicked.connect(self._picture_clicked)
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(160, 120)
        self.image.setFrameShape(QLabel.Shape.Box)

        # The app's own renderer draws into the canvas; the label shows what
        # Avogadro drew. A stack keeps exactly one of them in the layout, so a
        # hidden one never reserves space.
        self.canvas = OrbitalCanvas()
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding,
                                  QSizePolicy.Policy.Expanding)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.image)
        self.stack.addWidget(self.canvas)
        layout.addWidget(self.stack, 1)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setObjectName("summaryNote")
        layout.addWidget(self.status)

        self.image_path = ""
        self.is_large = False
        self.canvas_mode = False
        self.still_picture = False
        self.picture_clicked = None

    def _picture_clicked(self) -> None:
        if self.picture_clicked is not None:
            self.picture_clicked()

    def show_image(self, path: str) -> None:
        picture = QPixmap(path)
        if picture.isNull():
            self.show_status(f"Avogadro reported {path}, but it holds no picture.")
            return
        self.image_path = path
        self.image.set_picture(picture)
        self.status.setText(STILL_PICTURE if self.still_picture else "")

    def show_status(self, text: str) -> None:
        self.status.setText(text)

    def use_canvas(self, on: bool) -> None:
        # A flag as well as visibility: a dialog that is not on screen yet
        # reports isVisible() False, and saving must not depend on that.
        self.canvas_mode = bool(on)
        self.stack.setCurrentWidget(self.canvas if on else self.image)

    def picture(self, width: int, height: int) -> QImage | None:
        """What this panel shows now, at the size asked for."""
        if self.canvas_mode and self.canvas.has_surface:
            return self.canvas.render_image(width, height, stride=1, supersample=2)
        if self.image_path:
            picture = QPixmap(self.image_path)
            if not picture.isNull():
                return picture.scaled(
                    width, height, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ).toImage()
        return None

    def clear(self) -> None:
        self.image_path = ""
        self.image.setPixmap(QPixmap())
        self.image.setText("Not drawn yet.")
        self.canvas.cube = None
        self.canvas.surfaces = {}
        self.canvas.update()
        self.status.setText("")


class OrbitalWindow(QDialog):
    """Draw the HOMO and the LUMO the MO table marks."""

    def __init__(
        self,
        homo: orbitals.Orbital,
        lumo: orbitals.Orbital | None,
        output_path: str | None,
        orca_paths,
        bridge=None,
        plotter=None,
        atoms=None,
        output_text: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.homo = homo
        self.lumo = lumo
        self.output_path = output_path
        self.atoms = list(atoms or [])
        self.output_text = output_text or ""
        self.log_lines: list[str] = []
        self.log_path = ""
        self.orca_paths = ([orca_paths] if isinstance(orca_paths, str)
                           else list(orca_paths or []))
        self.bridge = bridge
        self._plotter = plotter
        self.cubes: dict[str, str] = {}
        self.camera = Camera()
        self.message = ""
        self._worker: _PlotWorker | None = None
        self._pending: list[orbitals.Orbital] = []
        self._gbw = ""
        self._orca_plot = ""

        self.setWindowTitle("HOMO and LUMO")
        # Freely resizable: the two panes take whatever size the window is, and
        # a big monitor gives big orbitals. The floor is what the control row
        # needs, so a narrow window never draws one control over another.
        self.resize(760, 620)

        layout = QVBoxLayout(self)
        self.heading = QLabel("HOMO and LUMO")
        self.heading.setObjectName("analysisHeading")
        layout.addWidget(self.heading)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Isovalue"))
        self.isovalue_box = QDoubleSpinBox()
        self.isovalue_box.setDecimals(4)
        self.isovalue_box.setSingleStep(0.005)
        self.isovalue_box.setRange(0.0005, 1.0)
        self.isovalue_box.setValue(DEFAULT_ISOVALUE)
        self.isovalue_box.setKeyboardTracking(False)
        self.isovalue_box.setMinimumWidth(90)
        self.isovalue_box.setToolTip(
            "The value Avogadro draws the isosurface at, in the cube's own units. "
            "0.03 is Avogadro's own default."
        )
        self.isovalue_box.valueChanged.connect(self._isovalue_changed)
        controls.addWidget(self.isovalue_box)
        controls.addSpacing(10)
        controls.addWidget(QLabel("Draw with"))
        self.mode_box = QComboBox()
        self.mode_box.addItem("This window", "app")
        self.mode_box.addItem("Avogadro", "avogadro")
        self.mode_box.setToolTip(
            "This window draws the isosurface itself, and you can drag it to "
            "rotate. Avogadro draws it in its own window and sends a picture."
        )
        self.mode_box.currentIndexChanged.connect(self._mode_changed)
        controls.addWidget(self.mode_box)

        self.reset_button = QPushButton("Reset view")
        self.reset_button.clicked.connect(self.reset_view)
        controls.addWidget(self.reset_button)

        self.draw_button = QPushButton("Draw both")
        self.draw_button.clicked.connect(self.draw)
        controls.addWidget(self.draw_button)
        self.plot_job_button = QPushButton("Write a plot job...")
        self.plot_job_button.setToolTip(
            "Write a single-point input on this run's final geometry with a "
            "%plots block, so ORCA writes the cubes itself during the run. One "
            "SCF, not the whole job."
        )
        self.plot_job_button.clicked.connect(self.write_plot_job)
        controls.addWidget(self.plot_job_button)
        controls.addStretch(1)
        self.save_button = QPushButton("Save PNG...")
        self.save_button.clicked.connect(self.save_png)
        self.save_button.setEnabled(False)
        controls.addWidget(self.save_button)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        controls.addWidget(close_button)
        layout.addLayout(controls)

        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        self.message_label.setObjectName("analysisMissing")
        self.message_label.hide()
        layout.addWidget(self.message_label)

        panels = QHBoxLayout()
        self.homo_panel = OrbitalPanel(homo)
        panels.addWidget(self.homo_panel, 1)
        self.lumo_panel = OrbitalPanel(lumo) if lumo is not None else None
        if self.lumo_panel is not None:
            panels.addWidget(self.lumo_panel, 1)
        for panel in self._panels():
            panel.canvas.set_camera(self.camera)
            panel.canvas.view_changed.connect(self._sync_views)
            panel.picture_clicked = self._still_picture_clicked
            panel.large_button.clicked.connect(
                lambda _checked=False, chosen=panel: self.show_one_large(chosen)
            )
        self._update_mode_texts()
        layout.addLayout(panels, 1)

        self.note_label = QLabel(self._note())
        self.note_label.setWordWrap(True)
        self.note_label.setObjectName("summaryNote")
        layout.addWidget(self.note_label)

        self.setMinimumSize(self.minimumSizeHint().expandedTo(QSize(420, 380)))

        if self.lumo_panel is None:
            self.message_label.setText(
                "This output printed no unoccupied orbital, so there is no LUMO "
                "to draw: only the HOMO will be shown."
            )
            self.message_label.show()

        if self.bridge is not None:
            self.bridge.cube_rendered.connect(self._on_cube_rendered)
            self.bridge.problem.connect(self.show_problem)
            # Whatever the app does to Avogadro lands in this press's log too.
            if hasattr(self.bridge, "diag"):
                self.bridge.diag.connect(self._log)

    # ------------------------------------------------------------------
    def show_one_large(self, panel) -> None:
        """Put one orbital across the whole window, or bring the other back.

        The panels themselves stay where they are, so the camera, the isovalue
        and the cube each holds are the same before and after: this only hides
        one of them and lets the other take the width.
        """
        others = [other for other in self._panels() if other is not panel]
        if not others:
            return
        going_large = not panel.is_large
        for other in others:
            other.setVisible(not going_large)
        panel.is_large = going_large
        panel.large_button.setText("Both" if going_large else "Large")
        for other in others:
            other.is_large = False
            other.large_button.setText("Large")
        panel.canvas.update()
        for other in others:
            other.canvas.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        """A resize redraws at the new size; it never resets what is on screen."""
        super().resizeEvent(event)
        for panel in self._panels():
            panel.canvas.update()

    def _note(self) -> str:
        """What actually happened, in the mode that is chosen."""
        shared = (
            "The orbital is not in the output text: ORCA keeps it in the .gbw "
            "beside the input, and orca_plot writes a cube for each orbital. "
        )
        if self.mode_box.currentData() == "avogadro":
            return shared + (
                "Avogadro opens each cube and draws the isosurface at the "
                "isovalue above, and sends the picture back. Avogadro holds the "
                "cube afterwards rather than your molecule; Send to Avogadro in "
                "the main window puts the geometry back."
            )
        return shared + (
            "This window reads those cubes and draws the surfaces itself at the "
            "isovalue above. Drag to turn them, shift-drag or middle-drag to "
            "roll, and the wheel to zoom; both panels share one view. Save PNG "
            "writes them at the angle on screen."
        )

    # -- the camera ----------------------------------------------------
    def _sync_views(self) -> None:
        """One camera for both panels, so the two orbitals stay in step."""
        for panel in self._panels():
            panel.canvas.set_camera(self.camera)
            panel.canvas.update()

    def reset_view(self) -> None:
        self.camera.yaw = 0.55
        self.camera.pitch = 0.32
        self.camera.roll = 0.0
        self.camera.zoom = 1.0
        self._sync_views()
        self._log("reset the view")

    def _update_mode_texts(self) -> None:
        """Say, in the heading and under each panel, what the panels are."""
        interactive = self.mode_box.currentData() == "app"
        self.heading.setText(
            "HOMO and LUMO - turn them with the mouse"
            if interactive else
            "HOMO and LUMO - still picture from Avogadro (cannot be turned here)"
        )
        if hasattr(self, "note_label"):
            self.note_label.setText(self._note())
        if hasattr(self, "reset_button"):
            self.reset_button.setEnabled(interactive)
            self.reset_button.setToolTip(
                "" if interactive else
                "Reset view only applies to the panels this window draws."
            )
        for panel in self._panels():
            panel.still_picture = not interactive
            if not interactive and panel.image_path:
                panel.show_status(STILL_PICTURE)
            elif interactive and panel.status.text() == STILL_PICTURE:
                panel.show_status("")

    def _still_picture_clicked(self) -> None:
        if self.mode_box.currentData() == "app":
            return
        self.show_problem(
            "That is Avogadro's picture of the orbital, so it cannot be turned "
            "in this window. Set Draw with to \"This window\" and press Draw both "
            "to get panels you can drag."
        )

    def _mode_changed(self, _index: int) -> None:
        self._update_mode_texts()
        if self.mode_box.currentData() == "app":
            self._show_surfaces()
        else:
            for panel in self._panels():
                panel.use_canvas(False)

    # -- the app's own renderer ----------------------------------------
    def _show_surfaces(self) -> bool:
        """Read the cubes and draw them here. False when that is not possible."""
        if not self.cubes:
            return False
        drew = False
        for panel in self._panels():
            path = self.cubes.get(panel.orbital.role)
            if not path:
                continue
            try:
                grid = cube_module.read_cube(path)
            except cube_module.CubeError as error:
                self._log(f"cube could not be read: {error}")
                self.show_problem(str(error))
                return False
            panel.use_canvas(True)
            panel.canvas.set_camera(self.camera)
            panel.canvas.set_cube(grid, self.isovalue_box.value())
            panel.show_status("")
            # An orbital cube names the orbital it holds, so a cube from another
            # orbital than the one labelled here is said, not silently drawn.
            if grid.orbital is not None and grid.orbital != panel.orbital.index:
                self._log(
                    f"{os.path.basename(path)} holds orbital {grid.orbital}, "
                    f"not orbital {panel.orbital.index}"
                )
                panel.show_status(
                    f"This cube holds orbital {grid.orbital}, not orbital "
                    f"{panel.orbital.index}."
                )
            drew = True
        if drew:
            self.save_button.setEnabled(True)
        return drew

    # -- the log -------------------------------------------------------
    def _log(self, line: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_lines.append(f"[{stamp}] {line}")

    def _write_log(self) -> str:
        """Everything the orbital chain did, beside the output for sending on."""
        if not self.output_path:
            return ""
        stem, _ = os.path.splitext(self.output_path)
        path = stem + "-orbitals.log"
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("ORCA Workbench: HOMO/LUMO picture log\n")
                handle.write(f"output: {self.output_path}\n")
                handle.write(f"orca: {', '.join(self.orca_paths) or '(none)'}\n")
                handle.write(f"gbw: {self._gbw or '(none found)'}\n")
                handle.write(f"orca_plot: {self._orca_plot or '(none found)'}\n")
                handle.write("\n".join(self.log_lines))
                handle.write("\n")
        except OSError as error:
            self._log(f"could not write the log: {error}")
            return ""
        self.log_path = path
        return path

    # -- drawing -------------------------------------------------------
    def draw(self) -> None:
        self.message = ""
        self.message_label.hide()
        self.log_lines = []
        self._log("pressed Draw both")
        for panel in self._panels():
            panel.clear()

        if not self.atoms:
            self.show_problem(orbitals.NO_GEOMETRY)
            self._write_log()
            return

        self._gbw = orbitals.gbw_path(self.output_path) or ""
        if not self._gbw:
            self._log(f"no .gbw beside {self.output_path}")
            self.show_problem(
                orbitals.MISSING_GBW.format(path=orbitals.expected_gbw(self.output_path))
            )
            self._write_log()
            return
        self._orca_plot, tried = orbitals.find_orca_plot(self.orca_paths)
        if not self._orca_plot:
            self._log(f"no orca_plot beside {self.orca_paths}; tried {tried}")
            self.show_problem(
                orbitals.missing_orca_plot_message(tried, self.orca_paths)
            )
            # The plot job route needs no orca_plot, so put it in reach.
            self.plot_job_button.setDefault(True)
            self.plot_job_button.setFocus()
            self._write_log()
            return

        job = self._plotter or self._default_plotter()
        self.draw_button.setEnabled(False)
        for panel in self._panels():
            panel.show_status("Writing the cube with orca_plot...")
        self._worker = _PlotWorker(job, self)
        self._worker.done.connect(self._plots_done)
        self._worker.failed.connect(self._plots_failed)
        self._worker.start()

    def _default_plotter(self):
        homo, lumo = self.homo, self.lumo
        orca_plot, gbw = self._orca_plot, self._gbw
        atoms, log = self.atoms, self._log
        return lambda: orbitals.plot_pair(
            orca_plot, gbw, homo, lumo, atoms=atoms, log=log
        )

    def wait_for_plots(self, timeout_ms: int = 30000) -> None:
        """Wait for the orca_plot step. Used by tests and before saving."""
        if self._worker is not None:
            self._worker.wait(timeout_ms)

    def _plots_done(self, cubes) -> None:
        self.cubes = {orbital.role: path for orbital, path in cubes}
        self.draw_button.setEnabled(True)
        self._pending = [orbital for orbital, _ in cubes]
        if self.mode_box.currentData() == "app":
            if self._show_surfaces():
                return
        if self.bridge is None:
            for panel in self._panels():
                panel.show_status(NO_AVOGADRO)
            self.save_button.setEnabled(bool(self.cubes))
            return
        # Ask anyway: the bridge starts Avogadro when it is not running and
        # reports exactly what happened when it cannot, which is the whole
        # point of the log.
        self._render_next()

    def _plots_failed(self, message: str, output: str) -> None:
        self.draw_button.setEnabled(True)
        self._log(f"orca_plot failed: {message}")
        text = message
        if output:
            text = f"{message} orca_plot printed:\n{output}"
        path = self._write_log()
        if path:
            text = f"{text}\nThe whole attempt, with the command and its output, is in {path}"
        self.show_problem(text)

    def _render_next(self) -> None:
        if not self._pending:
            self.save_button.setEnabled(bool(self.cubes))
            return
        orbital = self._pending.pop(0)
        cube = self.cubes.get(orbital.role)
        panel = self._panel_for(orbital.role)
        if cube is None or panel is None:
            self._render_next()
            return
        panel.show_status("Asking Avogadro to draw the isosurface...")
        self._log(
            f"asking Avogadro for renderCube on {os.path.basename(cube)} "
            f"at isovalue {self.isovalue_box.value():g}"
        )
        self.bridge.render_cube(cube, self.isovalue_box.value())

    def _on_cube_rendered(self, cube_path: str, image_path: str) -> None:
        self._log(f"Avogadro drew {os.path.basename(cube_path)} -> {image_path}")
        for role, path in self.cubes.items():
            if path == cube_path:
                panel = self._panel_for(role)
                if panel is not None:
                    panel.show_image(image_path)
                break
        self._render_next()

    def _isovalue_changed(self, _value: float) -> None:
        if not self.cubes:
            return
        if self.mode_box.currentData() == "app":
            for panel in self._panels():
                if panel.canvas.cube is not None:
                    panel.canvas.set_isovalue(self.isovalue_box.value())
            self._log(f"isovalue {self.isovalue_box.value():g}, surfaces redrawn")
            return
        if self.bridge is None:
            return
        self._pending = [self.homo] + ([self.lumo] if self.lumo else [])
        self._render_next()

    # -- helpers -------------------------------------------------------
    def _panels(self) -> list[OrbitalPanel]:
        return [panel for panel in (self.homo_panel, self.lumo_panel) if panel]

    def _panel_for(self, role: str) -> OrbitalPanel | None:
        if role == self.homo.role:
            return self.homo_panel
        if self.lumo is not None and role == self.lumo.role:
            return self.lumo_panel
        return None

    def show_problem(self, text: str) -> None:
        self._log(f"problem shown: {text.splitlines()[0]}")
        self.message = text
        self.message_label.setText(text)
        self.message_label.show()

    # -- the %plots route ----------------------------------------------
    def plot_job_text(self) -> str | None:
        """The single-point input that writes both cubes, or None."""
        stem = os.path.splitext(os.path.basename(self.output_path or "plot"))[0]
        return orbitals.plot_job_input(
            self.output_text, self.atoms, self.homo.index,
            self.lumo.index if self.lumo is not None else None,
            stem=f"{stem}_plots",
        )

    def write_plot_job(self) -> str:
        text = self.plot_job_text()
        if text is None:
            self.show_problem(
                "This output does not carry the input file ORCA echoes at the "
                "top, so the method and basis of the run are not known here and "
                "a plot job cannot be written from it."
            )
            return ""
        stem, _ = os.path.splitext(self.output_path or "plot")
        path = stem + "_plots.inp"
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            self.show_problem(f"The plot job could not be written: {error}")
            return ""
        self._log(f"wrote the plot job {path}")
        self.message_label.setText(
            f"Wrote {path}. It is a single point on this run's final geometry "
            "with a %plots block, so ORCA writes the two cubes itself; the "
            "method and basis are copied from the run. Run it (one SCF, not the "
            "whole job), open that run, and press Draw both there."
        )
        self.message_label.show()
        return path

    # -- saving --------------------------------------------------------
    def compose_image(self) -> QImage:
        """The two pictures with their labels and the isovalue, on one sheet."""
        width = 980
        panel_w = (width - 60) // 2
        header = 44
        height = 520
        note = (
            f"Isosurface at {self.isovalue_box.value():g} in the cube's own "
            "units. The cube was written by ORCA's orca_plot from "
            f"{os.path.basename(self._gbw) or 'the .gbw'} and drawn by "
            "Avogadro; the orbital itself is not in the output text."
        )
        # The note under the two pictures is as tall as it wraps to on this
        # sheet, and the sheet is that much taller: a third line is not cut off.
        note_font = QFont(self.font())
        if note_font.pointSizeF() > 0:
            note_font.setPointSizeF(max(7.0, note_font.pointSizeF() - 1))
        note_height = QFontMetrics(note_font).boundingRect(
            QRect(0, 0, width - 40, 10000),
            Qt.TextFlag.TextWordWrap, note,
        ).height()
        caption = 24 + note_height + 16
        sheet = QImage(width, header + height + caption, QImage.Format.Format_ARGB32)
        sheet.fill(Qt.GlobalColor.white)
        painter = QPainter(sheet)
        try:
            font = QFont(self.font())
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(20, 28, "ORCA Workbench: HOMO and LUMO")
            font.setBold(False)
            font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
            painter.setFont(font)
            for column, panel in enumerate(self._panels()):
                x = 20 + column * (panel_w + 20)
                painter.drawText(x, header + 14, panel.orbital.label)
                picture = panel.picture(panel_w * 2, (height - 40) * 2)
                if picture is not None and not picture.isNull():
                    scaled = picture.scaled(
                        panel_w, height - 40,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    painter.drawImage(x, header + 24, scaled)
            painter.drawText(
                20, header + height + 24, width - 40, note_height,
                Qt.TextFlag.TextWordWrap, note,
            )
        finally:
            painter.end()
        return sheet

    def save_png(self) -> None:
        self.wait_for_plots()
        if not any(panel.image_path or panel.canvas.has_surface for panel in self._panels()):
            self.show_problem("There is no picture to save yet: press Draw both.")
            return
        folder = os.path.dirname(self.output_path or "") or os.getcwd()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the HOMO and LUMO picture",
            os.path.join(folder, "homo_lumo.png"), "PNG image (*.png)",
        )
        if path:
            self.save_png_to(path)

    def save_png_to(self, path: str) -> bool:
        return self.compose_image().save(path)
