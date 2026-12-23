"""The window that shows one Output analysis view."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from . import analysis, geometry, parser as orca_parser, spectra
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
                 output_path: str | None = None, orca_paths=(),
                 bridge=None, output_text: str = "",
                 load_geometry=None) -> None:
        super().__init__(parent)
        # A callable the conformer view uses to put one conformer's atoms into
        # the window, since GOAT writes the geometries to a file beside the log.
        self.load_geometry = load_geometry
        self.section = section
        # The plot payload the section carries; replaced when the conformer
        # temperature changes, without rebuilding the section.
        self.spectrum_payload = section.spectrum_payload
        self.note_label = None
        self.temperature_spin = None
        self.output_path = output_path
        self.orca_paths = list(orca_paths or [])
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
        if section.key == analysis.CONFORMERS and section.population_payload:
            # The populations depend on the temperature, and the one ORCA used
            # is not necessarily the one you want to read them at.
            temperature_row = QHBoxLayout()
            temperature_row.addWidget(QLabel("Boltzmann temperature (K)"))
            self.temperature_spin = QDoubleSpinBox()
            self.temperature_spin.setDecimals(2)
            self.temperature_spin.setRange(1.0, 2000.0)
            self.temperature_spin.setSingleStep(5.0)
            self.temperature_spin.setValue(section.temperature)
            self.temperature_spin.setToolTip(
                "The last column and the population plot are computed here at "
                "this temperature from ORCA's relative energies. ORCA's own "
                "columns stay at its ensemble temperature."
            )
            self.temperature_spin.valueChanged.connect(self.change_temperature)
            temperature_row.addWidget(self.temperature_spin)
            temperature_row.addStretch(1)
            layout.addLayout(temperature_row)

        if section.key == analysis.CONFORMERS and self.load_geometry is not None:
            row = QHBoxLayout()
            self.conformer_button = QPushButton("Load the selected conformer…")
            self.conformer_button.setToolTip(
                "Read that conformer's geometry from the ensemble file GOAT wrote "
                "beside the output, and put it in the atom table."
            )
            self.conformer_button.clicked.connect(self.load_conformer)
            row.addWidget(self.conformer_button)
            row.addStretch(1)
            layout.addLayout(row)
            self.conformer_message = QLabel("")
            self.conformer_message.setWordWrap(True)
            self.conformer_message.setObjectName("analysisMissing")
            self.conformer_message.hide()
            layout.addWidget(self.conformer_message)

        if section.file_kind == "esd_spectrum":
            row = QHBoxLayout()
            self.spectrum_file_button = QPushButton("Plot ORCA's spectrum file…")
            self.spectrum_file_button.setToolTip(
                "Read the spectrum ORCA wrote beside the output and plot it."
            )
            self.spectrum_file_button.clicked.connect(self.plot_spectrum_file)
            row.addWidget(self.spectrum_file_button)
            row.addStretch(1)
            layout.addLayout(row)
            self.spectrum_file_message = QLabel("")
            self.spectrum_file_message.setWordWrap(True)
            self.spectrum_file_message.setObjectName("analysisMissing")
            self.spectrum_file_message.hide()
            layout.addWidget(self.spectrum_file_message)
        if section.file_kind == "fukui":
            row = QHBoxLayout()
            self.fukui_button = QPushButton("Work out the Fukui indices…")
            self.fukui_button.setToolTip(
                "Choose the cation's and the anion's output files; the charges "
                "from this run are the neutral state."
            )
            self.fukui_button.clicked.connect(self.open_fukui)
            row.addWidget(self.fukui_button)
            row.addStretch(1)
            layout.addLayout(row)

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
            self.note_label = note

    # -- the conformer temperature -------------------------------------
    def change_temperature(self, value: float) -> None:
        """Recompute the Boltzmann column, the note and the plot at this T."""
        payload = self.section.population_payload
        if not payload or not self.tables:
            return
        indices, energies, degeneracies, ensemble = payload
        shares = analysis.boltzmann_populations(energies, degeneracies, value)
        table = self.tables[0]
        column = table.columnCount() - 1
        by_index = dict(zip(indices, shares))
        for row in range(table.rowCount()):
            key_item = table.item(row, 0)
            if key_item is None:
                continue
            try:
                index = int(key_item.text())
            except ValueError:
                continue
            share = by_index.get(index)
            item = table.item(row, column)
            if share is not None and item is not None:
                item.setText(f"{share:.2f}")
                item.number = float(f"{share:.2f}")
        header = table.horizontalHeaderItem(column)
        if header is not None:
            header.setText(f"Boltzmann % at {value:g} K")
        if self.note_label is not None:
            self.note_label.setText(
                analysis.conformer_note(ensemble, len(indices), value))
        self.spectrum_payload = analysis.conformer_spectrum(indices, shares, value)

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

        if section.spectrum_kind in ("mass", "conformers"):
            spectrum = self.spectrum_payload
            if spectrum is None or not spectrum.peaks:
                self.spectrum_message.setText(
                    "There is nothing to draw in this view."
                )
                self.spectrum_message.show()
                return None
            return SpectrumWindow(spectrum, self, sticks_only=True)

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
            homo, lumo, self.output_path, self.orca_paths,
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

    def spectrum_file_path(self) -> str:
        """Where ORCA wrote the spectrum, beside the output it belongs to."""
        name = self.section.file_name
        if os.path.isabs(name):
            return name
        folder = os.path.dirname(self.output_path) if self.output_path else ""
        return os.path.join(folder, name) if folder else name

    def make_spectrum_file_window(self):
        """The plot of ORCA's own spectrum file, or None with the reason shown."""
        path = self.spectrum_file_path()
        data = orca_parser.read_esd_spectrum(path)
        if data is None:
            self.spectrum_file_message.setText(
                f"The spectrum file could not be read: {path}. ORCA writes it "
                "beside the output when the ESD run finishes, so check that the "
                "file is still there."
            )
            self.spectrum_file_message.show()
            return None
        xs = data.columns[0]
        ys = data.columns[1] if len(data.columns) > 1 else [0.0] * len(xs)
        label = data.labels[1] if len(data.labels) > 1 else "intensity"
        unit = data.unit or "the unit ORCA wrote"
        spectrum = spectra.Spectrum(
            title="ESD vibronic spectrum",
            x_label=f"Energy ({unit})",
            y_label=label,
            peaks=(),
            x_range=(min(xs), max(xs)) if xs else (0.0, 1.0),
            caption=(
                f"ORCA's own spectrum file, {os.path.basename(path)}, plotted as it "
                "stands: the line shape and its width are the ones ORCA used "
                "(LINES and LINEW in the input), so no broadening is applied here."
                + (f" The file has {len(data.columns)} columns; the first is the "
                   "abscissa and the second is plotted."
                   if len(data.columns) > 2 else "")
            ),
        )
        return SpectrumWindow(spectrum, self, fixed_curve=(list(xs), list(ys)),
                              fixed_caption=spectrum.caption)

    def plot_spectrum_file(self) -> None:
        window = self.make_spectrum_file_window()
        if window is not None:
            self.spectrum_window = window
            window.exec()

    def ensemble_path(self) -> str:
        ensemble = orca_parser.parse_goat_ensemble(self.output_text)
        name = ensemble.ensemble_file if ensemble is not None else ""
        if not name:
            return ""
        if os.path.isabs(name):
            return name
        folder = os.path.dirname(self.output_path) if self.output_path else ""
        return os.path.join(folder, name) if folder else name

    def selected_row(self) -> int:
        if not self.tables:
            return 0
        rows = self.tables[0].selectionModel().selectedRows()
        return rows[0].row() if rows else 0

    def load_conformer(self) -> None:
        """Put the selected conformer's geometry into the window."""
        path = self.ensemble_path()
        if not path:
            self.conformer_message.setText(
                "ORCA did not name an ensemble file in this output, so there is "
                "nothing to load."
            )
            self.conformer_message.show()
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            self.conformer_message.setText(
                f"The ensemble file could not be read: {path} ({error})."
            )
            self.conformer_message.show()
            return
        records = [block for block in text.split("\n\n") if block.strip()]
        index = self.selected_row()
        if not 0 <= index < len(records):
            self.conformer_message.setText(
                f"The ensemble file holds {len(records)} conformers, so conformer "
                f"{index} is not in it."
            )
            self.conformer_message.show()
            return
        try:
            atoms = geometry.parse_geometry(records[index])
        except geometry.GeometryError as error:
            self.conformer_message.setText(
                f"That conformer could not be read as a geometry: {error}"
            )
            self.conformer_message.show()
            return
        self.load_geometry(atoms, f"conformer {index} of {os.path.basename(path)}")
        self.conformer_message.setText(
            f"Conformer {index} is in the atom table now, from "
            f"{os.path.basename(path)}."
        )
        self.conformer_message.show()

    def open_fukui(self) -> None:
        dialog = FukuiDialog(self.output_text, self.output_path, self)
        dialog.exec()

    def draw_spectrum(self) -> None:
        window = self.make_spectrum_window()
        if window is not None:
            self.spectrum_window = window
            window.exec()


class FukuiDialog(QDialog):
    """Condensed Fukui functions from three runs: neutral, cation and anion.

    This program holds one run at a time, so the other two states come from
    output files chosen here. The arithmetic is printed on the page, and the
    atom lists have to match exactly: three runs of different molecules would
    give numbers that look like Fukui indices and mean nothing.
    """

    def __init__(self, neutral_text: str, output_path: str | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.neutral_text = neutral_text or ""
        self.output_path = output_path
        self.cation_text = ""
        self.anion_text = ""
        self.cation_label = ""
        self.anion_label = ""
        self.cation_path = ""
        self.anion_path = ""
        # What each chosen file says its charge and multiplicity are, read when
        # it is chosen. None means the file does not state them.
        self.cation_state: tuple[int, int] | None = None
        self.anion_state: tuple[int, int] | None = None
        self.cation_candidates: list[dict] = []
        self.anion_candidates: list[dict] = ""
        self.setWindowTitle("Fukui Indices")
        self.resize(860, 640)

        layout = QVBoxLayout(self)
        heading = QLabel("Fukui Indices")
        heading.setObjectName("analysisHeading")
        layout.addWidget(heading)

        neutral = orca_parser.parse_mulliken_charges(self.neutral_text)
        if not neutral:
            message = QLabel(
                "This run has no MULLIKEN ATOMIC CHARGES table, so the neutral "
                "state has no charges and the indices cannot be worked out."
            )
            message.setWordWrap(True)
            message.setObjectName("analysisMissing")
            layout.addWidget(message)
            self.table = None
            self._add_close(layout)
            return
        self.neutral = neutral

        picker = QHBoxLayout()
        self.cation_button = QPushButton("Choose the cation output…")
        self.cation_button.clicked.connect(lambda: self.choose("cation"))
        self.anion_button = QPushButton("Choose the anion output…")
        self.anion_button.clicked.connect(lambda: self.choose("anion"))
        self.cation_box = QComboBox()
        self.cation_box.setPlaceholderText("Choose a cation candidate…")
        self.cation_box.hide()
        self.cation_box.activated.connect(
            lambda index: self.choose_candidate("cation", index))
        self.anion_box = QComboBox()
        self.anion_box.setPlaceholderText("Choose an anion candidate…")
        self.anion_box.hide()
        self.anion_box.activated.connect(
            lambda index: self.choose_candidate("anion", index))
        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.setToolTip(
            "Work the indices out from the three states chosen above."
        )
        self.calculate_button.setEnabled(False)
        self.calculate_button.clicked.connect(self.calculate)
        picker.addWidget(self.cation_button)
        picker.addWidget(self.cation_box)
        picker.addWidget(self.anion_button)
        picker.addWidget(self.anion_box)
        picker.addSpacing(12)
        picker.addWidget(self.calculate_button)
        picker.addStretch(1)
        layout.addLayout(picker)

        self.state_label = QLabel(
            "Neutral: the run in this window. Choose the cation (charge +1) and "
            "the anion (charge -1) outputs, then press Calculate."
        )
        self.state_label.setWordWrap(True)
        self.state_label.setObjectName("summaryNote")
        layout.addWidget(self.state_label)

        # What the folder search found, said whether or not it found anything.
        self.scan_message = QLabel("")
        self.scan_message.setWordWrap(True)
        self.scan_message.setObjectName("summaryNote")
        layout.addWidget(self.scan_message)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Atom", "Element", "q(N)", "q(N-1)", "q(N+1)", "f-", "f+", "f0"]
        )
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, 1)

        self.note = QLabel(
            "f- = q(N) - q(N-1) (electrophilic attack), f+ = q(N+1) - q(N) "
            "(nucleophilic attack), f0 = (f+ + f-)/2, all from Mulliken charges. "
            "The largest value in each of those three columns is marked with a "
            "yellow background; a tie marks every atom that shares it."
        )
        self.note.setWordWrap(True)
        self.note.setObjectName("summaryNote")
        layout.addWidget(self.note)
        self._add_close(layout)
        self.find_candidates()

    def _add_close(self, layout) -> None:
        buttons = QHBoxLayout()
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def choose(self, which: str) -> None:
        start = os.path.dirname(self.output_path) if self.output_path else ""
        path, _ = QFileDialog.getOpenFileName(
            self, f"Choose the {which} output", start,
            "ORCA output (*.out *.log);;All files (*)"
        )
        if not path:
            return
        self.load_state(which, path)

    def load_state(self, which: str, path: str) -> bool:
        """Read one state's output and remember what it says it is."""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            QMessageBox.warning(self, "Not read",
                                f"{path} could not be read: {error}")
            return False
        charges = orca_parser.parse_mulliken_charges(text)
        if not charges:
            # Say why, from the file itself, rather than sending him to open it:
            # a run that failed before the population analysis says so in its
            # own last lines.
            QMessageBox.warning(
                self, "No charges",
                f"{path} has no MULLIKEN ATOMIC CHARGES table, so it cannot be "
                f"the {which} state.\n\n"
                + orca_parser.diagnose_output(text)
            )
            self.state_label.setText(
                f"{os.path.basename(path)} has no Mulliken charges, so it is not "
                f"the {which} state. " + orca_parser.diagnose_output(text)
            )
            return False
        state = orca_parser.parse_charge_multiplicity(text)
        if which == "cation":
            self.cation_text = text
            self.cation_label = os.path.basename(path)
            self.cation_path = path
            self.cation_state = state
        else:
            self.anion_text = text
            self.anion_label = os.path.basename(path)
            self.anion_path = path
            self.anion_state = state
        # Choosing a file no longer computes anything: a table that fills the
        # moment a picker closes is a table nobody asked for, and when both
        # pickers defaulted to the file already open it filled with zeros.
        self.table.setRowCount(0)
        self.calculate_button.setEnabled(bool(self.cation_path and self.anion_path))
        self.update_state_line()
        return True

    def choose_candidate(self, which: str, index: int) -> None:
        box = self.cation_box if which == "cation" else self.anion_box
        path = box.itemData(index)
        if path:
            self.load_state(which, path)

    def charge_text(self, which: str) -> str:
        state = self.cation_state if which == "cation" else self.anion_state
        if state is None:
            return "charge not stated in this file"
        charge, multiplicity = state
        return f"charge {charge:+d}, multiplicity {multiplicity}"

    def update_state_line(self) -> None:
        chosen = []
        if self.cation_path:
            chosen.append(f"cation {self.cation_label} ({self.charge_text('cation')})")
        if self.anion_path:
            chosen.append(f"anion {self.anion_label} ({self.charge_text('anion')})")
        head = "Neutral: the run in this window."
        if not chosen:
            self.state_label.setText(
                head + " Choose the cation (charge +1) and the anion (charge -1) "
                "outputs, then press Calculate."
            )
        elif self.calculate_button.isEnabled():
            self.state_label.setText(head + " Chosen: " + " and ".join(chosen)
                                     + ". Press Calculate.")
        else:
            self.state_label.setText(head + " Chosen: " + " and ".join(chosen)
                                     + ". Choose the other state as well.")

    # -- finding the other two states in the same folder ---------------
    def find_candidates(self) -> None:
        """Look beside the neutral run for a +1 and a -1 output of this molecule.

        Only outputs whose own charge reads +1 or -1, and whose atoms match the
        neutral run's atom for atom, are offered: a different molecule sitting
        in the same folder is not a candidate for either state.
        """
        folder = (os.path.dirname(os.path.abspath(self.output_path))
                  if self.output_path else "")
        if not folder or not os.path.isdir(folder):
            self.scan_message.setText(
                "The neutral run has no file path, so there is no folder to "
                "search. Choose the cation and the anion by hand."
            )
            return
        symbols = [charge.symbol for charge in self.neutral]
        neutral_real = os.path.realpath(self.output_path)
        cations: list[dict] = []
        anions: list[dict] = []
        scanned = 0
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith(".out"):
                continue
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            if os.path.realpath(path) == neutral_real:
                continue
            scanned += 1
            if scanned > 200:
                break
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError:
                continue
            state = orca_parser.parse_charge_multiplicity(text)
            if state is None or state[0] not in (1, -1):
                continue
            charges = orca_parser.parse_mulliken_charges(text)
            if not charges or [charge.symbol for charge in charges] != symbols:
                continue
            entry = {"path": path, "label": name, "state": state, "text": text}
            (cations if state[0] == 1 else anions).append(entry)
        self.cation_candidates = cations
        self.anion_candidates = anions

        found = []
        if cations:
            found.append(f"{len(cations)} cation candidate(s)")
        if anions:
            found.append(f"{len(anions)} anion candidate(s)")
        where = os.path.basename(folder.rstrip(os.sep)) or folder

        if len(cations) == 1 and len(anions) == 1:
            self.load_state("cation", cations[0]["path"])
            self.load_state("anion", anions[0]["path"])
            self.scan_message.setText(
                f"Found both other states in {where}: cation "
                f"{cations[0]['label']} ({self.charge_text('cation')}) and anion "
                f"{anions[0]['label']} ({self.charge_text('anion')}). Check them "
                "and press Calculate."
            )
            return
        if cations or anions:
            self.fill_candidate_box(self.cation_box, cations)
            self.fill_candidate_box(self.anion_box, anions)
            self.scan_message.setText(
                f"Searched {where} for other outputs of this molecule and found "
                + " and ".join(found)
                + ". Choose one from each list, or choose a file by hand."
            )
            self.update_state_line()
            return
        self.scan_message.setText(
            f"Searched {where} for another output of this molecule: no file there "
            "reads charge +1 and none reads charge -1 with the same atoms, so the "
            "cation and the anion have to be chosen by hand."
        )

    def fill_candidate_box(self, box: QComboBox, candidates: list[dict]) -> None:
        box.clear()
        for entry in candidates:
            charge, multiplicity = entry["state"]
            box.addItem(f"{entry['label']} (charge {charge:+d}, multiplicity "
                        f"{multiplicity})", entry["path"])
        box.setVisible(bool(candidates))
        box.setCurrentIndex(-1)

    # -- the button -----------------------------------------------------
    def _same_file(self, first: str, second: str) -> bool:
        """Whether two chosen outputs are one file, by path or by content."""
        if not first or not second:
            return False
        try:
            if os.path.realpath(first) == os.path.realpath(second):
                return True
        except OSError:
            pass
        try:
            with open(first, "rb") as handle:
                first_bytes = handle.read()
            with open(second, "rb") as handle:
                second_bytes = handle.read()
        except OSError:
            return False
        return first_bytes == second_bytes

    def _same_charges(self, first, second) -> bool:
        if not first or not second or len(first) != len(second):
            return False
        return all(one.symbol == two.symbol
                   and round(one.charge, 6) == round(two.charge, 6)
                   for one, two in zip(first, second))

    def refusal(self) -> str:
        """Why the three states cannot give Fukui indices, or "" if they can."""
        if not self.cation_path or not self.anion_path:
            return ("Choose both the cation and the anion output first, then "
                    "press Calculate.")
        if self._same_file(self.cation_path, self.anion_path):
            return (f"The cation and the anion are the same file "
                    f"({self.anion_label}). One run cannot be both states, and "
                    "every f- and f+ would come out as zero. Choose two "
                    "different outputs.")
        if self.output_path and self._same_file(self.cation_path, self.output_path):
            return (f"The cation output is the file already open in the window "
                    f"({self.cation_label}), so the cation would be the neutral "
                    "run and every f- and f+ would come out as zero. Choose the "
                    "output of a run at charge +1.")
        if self.output_path and self._same_file(self.anion_path, self.output_path):
            return (f"The anion output is the file already open in the window "
                    f"({self.anion_label}), so the anion would be the neutral "
                    "run and every f- and f+ would come out as zero. Choose the "
                    "output of a run at charge -1.")
        if self.cation_state is not None and self.cation_state[0] != 1:
            return (f"The cation file reads charge {self.cation_state[0]:+d}, so "
                    "it is not the cation state. Choose the output of a run at "
                    "charge +1.")
        if self.anion_state is not None and self.anion_state[0] != -1:
            return (f"The anion file reads charge {self.anion_state[0]:+d}, so it "
                    "is not the anion state. Choose the output of a run at "
                    "charge -1.")
        neutral, cation, anion = self.states()
        if self._same_charges(neutral, cation) or self._same_charges(neutral, anion):
            return ("Two of the three runs print the same Mulliken charges, so "
                    "every Fukui index would be zero. Check that the cation and "
                    "the anion outputs really are runs at charge +1 and -1.")
        return ""

    def calculate(self) -> None:
        """The button: check the three states, then fill the table."""
        reason = self.refusal()
        if reason:
            self.table.setRowCount(0)
            self.state_label.setText(reason)
            return
        # The line above now names both files with their charges, so the search
        # note has done its job and would only repeat itself.
        self.scan_message.hide()
        self.update_table()

    def states(self):
        return (orca_parser.parse_mulliken_charges(self.neutral_text) or [],
                orca_parser.parse_mulliken_charges(self.cation_text) or [],
                orca_parser.parse_mulliken_charges(self.anion_text) or [])

    def update_table(self) -> None:
        if self.table is None:
            return
        neutral, cation, anion = self.states()
        if not cation or not anion:
            return
        symbols = [charge.symbol for charge in neutral]
        if ([charge.symbol for charge in cation] != symbols
                or [charge.symbol for charge in anion] != symbols):
            self.state_label.setText(
                "The three files do not hold the same atoms in the same order: "
                f"the neutral run has {len(neutral)} atoms, the cation "
                f"{len(cation)} and the anion {len(anion)}. Fukui indices need "
                "three runs of one molecule, so nothing is shown."
            )
            self.table.setRowCount(0)
            return
        self.state_label.setText(
            f"Calculated from three states. Neutral: the run in this window. "
            f"Cation: {self.cation_label} ({self.charge_text('cation')}). "
            f"Anion: {self.anion_label} ({self.charge_text('anion')})."
        )
        rows = []
        for index, (q0, q_minus, q_plus) in enumerate(
                zip(neutral, cation, anion)):
            f_minus = q0.charge - q_minus.charge
            f_plus = q_plus.charge - q0.charge
            rows.append((str(index), q0.symbol, f"{q0.charge:.6f}",
                         f"{q_minus.charge:.6f}", f"{q_plus.charge:.6f}",
                         f"{f_minus:.6f}", f"{f_plus:.6f}",
                         f"{(f_minus + f_plus) / 2.0:.6f}"))
        self.table.setRowCount(0)
        for row in rows:
            position = self.table.rowCount()
            self.table.insertRow(position)
            for column, text in enumerate(row):
                item = QTableWidgetItem(text)
                self.table.setItem(position, column, item)
        self.table.resizeColumnsToContents()
        for column in (5, 6, 7):
            values = []
            for position, row in enumerate(rows):
                try:
                    values.append((float(row[column]), position))
                except ValueError:
                    continue
            if not values:
                continue
            best = max(value for value, _position in values)
            marked_positions = {position for value, position in values
                                if value == best}
            for position in range(self.table.rowCount()):
                item = self.table.item(position, column)
                if position in marked_positions and item is not None:
                    # The whole window is bold, so the largest value is marked
                    # with a background rather than with a weight nobody could
                    # tell apart.
                    item.setBackground(QColor("#fff2b8"))
