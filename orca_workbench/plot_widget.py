"""The plot: axes, sticks or a broadened curve, and the caption that says
where the numbers came from. Drawn with QPainter so the exe needs no plotting
library."""
from __future__ import annotations

import math

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .spectra import Peak, Spectrum, broaden, GAUSSIAN

INK = QColor("#1d2430")
GRID = QColor("#e2e7ed")
AXIS = QColor("#8b95a3")
CURVE = QColor("#1f5fbf")
# The colours of a file's several traces: the total, then its parts.
SERIES_COLOURS = (QColor("#1f5fbf"), QColor("#b45309"), QColor("#0f766e"),
                  QColor("#7c3aed"))
STICK = QColor("#3a6ea5")
IMAGINARY = QColor("#b42318")
NOTE = QColor("#5a6472")


class SpectrumPlot(QWidget):
    """One spectrum, drawn. `update_spectrum` redraws with new settings."""

    def __init__(self, spectrum: Spectrum, parent=None) -> None:
        super().__init__(parent)
        self.spectrum = spectrum
        self.function = GAUSSIAN
        self.fwhm = 20.0
        self.draw_sticks = False
        self.xs: list[float] = []
        self.ys: list[float] = []
        # Set when there is nothing to draw; the widget then says why instead
        # of showing an axis with no meaning.
        self.message = ""
        # Set by the window when it has computed the curve itself (an
        # absorption or transmittance trace cannot be a sum of peak heights).
        self.curve: tuple[list[float], list[float]] | None = None
        # True when that curve is ORCA's own, already broadened: the caption
        # then must not claim a line shape this window applied.
        self.curve_fixed = False
        # Set when the y axis must not start at zero: a transmittance trace
        # lives between 100 and a few per cent, and a 0-100 axis would flatten it.
        self.y_range: tuple[float, float] | None = None
        # A window narrower than the data's own range: ORCA's vibronic grid runs
        # from about 10800 to 173000 cm**-1, and the band of interest is a sliver
        # of that. None means the whole range.
        self.x_window: tuple[float, float] | None = None
        # How the y axis is chosen when no range is set by hand: "zero" starts at
        # zero, "fit" fits the data inside the x window. A window whose traces
        # sit high and nearly flat needs the second one to show any shape.
        self.y_mode = "zero"
        # Intensity on a log scale, for a spectrum with a band and a long tail.
        self.log_y = False
        self.log_floor = 0.0
        # Several traces from one file, each drawn in its own colour with its
        # own switch: [{"label", "xs", "ys", "colour", "visible"}]. Empty means
        # the single curve above is what is drawn.
        self.series: list[dict] = []
        # Only the width is fixed here: the height the caption needs depends on
        # how many lines it wraps to at that width, and minimumSizeHint() adds
        # it, so a longer caption makes the widget taller instead of being cut.
        self.setMinimumWidth(560)
        self.recompute()

    def caption_text(self) -> str:
        """The sentence under the plot: what was drawn, and with what."""
        spectrum = self.spectrum
        if spectrum is None:
            return ""
        caption = spectrum.caption
        if self.log_y:
            caption += (
                " Intensity on a log scale; values at or below "
                f"{self.log_floor:.3g} are drawn at the floor."
                if self.log_floor > 0 else
                " Intensity on a log scale."
            )
        if self.curve_fixed:
            # The caption already says the curve is ORCA's own; adding a
            # broadening sentence here would claim one that was never applied.
            return caption
        if not self.draw_sticks:
            unit = "ppm" if "ppm" in spectrum.x_label else "cm**-1"
            return caption + (
                f" Broadened with a {self.function} of FWHM {self.fwhm:g} {unit}."
            )
        return caption + " Drawn as sticks, no broadening applied."

    def caption_height(self, width: int) -> int:
        """How tall the caption is at this width, wrapped, in pixels."""
        text = self.caption_text()
        if not text:
            return 0
        metrics = QFontMetrics(self.font())
        box = metrics.boundingRect(
            QRect(0, 0, max(width, 40), 10000),
            Qt.TextWordWrap | Qt.AlignmentFlag.AlignLeft, text,
        )
        return max(box.height(), metrics.height()) + 4

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Tall enough that the wrapped caption and the axes are both whole."""
        width = 560
        caption = self.caption_height(width - 74 - 18)
        return QSize(width, 46 + 46 + caption + 150)

    def recompute(self) -> None:
        if self.curve is not None:
            self.xs, self.ys = self.curve
        else:
            self.xs, self.ys = broaden(
                self.spectrum.peaks, self.spectrum.x_range, self.function, self.fwhm
            )
        self.update()

    def set_settings(self, function: str, fwhm: float, sticks: bool) -> None:
        self.function = function
        self.fwhm = fwhm
        self.draw_sticks = sticks
        self.recompute()

    # -- painting ------------------------------------------------------
    def drawn_range(self) -> tuple[float, float]:
        """The x range actually drawn: the window when one is set."""
        if self.x_window is not None and self.x_window[1] > self.x_window[0]:
            return self.x_window
        return self.spectrum.x_range

    def _x_to_px(self, x: float, rect: QRect) -> float:
        low, high = self.drawn_range()
        fraction = (x - low) / (high - low) if high > low else 0.0
        if self.spectrum.reversed_axis:
            fraction = 1.0 - fraction
        return rect.left() + fraction * rect.width()

    def plotted_y(self, value: float, floor: float = 0.0) -> float:
        """One y value where the axis puts it: log10 on a log axis.

        A log axis cannot carry zero or a negative intensity, so those are drawn
        at the floor and the caption names it: a silent clip would be a picture
        that lies about its own scale.
        """
        if not self.log_y:
            return value
        return math.log10(value if value > floor else floor)

    def tick_label(self, value: float) -> str:
        """One y tick, in the units the axis is drawn in."""
        return f"{10 ** value:.3g}" if self.log_y else f"{value:.3g}"

    def _y_to_px(self, y: float, rect: QRect, top: float, bottom: float = 0.0) -> float:
        span = top - bottom
        fraction = (y - bottom) / span if span > 0 else 0.0
        return rect.bottom() - fraction * rect.height()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#ffffff"))

        spectrum = self.spectrum
        if self.message:
            painter.setPen(NOTE)
            painter.drawText(
                self.rect().adjusted(28, 28, -28, -28),
                Qt.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self.message,
            )
            painter.end()
            return
        margin_right = 18
        margin_top = 46
        # Only what is on screen counts: a band filling a narrowed window must
        # not be drawn flat against the height of a far-off one. With several
        # traces, the tallest visible one sets the axis.
        low_x, high_x = self.drawn_range()
        visible = [y for x, y in zip(self.xs, self.ys) if low_x <= x <= high_x]
        for item in self.series:
            if not item.get("visible", True):
                continue
            visible.extend(y for x, y in zip(item["xs"], item["ys"])
                           if low_x <= x <= high_x)
        floor = 0.0
        if self.log_y:
            positive = [value for value in visible if value > 0]
            floor = max(positive) * 1e-6 if positive else 1e-12
            visible = [self.plotted_y(value, floor) for value in visible]
        self.log_floor = floor
        if self.y_range is not None:
            bottom, top = self.y_range
            if self.log_y:
                bottom = self.plotted_y(bottom, floor)
                top = self.plotted_y(top, floor)
        elif self.y_mode == "fit" and visible:
            low, high = min(visible), max(visible)
            span = high - low
            pad = span * 0.08 if span > 0 else (abs(high) * 0.05 or 1.0)
            bottom, top = low - pad, high + pad
            if low >= 0.0:
                # An intensity does not go below zero, so the fitted axis does
                # not either: a negative tick on an intensity axis is a lie
                # about the data, not padding.
                bottom = max(0.0, bottom)
        else:
            bottom = self.plotted_y(0.0, floor) if self.log_y else 0.0
            top = max(visible) * 1.12 if visible else 1.0
        top = top if top > bottom else bottom + 1.0
        ticks = [bottom + (top - bottom) * step / 5.0 for step in range(6)]
        labels = [self.tick_label(value) for value in ticks]
        # The numbers need room: the widest one decides the left margin, so a
        # value like 0.000848 cannot run into the axis title.
        metrics = QFontMetrics(self.font())
        widest = max((metrics.horizontalAdvance(label) for label in labels), default=0)
        margin_left = max(74, widest + 24)
        plot_width = max(self.width() - margin_left - margin_right, 10)
        # The caption under the axis is as tall as it wraps to at this width,
        # and the plot gives up that height: a three-line sentence is whole
        # instead of having its last line cut by the bottom edge.
        caption_height = self.caption_height(plot_width)
        margin_bottom = 46 + caption_height
        rect = QRect(
            margin_left, margin_top, plot_width,
            max(self.height() - margin_top - margin_bottom, 10),
        )

        title_font = QFont(self.font())
        title_font.setWeight(QFont.Weight.Bold)
        # The window sets its font by pixel size, so pointSizeF() is -1 there and
        # adding to it would ask Qt for a half-point font: the title came out as
        # a sliver. Size it in whatever unit the font actually has.
        if self.font().pointSizeF() > 0:
            title_font.setPointSizeF(self.font().pointSizeF() + 1.5)
        else:
            title_font.setPixelSize(max(self.font().pixelSize() + 2, 2))
        painter.setFont(title_font)
        painter.setPen(INK)
        painter.drawText(
            QRect(margin_left, 8, rect.width(), 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            spectrum.title,
        )

        # grid and ticks
        painter.setFont(self.font())
        painter.setPen(QPen(GRID, 1))
        for y in ticks:
            px = self._y_to_px(y, rect, top, bottom)
            painter.drawLine(rect.left(), int(px), rect.right(), int(px))
        painter.setPen(QPen(AXIS, 1))
        painter.drawRect(rect)

        painter.setPen(INK)
        for y, label in zip(ticks, labels):
            px = self._y_to_px(y, rect, top, bottom)
            # The full width up to the axis: a value like 0.000896 needs it,
            # and a box narrower than the text clips its leading digit.
            painter.drawText(
                QRect(0, int(px) - 9, margin_left - 2, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
        low, high = self.drawn_range()
        for step in range(7):
            x = low + (high - low) * step / 6.0
            px = self._x_to_px(x, rect)
            label_x = min(max(0, int(px) - 40), self.width() - 80)
            painter.drawText(
                QRect(label_x, rect.bottom() + 4, 80, 18),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                f"{x:.1f}",
            )

        # axis titles
        painter.setPen(NOTE)
        painter.drawText(QRect(rect.left(), rect.bottom() + 24, rect.width(), 18),
                         Qt.AlignmentFlag.AlignHCenter, spectrum.x_label)
        painter.save()
        painter.translate(14, rect.center().y())
        painter.rotate(-90)
        painter.drawText(QRect(-rect.height() // 2, -10, rect.height(), 20),
                         Qt.AlignmentFlag.AlignHCenter, spectrum.y_label)
        painter.restore()

        # the spectrum itself, clipped to the plot: a narrowed window must not
        # paint the rest of the curve over the axes and the margins
        painter.save()
        painter.setClipRect(rect)
        if self.draw_sticks:
            painter.setPen(QPen(STICK, 2))
            for peak in spectrum.peaks:
                px = self._x_to_px(peak.position, rect)
                py = self._y_to_px(peak.height, rect, top, bottom)
                painter.setPen(QPen(IMAGINARY if peak.imaginary else STICK, 2))
                painter.drawLine(int(px), rect.bottom(), int(px), int(py))
        elif self.series:
            for item in self.series:
                if not item.get("visible", True):
                    continue
                painter.setPen(QPen(item.get("colour", CURVE), 1.8))
                path_points = [
                    (self._x_to_px(x, rect),
                     self._y_to_px(self.plotted_y(y, floor), rect, top, bottom))
                    for x, y in zip(item["xs"], item["ys"])
                ]
                for index in range(len(path_points) - 1):
                    painter.drawLine(
                        int(path_points[index][0]), int(path_points[index][1]),
                        int(path_points[index + 1][0]),
                        int(path_points[index + 1][1]),
                    )
        else:
            painter.setPen(QPen(CURVE, 1.8))
            path_points = [
                (self._x_to_px(x, rect),
                 self._y_to_px(self.plotted_y(y, floor), rect, top, bottom))
                for x, y in zip(self.xs, self.ys)
            ]
            for index in range(len(path_points) - 1):
                painter.drawLine(
                    int(path_points[index][0]), int(path_points[index][1]),
                    int(path_points[index + 1][0]), int(path_points[index + 1][1]),
                )

        painter.restore()

        # the legend: one line of colour and name per trace, in the corner of
        # the plot, so a picture of three curves says which is which
        visible_series = [item for item in self.series
                          if item.get("visible", True)]
        if visible_series:
            painter.setFont(self.font())
            metrics = painter.fontMetrics()
            line_height = metrics.height() + 4
            width = max(metrics.horizontalAdvance(item["label"])
                        for item in visible_series) + 34
            height = line_height * len(visible_series) + 10
            box = QRect(rect.right() - width - 10, rect.top() + 10, width, height)
            painter.fillRect(box, QColor(255, 255, 255, 220))
            painter.setPen(QPen(GRID, 1))
            painter.drawRect(box)
            for index, item in enumerate(visible_series):
                y = box.top() + 6 + index * line_height + line_height // 2
                painter.setPen(QPen(item.get("colour", CURVE), 3))
                painter.drawLine(box.left() + 8, y, box.left() + 26, y)
                painter.setPen(INK)
                painter.drawText(
                    QRect(box.left() + 30, y - line_height // 2,
                          width - 34, line_height),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    item["label"],
                )

        # imaginary modes are marked on the axis so they cannot be missed
        painter.setPen(IMAGINARY)
        for peak in spectrum.peaks:
            if not peak.imaginary:
                continue
            px = self._x_to_px(peak.position, rect)
            painter.drawLine(int(px), rect.bottom() - 5, int(px), rect.bottom() + 5)

        # caption: what was plotted, with what broadening
        if caption_height:
            caption_rect = QRect(margin_left, rect.bottom() + 46,
                                 rect.width(), caption_height)
            painter.setPen(NOTE)
            painter.drawText(caption_rect,
                             Qt.TextWordWrap | Qt.AlignmentFlag.AlignLeft,
                             self.caption_text())
        painter.end()
