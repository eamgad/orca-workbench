"""Small charts for one output file: SCF convergence, orbital levels, a chain
profile, and the traces of ORCA's own spectrum file.

Each one draws itself with QPainter, so the exe needs no plotting library, and
each can write itself to a PNG. A chart with nothing to draw says so in words
rather than showing an empty frame.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .parser import OrbitalTable
from .plot_widget import SpectrumPlot

INK = QColor("#1d2430")
GRID = QColor("#e2e7ed")
AXIS = QColor("#8b95a3")
CURVE = QColor("#1f5fbf")
NOTE = QColor("#5a6472")
OCCUPIED = QColor("#1f5fbf")
VIRTUAL = QColor("#b42318")
SERIES_COLOURS = (QColor("#1f5fbf"), QColor("#b45309"), QColor("#0f766e"),
                  QColor("#7c3aed"))


class Chart(QWidget):
    """One chart: a title, a frame, and either a drawing or a sentence."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.title = title
        self.message = ""
        self.setMinimumSize(QSize(520, 240))

    def save_png(self, path: str) -> bool:
        return self.grab().save(path)

    # -- drawing helpers ------------------------------------------------
    def _frame(self, painter: QPainter, margin_left: int = 78,
               margin_bottom: int = 46) -> QRect:
        margin_top, margin_right = 40, 16
        rect = QRect(
            margin_left, margin_top,
            max(self.width() - margin_left - margin_right, 10),
            max(self.height() - margin_top - margin_bottom, 10),
        )
        title_font = QFont(self.font())
        title_font.setWeight(QFont.Weight.Bold)
        if self.font().pointSizeF() > 0:
            title_font.setPointSizeF(self.font().pointSizeF() + 1.0)
        else:
            title_font.setPixelSize(max(self.font().pixelSize() + 1, 2))
        painter.setFont(title_font)
        painter.setPen(INK)
        painter.drawText(QRect(10, 6, self.width() - 20, 24),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         self.title)
        painter.setFont(self.font())
        painter.setPen(QPen(AXIS, 1))
        painter.drawRect(rect)
        return rect

    # -- axis margins ---------------------------------------------------
    LABEL_GAP = 12

    def widest_label(self, painter: QPainter, texts) -> int:
        """How wide the widest tick label is, in pixels."""
        metrics = QFontMetrics(painter.font())
        return max((metrics.horizontalAdvance(text) for text in texts), default=0)

    def _y_axis(self, painter: QPainter, labels, margin_bottom: int = 46,
                margin_left: int = 0) -> QRect:
        """Frame the plot with room for the widest y tick label.

        One routine for every chart that draws a y axis: the labels are
        measured first and the plot starts after the widest one, so a value
        with a sign and six digits can never lose its leading characters.
        """
        needed = max(margin_left, self.widest_label(painter, labels)
                     + self.LABEL_GAP)
        self.last_margin_left = needed
        return self._frame(painter, margin_left=needed,
                           margin_bottom=margin_bottom)

    def _draw_y_labels(self, painter: QPainter, rect: QRect, labels,
                       positions) -> None:
        """Right-aligned tick labels, ending just before the plot."""
        for text, y in zip(labels, positions):
            painter.drawText(QRect(4, int(y) - 9, max(rect.left() - 10, 10), 18),
                             Qt.AlignmentFlag.AlignRight
                             | Qt.AlignmentFlag.AlignVCenter, text)

    def _clamp_x_label(self, painter: QPainter, rect: QRect, centre: int,
                       text: str, top: int, height: int = 16) -> None:
        """Draw an x tick label centred on its tick, kept inside the widget.

        A label at either end of the axis would otherwise hang over the edge
        and lose characters.
        """
        width = self.widest_label(painter, [text]) + 10
        left = min(max(0, centre - width // 2), max(0, self.width() - width))
        painter.drawText(QRect(left, top, width, height),
                         Qt.AlignmentFlag.AlignHCenter, text)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        if self.message:
            rect = self._frame(painter)
            painter.setPen(NOTE)
            painter.drawText(rect.adjusted(16, 16, -16, -16),
                             Qt.TextWordWrap | Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter, self.message)
            painter.end()
            return
        self.draw(painter)
        painter.end()

    def draw(self, painter: QPainter) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class ScfChart(Chart):
    """Energy against SCF cycle, from the file's own SCF table."""

    def __init__(self, cycles, parent=None) -> None:
        super().__init__("SCF convergence", parent)
        self.cycles = list(cycles or [])
        if len(self.cycles) < 2:
            self.message = (
                "This file has no SCF iteration table, so there is no "
                "convergence to draw."
            )

    def draw(self, painter: QPainter) -> None:
        numbers = [cycle for cycle, _energy in self.cycles]
        energies = [energy for _cycle, energy in self.cycles]
        low, high = min(energies), max(energies)
        if high - low < 1e-9:
            low, high = low - 1e-6, high + 1e-6
        span = high - low
        low, high = low - 0.08 * span, high + 0.08 * span
        first, last = min(numbers), max(numbers)
        span_x = max(last - first, 1)
        y_labels = [f"{low + (high - low) * step / 4.0:.6f}" for step in range(5)]
        rect = self._y_axis(painter, y_labels)

        def x_px(cycle: float) -> float:
            return rect.left() + (cycle - first) / span_x * rect.width()

        def y_px(energy: float) -> float:
            return rect.bottom() - (energy - low) / (high - low) * rect.height()

        painter.setPen(QPen(GRID, 1))
        for step in range(5):
            y = low + (high - low) * step / 4.0
            painter.drawLine(rect.left(), int(y_px(y)), rect.right(), int(y_px(y)))
        painter.setPen(INK)
        self._draw_y_labels(
            painter, rect, y_labels,
            [y_px(low + (high - low) * step / 4.0) for step in range(5)],
        )
        for step in range(5):
            cycle = first + span_x * step / 4.0
            self._clamp_x_label(painter, rect, int(x_px(cycle)),
                                f"{int(cycle)}", rect.bottom() + 4)
        painter.setPen(NOTE)
        painter.drawText(QRect(rect.left(), rect.bottom() + 22, rect.width(), 18),
                         Qt.AlignmentFlag.AlignHCenter, "SCF cycle")
        painter.setPen(QPen(CURVE, 1.8))
        points = [(x_px(cycle), y_px(energy)) for cycle, energy in self.cycles]
        for index in range(len(points) - 1):
            painter.drawLine(int(points[index][0]), int(points[index][1]),
                             int(points[index + 1][0]), int(points[index + 1][1]))
        for x, y in points:
            painter.setBrush(CURVE)
            painter.drawEllipse(int(x) - 2, int(y) - 2, 4, 4)
        painter.setBrush(Qt.NoBrush)


class OrbitalChart(Chart):
    """The occupied and virtual levels around the gap, HOMO and LUMO named.

    The HOMO is the last orbital the table gives an occupancy above 0.5 to, and
    the LUMO is the first below it: the occupancy column decides, never the
    position in the table or the size of the energy. An unrestricted run prints
    two tables, and one of them is drawn, named, rather than a mix of both.
    """

    # A HOMO further below zero than this is not a valence level: it is what a
    # table read wrongly looks like, so the chart refuses to name it.
    SANITY_FLOOR_EV = -30.0

    def __init__(self, orbitals, parent=None) -> None:
        super().__init__("Orbital levels", parent)
        tables = list(orbitals or [])
        if tables and not isinstance(tables[0], OrbitalTable):
            # Plain rows from a caller that has no spin information.
            tables = [OrbitalTable("restricted", [tuple(row) for row in tables])]
        self.tables = [table for table in tables if table.rows]
        self.table = self.tables[0] if self.tables else None
        self.orbitals = list(self.table.rows) if self.table is not None else []
        if self.table is not None and self.table.unrestricted:
            self.title = f"Orbital levels — {self.table.label}"
        if not self.orbitals:
            self.message = (
                "This file has no orbital energy table, so there are no levels "
                "to draw."
            )
            return
        homo, lumo = self.homo_lumo()
        if homo is None or lumo is None:
            self.message = (
                "The orbital table in this file has no occupied level followed "
                "by an empty one, so there is no HOMO and LUMO to draw."
            )
            return
        if homo[3] < self.SANITY_FLOOR_EV:
            # Something is deeply wrong with what was read: a real HOMO of a
            # neutral or ionic molecule is nowhere near this far down.
            self.message = (
                f"The highest occupied level read from this file's orbital "
                f"table is {homo[3]:.2f} eV, far below any valence level, so "
                "the table could not be read as expected and no levels are "
                "drawn."
            )
            return
        if len(self.tables) > 1:
            other = self.tables[1]
            self.message = ""  # drawn below; the caption says which spin it is

    def homo_lumo(self):
        if self.table is None:
            return None, None
        return self.table.homo(), self.table.lumo()

    # How far either side of the gap the diagram reaches, in eV. A run's core
    # orbitals sit hundreds of eV below the gap; drawing them would squeeze the
    # levels that matter into a single line.
    WINDOW_EV = 6.0

    def levels_around_gap(self):
        """The levels within a window of the gap, plus the HOMO and the LUMO."""
        homo, lumo = self.homo_lumo()
        if homo is None or lumo is None:
            return list(self.orbitals)
        low = homo[3] - self.WINDOW_EV
        high = lumo[3] + self.WINDOW_EV
        chosen = [row for row in self.orbitals if low <= row[3] <= high]
        return chosen or list(self.orbitals)

    def draw(self, painter: QPainter) -> None:
        homo, lumo = self.homo_lumo()
        rows = self.levels_around_gap()
        values = [row[3] for row in rows]
        low, high = min(values), max(values)
        if high - low < 1e-9:
            low, high = low - 1.0, high + 1.0
        pad = 0.10 * (high - low)
        low, high = low - pad, high + pad
        y_labels = [f"{low + (high - low) * step / 4.0:.2f}" for step in range(5)]
        # The rotated axis title sits in the margin too, so the labels clear it.
        rect = self._y_axis(painter, y_labels, margin_bottom=40, margin_left=26)

        def y_px(energy: float) -> float:
            return rect.bottom() - (energy - low) / (high - low) * rect.height()

        painter.setPen(QPen(GRID, 1))
        for step in range(5):
            y = low + (high - low) * step / 4.0
            painter.drawLine(rect.left(), int(y_px(y)), rect.right(), int(y_px(y)))
        painter.setPen(INK)
        self._draw_y_labels(
            painter, rect, y_labels,
            [y_px(low + (high - low) * step / 4.0) for step in range(5)],
        )
        painter.setPen(NOTE)
        painter.save()
        painter.translate(12, rect.center().y())
        painter.rotate(-90)
        painter.drawText(QRect(-rect.height() // 2, -10, rect.height(), 20),
                         Qt.AlignmentFlag.AlignHCenter, "energy (eV)")
        painter.restore()

        width = rect.width() * 0.55
        left = rect.left() + 40
        for row in rows:
            colour = OCCUPIED if row[1] > 0.0 else VIRTUAL
            painter.setPen(QPen(colour, 3))
            y = y_px(row[3])
            painter.drawLine(int(left), int(y), int(left + width), int(y))
        if homo is not None:
            painter.setPen(INK)
            painter.drawText(QRect(int(left + width) + 8,
                                   int(y_px(homo[3])) - 9, 160, 18),
                             Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter,
                             f"HOMO  {homo[3]:.2f} eV")
        if lumo is not None:
            painter.setPen(INK)
            painter.drawText(QRect(int(left + width) + 8,
                                   int(y_px(lumo[3])) - 9, 160, 18),
                             Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter,
                             f"LUMO  {lumo[3]:.2f} eV")
        if self.table is not None and self.table.unrestricted:
            painter.setPen(NOTE)
            painter.drawText(
                QRect(rect.left(), rect.top() - 16, rect.width(), 16),
                Qt.AlignmentFlag.AlignRight,
                f"{self.table.label} levels; the other spin is not drawn here",
            )
        if homo is not None and lumo is not None:
            # The gap, drawn between the two levels and named in eV.
            x = int(left + width * 0.5)
            painter.setPen(QPen(NOTE, 1, Qt.DashLine))
            painter.drawLine(x, int(y_px(homo[3])), x, int(y_px(lumo[3])))
            painter.setPen(NOTE)
            gap = lumo[3] - homo[3]
            middle = (y_px(homo[3]) + y_px(lumo[3])) / 2.0
            painter.drawText(QRect(x + 6, int(middle) - 9, 200, 18),
                             Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter,
                             f"gap {gap:.3f} eV")
            painter.drawText(QRect(rect.left(), rect.bottom() + 4,
                                   rect.width(), 18),
                             Qt.AlignmentFlag.AlignHCenter,
                             "gap is the printed LUMO energy minus the printed "
                             "HOMO energy")


class ProfileChart(Chart):
    """The chain's steps side by side: each step's own final energy."""

    def __init__(self, points, parent=None) -> None:
        super().__init__("Energy profile across the chain", parent)
        self.points = [(label, energy) for label, energy in (points or [])
                       if energy is not None]
        if len(self.points) < 2:
            self.message = (
                "Fewer than two steps reported an energy, so there is no "
                "profile to draw."
            )

    def label_height(self, slot_width: int) -> int:
        """How tall a step label is at this slot, wrapped, in pixels."""
        metrics = QFontMetrics(self.font())
        tallest = metrics.height()
        for label, _energy in self.points:
            box = metrics.boundingRect(
                QRect(0, 0, max(int(slot_width) + 40, 40), 10000),
                Qt.TextWordWrap | Qt.AlignmentFlag.AlignHCenter, label,
            )
            tallest = max(tallest, box.height())
        return tallest + 2

    def draw(self, painter: QPainter) -> None:
        count = max(len(self.points), 1)
        slot_width = max(self.width() - 78 - 16, 10) / count
        labels = self.label_height(slot_width)
        energies = [energy for _label, energy in self.points]
        low, high = min(energies), max(energies)
        if high - low < 1e-9:
            low, high = low - 1e-4, high + 1e-4
        pad = 0.15 * (high - low)
        low, high = low - pad, high + pad
        y_labels = [f"{low + (high - low) * step / 4.0:.5f}" for step in range(5)]
        # The step labels under the axis are as tall as they wrap to, and the
        # plot gives up that height: a long step name is whole, not cut. The
        # energy labels on the left are measured the same way, so "-231.69849"
        # keeps its sign and every digit.
        rect = self._y_axis(painter, y_labels,
                            margin_bottom=6 + labels + 10)

        def y_px(energy: float) -> float:
            return rect.bottom() - (energy - low) / (high - low) * rect.height()

        painter.setPen(QPen(GRID, 1))
        for step in range(5):
            y = low + (high - low) * step / 4.0
            painter.drawLine(rect.left(), int(y_px(y)), rect.right(), int(y_px(y)))
        painter.setPen(INK)
        self._draw_y_labels(
            painter, rect, y_labels,
            [y_px(low + (high - low) * step / 4.0) for step in range(5)],
        )

        count = len(self.points)
        slot = rect.width() / count
        for index, (label, energy) in enumerate(self.points):
            x0 = rect.left() + index * slot + 0.2 * slot
            x1 = rect.left() + (index + 1) * slot - 0.2 * slot
            y = y_px(energy)
            painter.setPen(QPen(SERIES_COLOURS[index % len(SERIES_COLOURS)], 4))
            painter.drawLine(int(x0), int(y), int(x1), int(y))
            painter.setPen(INK)
            painter.drawText(QRect(int(x0) - 10, int(y) - 22, int(x1 - x0) + 20, 18),
                             Qt.AlignmentFlag.AlignHCenter,
                             f"{energy:.5f}")
            painter.setPen(NOTE)
            painter.drawText(QRect(int(x0) - 20, rect.bottom() + 6,
                                   int(x1 - x0) + 40, labels),
                             Qt.TextWordWrap | Qt.AlignmentFlag.AlignHCenter, label)


class SeriesChart(Chart):
    """The traces of ORCA's own spectrum file, each in its own colour."""

    def __init__(self, columns, labels, title="Spectrum", parent=None) -> None:
        super().__init__(title, parent)
        self.columns = [list(values) for values in (columns or [])]
        self.labels = list(labels or [])
        if len(self.columns) < 2 or not self.columns[0]:
            self.message = "This file holds no spectrum to draw."

    # A band is a spike against a vibronic grid that runs from 10 800 to
    # 173 000 cm**-1: the chart frames the strongest feature with this much of
    # the file's range either side of it, and never narrower than this.
    WINDOW_FRACTION = 0.05
    WINDOW_MINIMUM = 2000.0

    def window(self) -> tuple[float, float]:
        """The x range the chart draws: the band, not the whole grid."""
        xs = self.columns[0]
        low, high = min(xs), max(xs)
        if high - low < 1e-9:
            return low - 1.0, high + 1.0
        tallest = None
        peak_index = 0
        for values in self.columns[1:]:
            if not values:
                continue
            index = max(range(len(values)), key=lambda i: values[i])
            if tallest is None or values[index] > tallest:
                tallest = values[index]
                peak_index = index
        peak = xs[peak_index] if peak_index < len(xs) else (low + high) / 2.0
        half = max(self.WINDOW_MINIMUM, self.WINDOW_FRACTION * (high - low))
        start = max(low, peak - half)
        stop = min(high, peak + half)
        if stop - start < 1e-9:
            return low, high
        return start, stop

    def draw(self, painter: QPainter) -> None:
        rect = self._frame(painter, margin_bottom=44)
        xs = self.columns[0]
        low, high = self.window()
        full_low, full_high = min(xs), max(xs)
        top = max((max(values) for values in self.columns[1:] if values), default=1.0)
        top = top * 1.12 if top > 0 else 1.0

        def x_px(x: float) -> float:
            return rect.left() + (x - low) / (high - low) * rect.width()

        def y_px(y: float) -> float:
            return rect.bottom() - (y / top) * rect.height()

        painter.setPen(QPen(GRID, 1))
        for step in range(5):
            y = top * step / 4.0
            painter.drawLine(rect.left(), int(y_px(y)), rect.right(), int(y_px(y)))
        painter.setPen(INK)
        metrics = QFontMetrics(self.font())
        labels = [f"{low + (high - low) * step / 4.0:.0f}" for step in range(5)]
        # Room for the widest label, and the first and last kept inside the
        # widget: a six-digit tick at the right edge used to lose its last digit.
        label_width = max(metrics.horizontalAdvance(text) for text in labels) + 10
        for step, text in enumerate(labels):
            x = low + (high - low) * step / 4.0
            centre = int(x_px(x))
            left = min(max(0, centre - label_width // 2),
                       max(0, self.width() - label_width))
            painter.drawText(QRect(left, rect.bottom() + 4, label_width, 16),
                             Qt.AlignmentFlag.AlignHCenter, text)
        painter.setPen(NOTE)
        axis_title = "energy (cm**-1)"
        if (low, high) != (full_low, full_high):
            axis_title += (f" - drawn {low:.0f} to {high:.0f} of the file's "
                           f"{full_low:.0f} to {full_high:.0f}")
        painter.drawText(
            QRect(rect.left(), rect.bottom() + 22, rect.width(), 18),
            Qt.AlignmentFlag.AlignHCenter,
            metrics.elidedText(axis_title, Qt.TextElideMode.ElideRight,
                               rect.width()),
        )
        for index, values in enumerate(self.columns[1:]):
            colour = SERIES_COLOURS[index % len(SERIES_COLOURS)]
            painter.setPen(QPen(colour, 1.6))
            points = [(x_px(x), y_px(y)) for x, y in zip(xs, values)]
            for step in range(len(points) - 1):
                painter.drawLine(int(points[step][0]), int(points[step][1]),
                                 int(points[step + 1][0]), int(points[step + 1][1]))
            label = self.labels[index] if index < len(self.labels) else ""
            if label:
                painter.setPen(colour)
                painter.drawText(QRect(rect.left() + 8,
                                       rect.top() + 8 + index * 16, 240, 16),
                                 Qt.AlignmentFlag.AlignLeft, label)


class SpectrumChart(QWidget):
    """IR or Raman, drawn by the same plot widget the analysis views use."""

    def __init__(self, spectrum, parent=None) -> None:
        super().__init__(parent)
        self.spectrum = spectrum
        self.title = getattr(spectrum, "title", "Spectrum")
        self.message = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plot = SpectrumPlot(spectrum)
        layout.addWidget(self.plot)

    def save_png(self, path: str) -> bool:
        return self.grab().save(path)
