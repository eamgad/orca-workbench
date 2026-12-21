"""The window that draws a spectrum, with its broadening controls and export."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from .plot_widget import SpectrumPlot
from .spectra import (
    FUNCTIONS, DEFAULT_FWHM, NO_REFERENCE_MESSAGE, TMS_NOTE, Spectrum, csv_text,
)


class SpectrumWindow(QDialog):
    """A drawn spectrum, with the controls that change how it is drawn.

    For an NMR trace the window also carries one reference box per element,
    because ORCA prints absolute shieldings and the shift needs a reference.
    """

    def __init__(self, spectrum: Spectrum | None, parent=None, *, elements=(),
                 references=None, builder=None, shieldings=None) -> None:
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

        if self.builder is not None:
            how_to = QLabel(TMS_NOTE)
            how_to.setWordWrap(True)
            how_to.setObjectName("summaryNote")
            layout.addWidget(how_to)

        self.plot = SpectrumPlot(self.spectrum)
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
        self.apply_settings()
        if self.builder is not None:
            self.rebuild()

    # -- controls ------------------------------------------------------
    def apply_settings(self, *_args) -> None:
        sticks = self.mode_box.currentText() == "Sticks"
        self.plot.set_settings(self.function_box.currentText(), self.fwhm_spin.value(),
                               sticks)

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
        text = csv_text(self.plot.xs, self.plot.ys, self.spectrum.x_label,
                        self.spectrum.y_label)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
