"""The window that shows one Output analysis view."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import analysis, parser as orca_parser, spectra
from .analysis import AnalysisSection
from .orbital_window import OrbitalWindow
from .spectrum_window import SpectrumWindow


class _Item(QTableWidgetItem):
    """A cell that sorts as a number when it holds one, as text otherwise."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)
        try:
            self.number: float | None = float(text)
        except (TypeError, ValueError):
            self.number = None

    def __lt__(self, other) -> bool:
        other_number = getattr(other, "number", None)
        if self.number is not None and other_number is not None:
            return self.number < other_number
        return self.text() < other.text()


def _item(text: str) -> QTableWidgetItem:
    return _Item(text)


def _table(headers, rows) -> QTableWidget:
    table = QTableWidget(len(rows), len(headers))
    table.setHorizontalHeaderLabels(list(headers))
    # fill first, then switch sorting on: sorting while the cells are being
    # inserted re-enters the comparison and takes the process down
    table.setSortingEnabled(False)
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            table.setItem(row_index, column, _item(value))
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.verticalHeader().setVisible(False)
    # Numeric first columns (orbitals, modes, states) read best in order; a
    # table of labelled rows keeps the order the output printed them in.
    numeric = all(
        isinstance(table.item(row, 0), _Item) and table.item(row, 0).number is not None
        for row in range(table.rowCount())
    )
    if numeric:
        table.setSortingEnabled(True)
        table.sortItems(0, Qt.SortOrder.AscendingOrder)
    else:
        table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        table.setSortingEnabled(True)
    # widths last: the sort indicator takes room in the header, and measuring
    # before it appears leaves the first column too narrow
    table.resizeColumnsToContents()
    table.horizontalHeader().setMinimumSectionSize(70)
    return table


class AnalysisDialog(QDialog):
    """One analysis view: a sortable table, or the reason there is none."""

    def __init__(self, section: AnalysisSection, parent=None, *,
                 output_path: str | None = None, orca_path: str | None = None,
                 bridge=None, output_text: str = "") -> None:
        super().__init__(parent)
        self.section = section
        self.output_path = output_path
        self.orca_path = orca_path
        self.output_text = output_text or ""
        self.bridge = bridge
        self.orbital_window = None
        self.orbital_button = None
        self.orbital_message = None
        self.spectrum_button = None
        self.setWindowTitle(section.title)
        self.resize(820, 600)

        layout = QVBoxLayout(self)
        heading = QLabel(section.title)
        heading.setObjectName("analysisHeading")
        layout.addWidget(heading)

        if not section.present:
            # Say what is missing and which job type produces it. An empty
            # table here would look like a bug in the window.
            message = QLabel(section.missing)
            message.setWordWrap(True)
            message.setObjectName("analysisMissing")
            layout.addWidget(message)
            self.tables: list[QTableWidget] = []
            self.adjustSize()
            return

        self.tables = []
        if section.spectrum_kind:
            button_row = QHBoxLayout()
            self.spectrum_button = QPushButton("Draw spectrum")
            self.spectrum_button.setToolTip(
                "Plot the peaks from this run, with a line shape and a line width "
                "you can change."
            )
            self.spectrum_button.clicked.connect(self.draw_spectrum)
            button_row.addWidget(self.spectrum_button)
            button_row.addStretch(1)
            layout.addLayout(button_row)
            # Says why there is nothing to draw, in the window itself rather
            # than in a popup that disappears.
            self.spectrum_message = QLabel("")
            self.spectrum_message.setWordWrap(True)
            self.spectrum_message.setObjectName("analysisMissing")
            self.spectrum_message.hide()
            layout.addWidget(self.spectrum_message)
        if section.key == analysis.MO_ENERGY and section.orbital_payload:
            orbital_row = QHBoxLayout()
            self.orbital_button = QPushButton("Draw HOMO and LUMO")
            self.orbital_button.setToolTip(
                "Write a cube for each of the two orbitals the table marks, with "
                "ORCA's orca_plot, and have Avogadro draw the isosurfaces."
            )
            self.orbital_button.clicked.connect(self.draw_orbitals)
            orbital_row.addWidget(self.orbital_button)
            orbital_row.addStretch(1)
            layout.addLayout(orbital_row)
            self.orbital_message = QLabel("")
            self.orbital_message.setWordWrap(True)
            self.orbital_message.setObjectName("analysisMissing")
            self.orbital_message.hide()
            layout.addWidget(self.orbital_message)

        if section.rows:
            self.tables.append(_table(section.headers, section.rows))
            layout.addWidget(self.tables[-1], 1)
        if section.second_rows:
            second_heading = QLabel(section.second_title)
            second_heading.setObjectName("analysisHeading")
            layout.addWidget(second_heading)
            self.tables.append(_table(section.second_headers, section.second_rows))
            layout.addWidget(self.tables[-1], 1)
        if section.note:
            note = QLabel(section.note)
            note.setWordWrap(True)
            note.setObjectName("summaryNote")
            layout.addWidget(note)

    # -- the plot ------------------------------------------------------
    def make_spectrum_window(self):
        """The plot window, or None with the reason already shown to the user.

        Kept apart from draw_spectrum so a test can build the window without
        starting a modal event loop.
        """
        section = self.section
        if section.spectrum_kind == "ir":
            frequencies, ir_modes, raman_modes = section.spectrum_payload
            spectrum = spectra.ir_spectrum(frequencies, ir_modes, raman_modes)
            if spectrum is None:
                self.no_spectrum_reason = (
                    "This run has frequencies but no intensity column: ORCA "
                    "printed no IR SPECTRUM table and no RAMAN SPECTRUM table, so "
                    "there is nothing to draw. A Frequency job without Raman "
                    "gives you the wavenumbers only."
                )
                self.spectrum_message.setText(self.no_spectrum_reason)
                self.spectrum_message.show()
                return None
            return SpectrumWindow(spectrum, self)

        if section.spectrum_kind == "nmr":
            shieldings, references = section.spectrum_payload
            elements = sorted({row.element for row in shieldings})
            if not elements:
                return None

            def build(element: str, reference: float):
                return spectra.nmr_spectrum(shieldings, element, reference)

            first = elements[0]
            return SpectrumWindow(
                build(first, references.get(first, 0.0)), self,
                elements=elements, references=references, builder=build,
                shieldings=shieldings,
            )
        return None

    # -- the orbitals --------------------------------------------------
    def make_orbital_window(self):
        """The HOMO/LUMO window, or None with the reason already shown."""
        payload = self.section.orbital_payload
        if not payload:
            self.orbital_message.setText(
                "This output printed no orbital energies, so there is no HOMO or "
                "LUMO to draw."
            )
            self.orbital_message.show()
            return None
        homo, lumo = payload
        return OrbitalWindow(
            homo, lumo, self.output_path, self.orca_path,
            bridge=self.bridge, parent=self,
            atoms=orca_parser.parse_cartesian_coordinates(self.output_text) or [],
            output_text=self.output_text,
        )

    def draw_orbitals(self) -> None:
        window = self.make_orbital_window()
        if window is not None:
            self.orbital_window = window
            window.draw()
            window.exec()

    def draw_spectrum(self) -> None:
        window = self.make_spectrum_window()
        if window is not None:
            self.spectrum_window = window
            window.exec()
