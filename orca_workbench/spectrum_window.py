"""The window that draws a spectrum, with its broadening controls and export."""
from __future__ import annotations

import dataclasses
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from . import parser as orca_parser
from . import spectra
from .plot_widget import SERIES_COLOURS, SpectrumPlot
from .spectra import (
    FUNCTIONS, DEFAULT_FWHM, NO_REFERENCE_MESSAGE, TMS_NOTE, Spectrum,
    csv_table_text, csv_text,
)


class SpectrumWindow(QDialog):
    """A drawn spectrum, with the controls that change how it is drawn.

    For an NMR trace the window also carries one reference box per element,
    because ORCA prints absolute shieldings and the shift needs a reference.
    """

    def __init__(self, spectrum: Spectrum | None, parent=None, *, elements=(),
                 references=None, builder=None, shieldings=None,
                 sticks_only: bool = False, fixed_curve=None,
                 fixed_caption: str = "", fixed_columns=None,
                 band_origin_cm: float = 0.0,
                 fit_y_default: bool = False) -> None:
        super().__init__(parent)
        if spectrum is None:
            # Nothing can be drawn yet: an element with no reference has no
            # shift axis. The window still opens and says what to type.
            spectrum = Spectrum(
                title="NMR spectrum", x_label="Chemical shift (ppm)",
                y_label="Intensity (arbitrary)", peaks=(), x_range=(0.0, 10.0),
                caption="", reversed_axis=True,
            )
        self.setWindowTitle(f"{spectrum.title}")
        self.resize(880, 640)
        self.spectrum = spectrum
        self.base_spectrum = spectrum
        # The run's own 0-0 transition, when the caller knows it: the band
        # maximum is looked for near it rather than anywhere in the file.
        self.band_origin_cm = band_origin_cm
        self.fit_y_default = fit_y_default
        self._y_manual = False
        self._band_note = ""
        # Which y axes this run can draw. A spectrum built by hand that carries
        # only an eps column still gets the three IR axes, so nothing that used
        # to have them loses them.
        self.quantities = tuple(getattr(spectrum, "quantities", ()) or ())
        if not self.quantities and any(
            getattr(peak, "epsilon", 0.0) > 0.0 for peak in spectrum.peaks
        ):
            self.quantities = (
                spectra.IR_INTENSITY, spectra.IR_ABSORPTION,
                spectra.IR_TRANSMITTANCE,
            )
        self.is_ir = bool(self.quantities)
        # A plot that is not a broadened spectrum at all: an isotope pattern or
        # a set of populations is sticks, and a curve ORCA itself broadened has
        # no line shape of ours to apply.
        self.sticks_only = sticks_only
        self.fixed_curve = fixed_curve
        self.fixed_caption = fixed_caption
        # Every column of the file the curve came from, when the caller has
        # them: the CSV export then writes all of them, not just what is drawn.
        self.fixed_columns = list(fixed_columns or ())
        self.elements = list(elements)
        self.references = dict(references or {})
        self.builder = builder
        self.shieldings = shieldings
        self.element = self.elements[0] if self.elements else ""

        layout = QVBoxLayout(self)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Line shape"))
        self.function_box = QComboBox()
        self.function_box.addItems(list(FUNCTIONS))
        controls.addWidget(self.function_box)

        controls.addSpacing(10)
        self.fwhm_label = QLabel(
            "FWHM (ppm)" if "ppm" in spectrum.x_label else "FWHM (cm**-1)"
        )
        controls.addWidget(self.fwhm_label)
        self.fwhm_spin = QDoubleSpinBox()
        self.fwhm_spin.setRange(0.001, 500.0)
        self.fwhm_spin.setDecimals(3)
        self.fwhm_spin.setSingleStep(1.0)
        self.fwhm_spin.setValue(spectrum.default_fwhm)
        controls.addWidget(self.fwhm_spin)

        controls.addSpacing(10)
        controls.addWidget(QLabel("Draw"))
        self.mode_box = QComboBox()
        self.mode_box.addItems(["Broadened curve", "Sticks"])
        controls.addWidget(self.mode_box)

        self.element_box = None
        self.reference_spin = None
        if self.builder is not None and self.elements:
            controls.addSpacing(14)
            controls.addWidget(QLabel("Element"))
            self.element_box = QComboBox()
            self.element_box.addItems(self.elements)
            controls.addWidget(self.element_box)
            controls.addSpacing(10)
            controls.addWidget(QLabel("Reference (ppm)"))
            # A text box, not a spinner: an element with no published TMS value
            # has to be able to be empty, so the window can refuse to plot.
            self.reference_spin = QLineEdit()
            self.reference_spin.setFixedWidth(110)
            self.reference_spin.setPlaceholderText("not set")
            self.reference_spin.setToolTip(
                "The reference shielding in ppm. The shift plotted is this value "
                "minus the shielding ORCA printed."
            )
            self.reference_spin.setText(self.reference_text(self.element))
            controls.addWidget(self.reference_spin)
        controls.addStretch(1)
        layout.addLayout(controls)

        # The IR window gets a second row: what the y axis shows, and the two
        # numbers Beer-Lambert needs when it is transmittance.
        self.quantity_box = None
        self.factor_spin = None
        self.concentration_spin = None
        self.path_spin = None
        self.xmin_spin = None
        self.xmax_spin = None
        self.missing_note = None
        if self.is_ir:
            axis_row = QHBoxLayout()
            axis_row.addWidget(QLabel("Y axis"))
            self.quantity_box = QComboBox()
            missing: list[str] = []
            for key, label in spectra.IR_QUANTITIES:
                if key in self.quantities:
                    self.quantity_box.addItem(label, key)
                    continue
                # Shown but not pickable: the axis this run cannot draw is
                # named here with the table it is missing, rather than being
                # offered and drawing an empty plot.
                self.quantity_box.addItem(f"{label} (not in this output)", key)
                item = self.quantity_box.model().item(self.quantity_box.count() - 1)
                if item is not None:
                    item.setEnabled(False)
                    item.setToolTip(spectra.NO_TABLE[key])
                if spectra.NO_TABLE[key] not in missing:
                    missing.append(spectra.NO_TABLE[key])
            self.quantity_box.setCurrentIndex(next(
                (index for index, (key, _label) in enumerate(spectra.IR_QUANTITIES)
                 if key in self.quantities), 0))
            axis_row.addWidget(self.quantity_box)
            if missing:
                self.quantity_box.setToolTip(" ".join(missing))

            axis_row.addSpacing(10)
            self.factor_label = QLabel("eps factor")
            axis_row.addWidget(self.factor_label)
            self.factor_spin = QDoubleSpinBox()
            self.factor_spin.setDecimals(4)
            self.factor_spin.setRange(0.0001, 1.0e6)
            self.factor_spin.setValue(1.0)
            self.factor_spin.setToolTip(
                "Multiplies ORCA's eps column before it is drawn. 1 means ORCA's "
                "own numbers, unconverted."
            )
            axis_row.addWidget(self.factor_spin)

            axis_row.addSpacing(10)
            self.concentration_label = QLabel("c (mol/L)")
            axis_row.addWidget(self.concentration_label)
            self.concentration_spin = QDoubleSpinBox()
            self.concentration_spin.setDecimals(3)
            self.concentration_spin.setRange(0.0001, 100.0)
            self.concentration_spin.setValue(spectra.DEFAULT_CONCENTRATION)
            axis_row.addWidget(self.concentration_spin)
            self.path_label = QLabel("l (cm)")
            axis_row.addWidget(self.path_label)
            self.path_spin = QDoubleSpinBox()
            self.path_spin.setDecimals(2)
            self.path_spin.setRange(0.001, 1000.0)
            self.path_spin.setValue(spectra.DEFAULT_PATH_CM)
            axis_row.addWidget(self.path_spin)

            axis_row.addSpacing(14)
            axis_row.addWidget(QLabel("x from"))
            self.xmin_spin = QDoubleSpinBox()
            self.xmin_spin.setDecimals(1)
            self.xmin_spin.setRange(-1000.0, 10000.0)
            self.xmin_spin.setValue(spectrum.x_range[0])
            axis_row.addWidget(self.xmin_spin)
            axis_row.addWidget(QLabel("to"))
            self.xmax_spin = QDoubleSpinBox()
            self.xmax_spin.setDecimals(1)
            self.xmax_spin.setRange(-1000.0, 10000.0)
            self.xmax_spin.setValue(spectrum.x_range[1])
            axis_row.addWidget(self.xmax_spin)
            axis_row.addStretch(1)
            layout.addLayout(axis_row)
            if missing:
                # The same reason in plain words under the controls, so it is
                # read without hovering anything.
                self.missing_note = QLabel(" ".join(missing))
                self.missing_note.setWordWrap(True)
                self.missing_note.setObjectName("summaryNote")
                layout.addWidget(self.missing_note)

            self.quantity_box.currentIndexChanged.connect(self.apply_settings)
            self.factor_spin.valueChanged.connect(self.apply_settings)
            self.concentration_spin.valueChanged.connect(self.apply_settings)
            self.path_spin.valueChanged.connect(self.apply_settings)
            self.xmin_spin.valueChanged.connect(self.apply_settings)
            self.xmax_spin.valueChanged.connect(self.apply_settings)

        if self.builder is not None:
            how_to = QLabel(TMS_NOTE)
            how_to.setWordWrap(True)
            how_to.setObjectName("summaryNote")
            layout.addWidget(how_to)

        self.plot = SpectrumPlot(self.spectrum)
        if self.fixed_curve is not None:
            self.plot.curve = self.fixed_curve
            self.plot.curve_fixed = True
            self.plot.recompute()
        layout.addWidget(self.plot, 1)

        buttons = QHBoxLayout()
        self.png_button = QPushButton("Save PNG…")
        self.csv_button = QPushButton("Save CSV…")
        close_button = QPushButton("Close")
        buttons.addWidget(self.png_button)
        buttons.addWidget(self.csv_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.png_button.clicked.connect(self.save_png)
        self.csv_button.clicked.connect(self.save_csv)
        close_button.clicked.connect(self.accept)
        self.function_box.currentTextChanged.connect(self.apply_settings)
        self.fwhm_spin.valueChanged.connect(self.apply_settings)
        self.mode_box.currentIndexChanged.connect(self.apply_settings)
        if self.element_box is not None:
            self.element_box.currentTextChanged.connect(self.choose_element)
            self.reference_spin.textChanged.connect(self.change_reference)
        if self.sticks_only:
            self.mode_box.setCurrentText("Sticks")
            self.mode_box.setEnabled(False)
            self.mode_box.setToolTip(
                "Drawn as sticks: these are discrete peaks, not a spectrum with a "
                "line shape to choose."
            )
            # Hidden rather than greyed: a line shape and a width have no
            # meaning for an isotope pattern, and an empty control invites a
            # click that would do nothing.
            self.function_box.setEnabled(False)
            self.function_box.hide()
            self.fwhm_spin.setEnabled(False)
            self.fwhm_spin.hide()
            self.fwhm_label.hide()
            for widget in self.findChildren(QLabel):
                if widget.text() == "Line shape":
                    widget.hide()
        if self.fixed_curve is not None:
            self.function_box.setEnabled(False)
            self.fwhm_spin.setEnabled(False)
            self.mode_box.setEnabled(False)
            if self.fixed_caption:
                self.setWindowTitle(self.spectrum.title)
            # Greyed controls with no words beside them invite a click that
            # does nothing, so the reason sits under them in plain text.
            fixed_note = QLabel(
                "The curve is ORCA's own spectrum file, already broadened with "
                "the line shape and width from the input (LINES, LINEW), so the "
                "line-shape, FWHM and Draw controls are off."
            )
            fixed_note.setWordWrap(True)
            fixed_note.setObjectName("summaryNote")
            layout.insertWidget(1, fixed_note)
        # A curve ORCA wrote can span far more than the band of interest: its
        # vibronic grid runs from about 10800 to 173000 cm**-1, so a band at
        # 42200 would be a sliver. These boxes narrow the axis, and one click
        # puts the whole file back.
        self.xmin_box = None
        self.xmax_box = None
        self.full_range_button = None
        self.range_note = None
        if self.fixed_curve is not None and self.fixed_curve[0]:
            xs, ys = self.fixed_curve
            low, high = min(xs), max(xs)
            start, stop = self.default_window(xs, ys, low, high)
            row = QHBoxLayout()
            row.addWidget(QLabel("x from"))
            self.xmin_box = QDoubleSpinBox()
            self.xmin_box.setDecimals(1)
            self.xmin_box.setRange(low, high)
            self.xmin_box.setValue(start)
            row.addWidget(self.xmin_box)
            row.addWidget(QLabel("to"))
            self.xmax_box = QDoubleSpinBox()
            self.xmax_box.setDecimals(1)
            self.xmax_box.setRange(low, high)
            self.xmax_box.setValue(stop)
            row.addWidget(self.xmax_box)
            self.full_range_button = QPushButton("Full range")
            self.full_range_button.setToolTip(
                f"Draw the whole file: {low:.0f} to {high:.0f}."
            )
            self.full_range_button.clicked.connect(self.show_full_range)
            row.addWidget(self.full_range_button)
            self.range_note = QLabel("")
            self.range_note.setObjectName("summaryNote")
            row.addSpacing(10)
            row.addWidget(self.range_note, 1)
            layout.insertWidget(1, self._row_widget(row))
            self.xmin_box.valueChanged.connect(self.apply_settings)
            self.xmax_box.valueChanged.connect(self.apply_settings)
            # The y axis: by hand, or fitted to what the x window holds. An
            # axis that always starts at zero draws a nearly flat window flat.
            y_row = QHBoxLayout()
            y_row.addWidget(QLabel("y from"))
            self.ymin_box = QDoubleSpinBox()
            self.ymax_box = QDoubleSpinBox()
            for box in (self.ymin_box, self.ymax_box):
                box.setDecimals(6)
                box.setRange(-1e9, 1e9)
            self.ymin_box.setValue(0.0)
            self.ymax_box.setValue(max(ys) if ys else 1.0)
            self.ymin_box.valueChanged.connect(self.apply_y_window)
            self.ymax_box.valueChanged.connect(self.apply_y_window)
            y_row.addWidget(self.ymin_box)
            y_row.addWidget(QLabel("to"))
            y_row.addWidget(self.ymax_box)
            self.y_auto_button = QPushButton("Auto")
            self.y_auto_button.setToolTip(
                "Let the window choose the y range again: fitted to the visible "
                "data when that switch is on, from zero otherwise."
            )
            self.y_auto_button.clicked.connect(self.reset_y_range)
            y_row.addWidget(self.y_auto_button)
            self.fit_y_box = QCheckBox("Fit y to the visible data")
            self.fit_y_box.setChecked(bool(self.fit_y_default))
            self.fit_y_box.setToolTip(
                "Fit the y axis to the data inside the x window instead of "
                "starting at zero, so a nearly flat window shows its shape."
            )
            self.fit_y_box.toggled.connect(self.apply_settings)
            y_row.addWidget(self.fit_y_box)
            self.log_y_box = QCheckBox("Log intensity")
            self.log_y_box.setToolTip(
                "Draw the intensity on a log scale, for a spectrum with a band "
                "and a long tail. Values at or below the floor are drawn at it, "
                "and the caption says so."
            )
            self.log_y_box.toggled.connect(self.apply_settings)
            y_row.addWidget(self.log_y_box)
            y_row.addStretch(1)
            layout.insertWidget(1, self._row_widget(y_row))
        # One switch per trace in the file, so any of them can be hidden. The
        # curves share the axes and each keeps its own colour and legend entry.
        self.series_boxes = []
        if self.fixed_columns and len(self.fixed_columns) > 1:
            series_row = QHBoxLayout()
            series_row.addWidget(QLabel("Draw"))
            for index, (name, _values) in enumerate(self.fixed_columns[1:]):
                box = QCheckBox(name)
                box.setChecked(True)
                box.setToolTip(f"Draw the {name} column of the file.")
                box.toggled.connect(self.apply_series)
                series_row.addWidget(box)
                self.series_boxes.append(box)
            series_row.addStretch(1)
            layout.insertWidget(1, self._row_widget(series_row))
        self.build_series()
        self.apply_settings()
        if self.builder is not None:
            self.rebuild()

    # -- the x window on a curve ORCA wrote ----------------------------
    def _row_widget(self, row):
        from PySide6.QtWidgets import QWidget
        holder = QWidget()
        holder.setLayout(row)
        return holder

    def axis_unit(self) -> str:
        """The unit the file's axis carries, from the axis title."""
        label = self.spectrum.x_label.lower()
        if "nm" in label:
            return "nm"
        if "ev" in label:
            return "eV"
        return "cm**-1"

    def default_window(self, xs, ys, low: float, high: float):
        """A window around the band, for a curve that spans a grid.

        The band is the peak band_peak finds - a local maximum near the run's
        own 0-0 transition, never the edge of ORCA's grid - and the window is
        five per cent of the range either side of it, never narrower than 2000
        of whatever unit the axis carries, and never outside the file's own
        range. When the file holds no peak at all, the whole range is drawn and
        the note says why: opening on an edge would show a flat line.
        """
        band, reason = orca_parser.band_peak(
            xs, ys, self.axis_unit(), self.band_origin_cm
        )
        if band is None:
            self._band_note = reason
            return low, high
        self._band_note = ""
        peak = band.cm if self.axis_unit() != "nm" else band.nm
        half = max(2000.0, 0.05 * (high - low))
        start = max(low, peak - half)
        stop = min(high, peak + half)
        if stop - start < 1e-9:
            start, stop = low, high
        return start, stop

    def build_series(self) -> None:
        """The file's columns after the abscissa, as traces of their own."""
        if not self.fixed_columns or len(self.fixed_columns) < 2:
            return
        xs = list(self.fixed_columns[0][1])
        series = []
        for index, (name, values) in enumerate(self.fixed_columns[1:]):
            colour = SERIES_COLOURS[index % len(SERIES_COLOURS)]
            visible = True
            if index < len(self.series_boxes):
                visible = self.series_boxes[index].isChecked()
            series.append({
                "label": name, "xs": xs, "ys": list(values),
                "colour": colour, "visible": visible,
            })
        self.plot.series = series

    def apply_series(self, *_args) -> None:
        self.build_series()
        self.plot.recompute()

    def apply_y_window(self) -> None:
        """A y range typed by hand: the plot keeps it until Auto is pressed."""
        self._y_manual = True
        low, high = self.ymin_box.value(), self.ymax_box.value()
        if high <= low:
            high = low + 1.0
            self.ymax_box.blockSignals(True)
            self.ymax_box.setValue(high)
            self.ymax_box.blockSignals(False)
        self.plot.y_range = (low, high)
        self.plot.update()

    def reset_y_range(self) -> None:
        """Back to the automatic range, fitted or from zero."""
        self._y_manual = False
        self.plot.y_range = None
        self.apply_settings()

    def apply_y_settings(self) -> None:
        """The fit and log switches, unless a range has been typed by hand."""
        self.plot.y_mode = "fit" if self.fit_y_box.isChecked() else "zero"
        self.plot.log_y = self.log_y_box.isChecked()
        if not self._y_manual:
            self.plot.y_range = None
        self.plot.update()

    def show_full_range(self) -> None:
        if self.xmin_box is None or self.xmax_box is None:
            return
        xs = self.fixed_curve[0]
        low, high = min(xs), max(xs)
        for box, value in ((self.xmin_box, low), (self.xmax_box, high)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)
        self.apply_settings()

    def apply_x_window(self) -> None:
        """Hand the boxes' window to the plot, or the whole range when it is all."""
        if self.xmin_box is None or self.xmax_box is None:
            return
        xs = self.fixed_curve[0]
        low, high = min(xs), max(xs)
        start, stop = self.xmin_box.value(), self.xmax_box.value()
        if stop <= start:
            stop = min(high, start + 1.0)
        self.plot.x_window = (start, stop)
        if self._band_note and self.range_note is not None:
            self.range_note.setText(self._band_note)
            self.plot.recompute()
            return
        if self.range_note is not None:
            shown = stop - start
            whole = high - low
            self.range_note.setText(
                f"Showing {start:.0f} to {stop:.0f} of {low:.0f} to {high:.0f} "
                f"({100.0 * shown / whole:.1f}% of the file)."
                if whole > 0 else ""
            )
        self.plot.recompute()

    # -- controls ------------------------------------------------------
    def apply_settings(self, *_args) -> None:
        sticks = self.mode_box.currentText() == "Sticks"
        if self.is_ir:
            self.apply_ir()
            return
        if self.fixed_curve is not None:
            # The curve is what ORCA wrote; re-broadening it would be a second
            # width applied to one already applied. The x window is ours.
            if hasattr(self, "fit_y_box"):
                self.apply_y_settings()
            self.plot.curve = self.fixed_curve
            self.plot.set_settings(self.function_box.currentText(),
                                   self.fwhm_spin.value(), self.sticks_only)
            self.apply_x_window()
            return
        self.plot.set_settings(self.function_box.currentText(), self.fwhm_spin.value(),
                               sticks)

    # -- the IR y axis -------------------------------------------------
    def quantity(self) -> str:
        if self.quantity_box is None:
            return spectra.IR_INTENSITY
        key = self.quantity_box.currentData() or spectra.IR_INTENSITY
        if key not in self.quantities:
            # A disabled entry cannot be picked in the list, but nothing here
            # relies on that: an axis this run cannot draw is refused, and the
            # box goes back to one it can.
            key = self.quantities[0] if self.quantities else spectra.IR_INTENSITY
            index = self.quantity_box.findData(key)
            if index >= 0:
                self.quantity_box.blockSignals(True)
                self.quantity_box.setCurrentIndex(index)
                self.quantity_box.blockSignals(False)
        return key

    def apply_ir(self) -> None:
        """Recompute the trace for the chosen y axis, range and settings."""
        quantity = self.quantity()
        transmittance = quantity == spectra.IR_TRANSMITTANCE
        for widget in (self.concentration_label, self.concentration_spin,
                       self.path_label, self.path_spin):
            widget.setVisible(transmittance)
        # The factor only means something once eps is on the axis, so both the
        # box and its label go away rather than sitting there doing nothing.
        # Raman activity is not an absorption, so it takes no factor either.
        scaled = quantity in (spectra.IR_ABSORPTION, spectra.IR_TRANSMITTANCE)
        self.factor_label.setVisible(scaled)
        self.factor_spin.setVisible(scaled)
        # Transmittance is not a sum of peak heights, so sticks make no sense
        # there and the control says why rather than drawing something wrong.
        self.mode_box.setEnabled(not transmittance)
        self.mode_box.setToolTip(
            "Transmittance is a continuous curve, so sticks are not offered here."
            if transmittance else ""
        )
        if transmittance and self.mode_box.currentText() == "Sticks":
            self.mode_box.setCurrentIndex(0)

        low = self.xmin_spin.value()
        high = self.xmax_spin.value()
        if high <= low:
            high = low + 1.0
            self.xmax_spin.blockSignals(True)
            self.xmax_spin.setValue(high)
            self.xmax_spin.blockSignals(False)

        base = dataclasses.replace(self.base_spectrum, x_range=(low, high))
        xs, ys, y_label, caption = spectra.ir_curve(
            base, self.function_box.currentText(), self.fwhm_spin.value(),
            quantity, self.concentration_spin.value(), self.path_spin.value(),
            factor=self.factor_spin.value(),
        )
        if quantity == spectra.IR_ABSORPTION:
            peaks = tuple(
                dataclasses.replace(peak, height=peak.epsilon * self.factor_spin.value())
                for peak in base.peaks
            )
        elif quantity == spectra.RAMAN_ACTIVITY:
            # Sticks are drawn from the peak height, so the Raman activity goes
            # there; the curve itself is broadened from the activity directly.
            peaks = tuple(
                dataclasses.replace(peak, height=peak.raman) for peak in base.peaks
            )
        else:
            peaks = base.peaks
        shown = dataclasses.replace(
            base, title=spectra.quantity_title(quantity), y_label=y_label,
            caption=caption, peaks=peaks,
        )
        self.spectrum = shown
        self.setWindowTitle(shown.title)
        self.plot.spectrum = shown
        self.plot.curve = (xs, ys)
        if transmittance and ys:
            # A transmittance trace sits near 100 per cent; a 0-100 axis would
            # flatten every band into a straight line.
            low_y = max(0.0, min(ys) - 5.0)
            self.plot.y_range = (low_y, 101.0)
        else:
            self.plot.y_range = None
        self.plot.set_settings(self.function_box.currentText(), self.fwhm_spin.value(),
                               self.mode_box.currentText() == "Sticks")

    def reference_text(self, element: str) -> str:
        value = self.references.get(element)
        return "" if value is None else f"{value:.4f}"

    def reference_value(self) -> float | None:
        text = self.reference_spin.text().strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    def choose_element(self, element: str) -> None:
        self.element = element
        self.reference_spin.blockSignals(True)
        self.reference_spin.setText(self.reference_text(element))
        self.reference_spin.blockSignals(False)
        self.rebuild()

    def change_reference(self, _text: str) -> None:
        self.references[self.element] = self.reference_value()
        self.rebuild()

    def rebuild(self) -> None:
        if self.builder is None:
            return
        reference = self.reference_value()
        self.references[self.element] = reference
        spectrum = self.builder(self.element, reference)
        if spectrum is None:
            self.plot.message = NO_REFERENCE_MESSAGE.format(element=self.element)
            self.plot.update()
            return
        self.plot.message = ""
        self.spectrum = spectrum
        self.plot.spectrum = spectrum
        self.plot.recompute()
        self.setWindowTitle(spectrum.title)

    # -- export --------------------------------------------------------
    def default_stem(self) -> str:
        return self.spectrum.title.replace(" ", "_").replace("/", "-").lower()

    def save_png(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the plot as PNG", f"{self.default_stem()}.png", "PNG image (*.png)"
        )
        if not path:
            return
        image = self.plot.grab()
        if not image.save(path, "PNG"):
            QMessageBox.warning(self, "Not saved", f"The image could not be written to {path}.")

    def save_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the plotted points as CSV", f"{self.default_stem()}.csv",
            "CSV file (*.csv)"
        )
        if not path:
            return
        if self.fixed_columns:
            # ORCA's own file has four columns and the window says so; the CSV
            # carries all of them, with the names they have in the file, so the
            # FC and HT parts are his as data and not only as a picture.
            text = csv_table_text(self.fixed_columns)
        else:
            text = csv_text(self.plot.xs, self.plot.ys, self.spectrum.x_label,
                            self.spectrum.y_label)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
