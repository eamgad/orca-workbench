"""The window that shows one Output analysis view."""
from __future__ import annotations

import os
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import analysis, geometry, parser as orca_parser, spectra
from .analysis import AnalysisSection
from .orbital_window import OrbitalWindow
from .spectrum_window import SpectrumWindow


# A single-point ORCA output is a few hundred kilobytes. A file past this is
# not one, and the search skips it rather than reading it to find out.
LARGEST_READ = 64 * 1024 * 1024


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

    # A mode picked in the IR/Raman table, by its number as ORCA printed it.
    mode_chosen = Signal(int)

    def __init__(self, section: AnalysisSection, parent=None, *,
                 output_path: str | None = None, orca_paths=(),
                 bridge=None, output_text: str = "",
                 load_geometry=None, orbital_output_path: str | None = None) -> None:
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
        # Orbital data belongs to a run, never to a record: a chain record is
        # assembled from several runs and no run writes a .gbw named after it,
        # so the window is handed the step whose own .gbw sits beside its own
        # output instead of the record's path.
        self.orbital_output_path = orbital_output_path or output_path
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
        if section.key == analysis.IR_RAMAN and self.tables:
            # The table already lists every mode with its number and value, so
            # it is the list to pick from: no second list of modes anywhere.
            self.tables[0].itemSelectionChanged.connect(self.choose_mode)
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

    def choose_mode(self) -> None:
        """Tell the window which mode he picked, by the number in the first column."""
        if not self.tables:
            return
        table = self.tables[0]
        model = table.selectionModel()
        rows = model.selectedRows() if model is not None else []
        if not rows:
            return
        item = table.item(rows[0].row(), 0)
        if item is None:
            return
        try:
            mode = int(item.text())
        except ValueError:
            return
        self.mode_chosen.emit(mode)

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
            homo, lumo, self.orbital_output_path, self.orca_paths,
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
        if len(data.columns) > 2:
            # Several traces share the axes now: the axis is plain intensity and
            # the legend names each trace, so the axis title stays short enough
            # not to run over the tick numbers.
            label = "intensity"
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
                + (f" The file has {len(data.columns)} columns: the first is the "
                   "abscissa, and the other "
                   f"{len(data.columns) - 1} are drawn, each named in the legend "
                   "and each with its own switch."
                   if len(data.columns) > 2 else "")
            ),
        )
        # Every column of the file, named as the file names it but without the
        # unit in brackets: the CSV then carries Energy, TotalSpectrum,
        # IntensityFC and IntensityHT, every row, not only the two drawn.
        columns = []
        for index, values in enumerate(data.columns):
            label_text = (data.labels[index] if index < len(data.labels)
                          else f"column {index + 1}")
            cleaned = re.sub(r"\(.*?\)", "", label_text).strip()
            columns.append((cleaned or f"column {index + 1}", list(values)))
        # The run's own 0-0 transition, so the window opens on the band rather
        # than on whatever edge of ORCA's grid happens to hold the largest
        # number, and so y is fitted to the band instead of starting at zero.
        states = orca_parser.parse_tddft_states(self.output_text) or []
        origin_cm = states[0].energy_cm if states else 0.0
        return SpectrumWindow(spectrum, self, fixed_curve=(list(xs), list(ys)),
                              fixed_caption=spectrum.caption,
                              fixed_columns=columns,
                              band_origin_cm=origin_cm, fit_y_default=True)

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

    All three states come from output files: the run in the window is one of
    them, and the folder beside it is searched for the other two and for a
    charge 0 run to use as the neutral when the run in the window is not one.
    Every state is named on the line above the table and every one is a list he
    can click, so nothing is used without being shown. The arithmetic is printed
    on the page, and the atom lists have to match exactly: three runs of
    different molecules would give numbers that look like Fukui indices and mean
    nothing.
    """

    def __init__(self, neutral_text: str, output_path: str | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.neutral_text = neutral_text or ""
        self.output_path = output_path
        # The run in the window is the neutral until another charge 0 output in
        # the folder is found or chosen; then this names the file in use.
        self.neutral_label = os.path.basename(output_path) if output_path else ""
        self.neutral_path = output_path or ""
        self.neutral_state = orca_parser.parse_charge_multiplicity(self.neutral_text)
        self.neutral_candidates: list[dict] = []
        self._scanning = False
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
        self.neutral_button = QPushButton("Choose the neutral output…")
        self.neutral_button.clicked.connect(lambda: self.choose("neutral"))
        self.cation_button = QPushButton("Choose the cation output…")
        self.cation_button.clicked.connect(lambda: self.choose("cation"))
        self.anion_button = QPushButton("Choose the anion output…")
        self.anion_button.clicked.connect(lambda: self.choose("anion"))
        # A list, not a drop-down: the candidates are on the page, so choosing
        # one is a click on a visible row. A popup that fails to appear leaves
        # nothing to click, and a folder search that found two files deserves a
        # control that shows them rather than one that hides them.
        self.neutral_box = self._candidate_list("neutral")
        self.cation_box = self._candidate_list("cation")
        self.anion_box = self._candidate_list("anion")
        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.setToolTip(
            "Work the indices out from the three states chosen above."
        )
        self.calculate_button.setEnabled(False)
        self.calculate_button.clicked.connect(self.calculate)
        picker.addWidget(self.neutral_button)
        picker.addWidget(self.cation_button)
        picker.addWidget(self.anion_button)
        picker.addSpacing(12)
        picker.addWidget(self.calculate_button)
        picker.addStretch(1)
        layout.addLayout(picker)
        # The candidates get their own row, one list per side, so a file name
        # with its charge and multiplicity is readable in full.
        candidates = QHBoxLayout()
        candidates.addWidget(self.neutral_box, 1)
        candidates.addWidget(self.cation_box, 1)
        candidates.addWidget(self.anion_box, 1)
        layout.addLayout(candidates)

        self.state_label = QLabel(
            "Neutral: the run in this window. Choose the cation (charge +1) and "
            "the anion (charge -1) outputs, then press Calculate."
        )  # replaced by update_state_line once the folder has been searched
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
            # Whether the file is finished or half written decides the next
            # move: a half-written file wants the job re-run, a finished one
            # that printed no analysis wants another file.
            detail = (orca_parser.diagnose_output(text) + " "
                      + orca_parser.output_completeness(text).capitalize() + ".")
            QMessageBox.warning(
                self, "No charges",
                f"{path} has no MULLIKEN ATOMIC CHARGES table, so it cannot be "
                f"the {which} state.\n\n" + detail
            )
            self.state_label.setText(
                f"{os.path.basename(path)} has no Mulliken charges, so it is not "
                f"the {which} state. " + detail
            )
            return False
        state = orca_parser.parse_charge_multiplicity(text)
        if which == "neutral":
            self.neutral_text = text
            self.neutral_label = os.path.basename(path)
            self.neutral_path = path
            self.neutral_state = state
            self.neutral = charges
        elif which == "cation":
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
        self._mark_chosen(which)
        self.update_state_line()
        if which == "neutral" and state is not None and state[0] != 0:
            self.state_label.setText(
                self.state_label.text() + " "
                f"{os.path.basename(path)} states charge {state[0]:+d}, so it is "
                "not the neutral state and the indices cannot be measured from it."
            )
        if which == "neutral":
            # A different neutral is a different atom list, so the other two
            # lists are searched again against it.
            self.find_candidates()
        # Say it at the moment of choosing, not only when Calculate refuses: a
        # file whose atoms do not line up with this run can be loaded, but it
        # cannot give indices.
        chosen = orca_parser.parse_mulliken_charges(text) or []
        wanted = [charge.symbol for charge in self.neutral]
        if wanted and [charge.symbol for charge in chosen] != wanted:
            self.state_label.setText(
                self.state_label.text() + " "
                + f"{os.path.basename(path)} holds "
                f"{self._plural(len(chosen), 'atom')} where this run has "
                f"{len(wanted)}, so the indices cannot be worked out from it."
            )
        return True

    def _box(self, which: str):
        return {"neutral": self.neutral_box, "cation": self.cation_box,
                "anion": self.anion_box}[which]

    def _chosen_path(self, which: str) -> str:
        return {"neutral": self.neutral_path, "cation": self.cation_path,
                "anion": self.anion_path}[which]

    def _mark_chosen(self, which: str) -> None:
        """Mark the row of the file in use, so the list shows the choice."""
        box = self._box(which)
        path = self._chosen_path(which)
        for row in range(box.count()):
            if box.item(row).data(Qt.UserRole) == path:
                box.setCurrentRow(row)
                return
        box.setCurrentRow(-1)

    def choose_candidate(self, which: str, index: int) -> None:
        box = self._box(which)
        item = box.item(index)
        if item is None:
            return
        path = item.data(Qt.UserRole)
        if path:
            self.load_state(which, path)

    def charge_text(self, which: str) -> str:
        state = {"neutral": self.neutral_state, "cation": self.cation_state,
                 "anion": self.anion_state}[which]
        if state is None:
            return "charge not stated in this file"
        charge, multiplicity = state
        return f"charge {charge:+d}, multiplicity {multiplicity}"

    def update_state_line(self) -> None:
        """Name all three files, so no state is used without being named."""
        if self.neutral_path and os.path.realpath(self.neutral_path) != os.path.realpath(
                self.output_path or ""):
            head = (f"Neutral: {self.neutral_label} "
                    f"({self.charge_text('neutral')}).")
        elif self.neutral_label:
            head = (f"Neutral: the run in this window, {self.neutral_label} "
                    f"({self.charge_text('neutral')}).")
        else:
            head = "Neutral: the run in this window."
        chosen = []
        if self.cation_path:
            chosen.append(f"cation {self.cation_label} ({self.charge_text('cation')})")
        if self.anion_path:
            chosen.append(f"anion {self.anion_label} ({self.charge_text('anion')})")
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
        """Look beside the run for all three states: charge 0, +1 and -1.

        Every state is offered the same way: an output whose own charge reads 0,
        +1 or -1 and whose atoms match this molecule, atom for atom. The run in
        the window is the neutral when it is itself charge 0; otherwise a charge
        0 output in the folder is used and named. Every file that reads one of
        those charges and is still not offered is named with its reason.
        """
        if self._scanning:
            return
        self._scanning = True
        try:
            self._find_candidates()
        finally:
            self._scanning = False

    def _find_candidates(self) -> None:
        folder = (os.path.dirname(os.path.abspath(self.output_path))
                  if self.output_path else "")
        if not folder or not os.path.isdir(folder):
            self.scan_message.setText(
                "This run has no file path, so there is no folder to search. "
                "Choose the neutral, the cation and the anion by hand."
            )
            return
        symbols = [charge.symbol for charge in self.neutral]
        window_real = (os.path.realpath(self.output_path)
                       if self.output_path else "")
        window_charge = self.neutral_state[0] if self.neutral_state else None
        window_is_neutral = window_charge == 0
        lists: dict[str, list[dict]] = {"neutral": [], "cation": [], "anion": []}
        # Per state: how many files there read that charge, and why the ones not
        # offered were dropped.
        seen = {"neutral": 0, "cation": 0, "anion": 0}
        dropped: dict[str, list[tuple[str, str]]] = {
            "neutral": [], "cation": [], "anion": []}
        unread: list[str] = []
        too_big: list[str] = []
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith(".out"):
                continue
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            if window_real and os.path.realpath(path) == window_real:
                # The run in the window is a state of its own: the neutral when
                # it is charge 0, otherwise the cation or the anion it reads as.
                # It is offered like any other file, so it can be used without
                # being chosen twice.
                if window_charge in (1, -1):
                    side = "cation" if window_charge == 1 else "anion"
                    seen[side] += 1
                    lists[side].append({
                        "path": path, "label": name,
                        "state": self.neutral_state,
                        "text": self.neutral_text,
                    })
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
            if size > LARGEST_READ:
                # A single-point output is a few hundred kilobytes; a file this
                # big is not one, and reading it would only slow the search.
                too_big.append(name)
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError:
                unread.append(name)
                continue
            state = orca_parser.parse_charge_multiplicity(text)
            if state is None or state[0] not in (0, 1, -1):
                continue
            side = {0: "neutral", 1: "cation", -1: "anion"}[state[0]]
            seen[side] += 1
            charges = orca_parser.parse_mulliken_charges(text)
            if not charges:
                dropped[side].append(
                    (name, "has no MULLIKEN ATOMIC CHARGES table, and "
                           + orca_parser.output_completeness(text))
                )
                continue
            found_symbols = [charge.symbol for charge in charges]
            if found_symbols != symbols:
                dropped[side].append(
                    (name, self._why_not_the_same_atoms(found_symbols, symbols))
                )
                continue
            lists[side].append({"path": path, "label": name, "state": state,
                                "text": text})

        where = os.path.basename(folder.rstrip(os.sep)) or folder
        neutral_note = ""
        if window_is_neutral:
            neutral_note = (f"The neutral is the run in this window "
                            f"({self.neutral_label or 'no file name'})")
            if len(lists["neutral"]) > 1:
                neutral_note += (f", and {self._plural(len(lists['neutral']), 'other charge 0 output')} "
                                 "is listed below")
            elif len(lists["neutral"]) == 1:
                neutral_note += (", and one other charge 0 output is listed "
                                 "below")
        elif len(lists["neutral"]) == 1:
            # One charge 0 output for this molecule: use it, and say which.
            entry = lists["neutral"][0]
            self.neutral_text = entry["text"]
            self.neutral_label = entry["label"]
            self.neutral_path = entry["path"]
            self.neutral_state = entry["state"]
            self.neutral = (orca_parser.parse_mulliken_charges(entry["text"])
                            or self.neutral)
            neutral_note = (f"The neutral is {entry['label']} "
                            f"({self.charge_text('neutral')}), found in the "
                            "folder")
            lists["neutral"] = []
            seen["neutral"] = 0
            dropped["neutral"] = []
        elif lists["neutral"]:
            neutral_note = (f"{self._plural(len(lists['neutral']), 'charge 0 output')} "
                            "are listed below; choose one as the neutral")
        else:
            neutral_note = ("No output there reads charge 0, so the neutral "
                            "stays the run in this window")
            if window_charge is not None and window_charge != 0:
                neutral_note += (f", which states charge {window_charge:+d} and "
                                 "so cannot be measured from")

        self.neutral_candidates = lists["neutral"]
        self.cation_candidates = lists["cation"]
        self.anion_candidates = lists["anion"]
        self._neutral_note = neutral_note

        tally = self._search_sentence(where, seen, dropped, unread, too_big,
                                      lists, neutral_note)
        both = len(lists["cation"]) == 1 and len(lists["anion"]) == 1
        if both:
            self.load_state("cation", lists["cation"][0]["path"])
            self.load_state("anion", lists["anion"][0]["path"])
            self.scan_message.setText(
                f"Found the three states in {where}: {neutral_note}. Cation "
                f"{lists['cation'][0]['label']} ({self.charge_text('cation')}) "
                f"and anion {lists['anion'][0]['label']} "
                f"({self.charge_text('anion')}). Check them and press Calculate."
                + self._extra_sentence(seen, dropped, unread, too_big, lists))
        else:
            self.scan_message.setText(tally)
        self.fill_candidate_box(self.neutral_box, lists["neutral"])
        self.fill_candidate_box(self.cation_box, lists["cation"])
        self.fill_candidate_box(self.anion_box, lists["anion"])
        self.scan_message.show()
        self.update_state_line()

    @staticmethod
    def _why_not_the_same_atoms(found: list[str], wanted: list[str]) -> str:
        """Why a file's atom list cannot be lined up with the neutral run's."""
        if len(found) != len(wanted):
            atoms = f"{len(found)} atom" + ("" if len(found) == 1 else "s")
            return (f"holds {atoms} where this run has {len(wanted)}, "
                    "so it is a different molecule")
        for position, (got, want) in enumerate(zip(found, wanted)):
            if got != want:
                return (f"lists {got} where this run has {want} at atom "
                        f"{position}, so the atoms are in a different order")
        return "does not match this run's atoms"

    @staticmethod
    def _plural(count: int, word: str) -> str:
        return f"{count} {word}" + ("" if count == 1 else "s")

    @staticmethod
    def _drop_phrases(items: list[tuple[str, str]]) -> str:
        phrases = "; ".join(f"{name} {reason}" for name, reason in items[:2])
        if len(items) > 2:
            phrases += f", and {len(items) - 2} more"
        return phrases

    def _side_phrase(self, side, seen, kept, dropped, signs) -> str:
        """One side of the search: how many read that charge, how many offered."""
        sign = signs[side]
        kept_text = self._plural(kept, f"{side} candidate")
        if kept and not dropped[side]:
            return kept_text
        if not seen[side]:
            return f"no {side} candidate: no output there reads charge {sign}"
        if kept:
            head = (f"{kept_text} of {self._plural(seen[side], 'output')} that "
                    f"read charge {sign}")
        else:
            head = (f"no {side} candidate, though "
                    f"{self._plural(seen[side], 'output')} read charge {sign}")
        return head + ": " + self._drop_phrases(dropped[side])

    def _extra_notes(self, unread, too_big) -> list[str]:
        notes = []
        if unread:
            notes.append(f"{self._plural(len(unread), 'file')} could not be read "
                         f"({', '.join(unread[:2])})")
        if too_big:
            notes.append(f"{self._plural(len(too_big), 'file')} was too large to "
                         f"read ({', '.join(too_big[:2])})")
        return notes

    def _search_sentence(self, where, seen, dropped, unread, too_big, lists,
                         neutral_note) -> str:
        """One sentence: what was looked at, what was kept, what was dropped."""
        signs = {"cation": "+1", "anion": "-1"}
        counts = {"cation": len(lists["cation"]), "anion": len(lists["anion"])}
        sides = ("cation", "anion")
        kept_sides = [side for side in sides if counts[side]]
        clean = [side for side in kept_sides if not dropped[side]]
        if clean:
            head = (f"Searched {where} for the other states of this molecule and "
                    "found " + " and ".join(
                        self._side_phrase(side, seen, counts[side], dropped, signs)
                        for side in clean))
        elif kept_sides:
            head = f"Searched {where} for the other states of this molecule"
        else:
            head = (f"Searched {where} for the other states of this molecule and "
                    "found none")
        parts = [f"{head}. {neutral_note}"]
        for side in sides:
            if not dropped[side] and counts[side]:
                continue
            parts.append(self._side_phrase(side, seen, counts[side], dropped, signs))
        parts.extend(self._extra_notes(unread, too_big))
        if kept_sides:
            parts.append("Choose one from each list, or choose a file by hand")
        else:
            parts.append("so the states have to be chosen by hand")
        parts = [part[0].upper() + part[1:] for part in parts]
        return ". ".join(parts) + "."

    def _extra_sentence(self, seen, dropped, unread, too_big, lists) -> str:
        """The files left out, for when all three states were found."""
        signs = {"cation": "+1", "anion": "-1"}
        counts = {"cation": len(lists["cation"]), "anion": len(lists["anion"])}
        parts = []
        for side in ("cation", "anion"):
            if dropped[side]:
                parts.append(self._side_phrase(side, seen, counts[side], dropped,
                                               signs))
        if dropped["neutral"]:
            parts.append("Charge 0 outputs left out: "
                         + self._drop_phrases(dropped["neutral"]))
        parts.extend(self._extra_notes(unread, too_big))
        return (" Also there: " + "; ".join(parts) + ".") if parts else ""

    def _candidate_list(self, which: str) -> QListWidget:
        """A short list of the candidates found beside the run, always open."""
        box = QListWidget()
        box.setObjectName("candidateList")
        box.setSelectionMode(QAbstractItemView.SingleSelection)
        box.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.setMinimumWidth(220)
        box.setToolTip(
            f"Click a row to use that file as the {which}. The list is the "
            "search result, not a guess."
        )
        box.itemClicked.connect(
            lambda item: self.choose_candidate(which, box.row(item)))
        box.hide()
        return box

    def fill_candidate_box(self, box: QListWidget, candidates: list[dict]) -> None:
        box.clear()
        for entry in candidates:
            charge, multiplicity = entry["state"]
            # Short on the row so three lists fit side by side; the full words
            # are in the tooltip and on the line naming the states in use.
            item = QListWidgetItem(f"{entry['label']} ({charge:+d}, mult {multiplicity})")
            item.setToolTip(f"{entry['label']} - charge {charge:+d}, "
                            f"multiplicity {multiplicity}")
            item.setData(Qt.UserRole, entry["path"])
            box.addItem(item)
        box.setVisible(bool(candidates))
        box.clearSelection()
        box.setCurrentRow(-1)
        if candidates:
            # One row per file, up to three, so a single candidate is one row
            # tall and a longer list scrolls instead of pushing the table down.
            rows = min(len(candidates), 3)
            row_height = box.sizeHintForRow(0)
            if row_height <= 0:
                row_height = box.fontMetrics().height() + 8
            box.setFixedHeight(rows * row_height + 2 * box.frameWidth() + 4)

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
        neutral_state = orca_parser.parse_charge_multiplicity(self.neutral_text)
        if neutral_state is not None and neutral_state[0] != 0:
            name = self.neutral_label or "the run in the window"
            return (f"The neutral file ({name}) states charge "
                    f"{neutral_state[0]:+d} and multiplicity {neutral_state[1]}, "
                    "so it is not the neutral state, and Fukui indices are "
                    "measured from the neutral. Choose the charge 0 output as "
                    "the neutral and press Calculate again.")
        if self._same_file(self.cation_path, self.anion_path):
            return (f"The cation and the anion are the same file "
                    f"({self.anion_label}). One run cannot be both states, and "
                    "every f- and f+ would come out as zero. Choose two "
                    "different outputs.")
        neutral_path = self.neutral_path or self.output_path
        if neutral_path and self._same_file(self.cation_path, neutral_path):
            return (f"The cation output is the neutral file "
                    f"({self.cation_label}), so the cation would be the neutral "
                    "run and every f- and f+ would come out as zero. Choose the "
                    "output of a run at charge +1.")
        if neutral_path and self._same_file(self.anion_path, neutral_path):
            return (f"The anion output is the neutral file "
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
        duplicate = self._duplicate_pair(neutral, cation, anion)
        if duplicate is not None:
            which, first = duplicate
            sample = ", ".join(f"{charge.symbol} {charge.charge:.6f}"
                               for charge in first[:3])
            return (f"{which} print the same Mulliken charges ({sample}), so "
                    "every Fukui index would be zero, which means one of them is "
                    "not the state it is named. What the three files state: "
                    + self._stated_charges() + ".")
        return ""

    def _duplicate_pair(self, neutral, cation, anion):
        """Which pair prints one table twice, or None when all three differ."""
        if self._same_charges(neutral, cation):
            return ("The neutral run in this window and the cation",
                    neutral)
        if self._same_charges(neutral, anion):
            return ("The neutral run in this window and the anion", neutral)
        return None

    def _stated_charges(self) -> str:
        """What each of the three runs says its charge and multiplicity are."""
        parts = []
        for label, text in (("the neutral run", self.neutral_text),
                            (self.cation_label or "the cation", self.cation_text),
                            (self.anion_label or "the anion", self.anion_text)):
            state = orca_parser.parse_charge_multiplicity(text)
            if state is None:
                parts.append(f"{label} states neither")
            else:
                parts.append(f"{label} states charge {state[0]:+d}, "
                             f"multiplicity {state[1]}")
        return "; ".join(parts)

    def calculate(self) -> None:
        """The button: check the three states, then fill the table."""
        reason = self.refusal()
        if reason:
            self.table.setRowCount(0)
            self.state_label.setText(reason)
            return
        # The search note stays: it is the record of what the folder held.
        self.update_table()

    def states(self):
        return (orca_parser.parse_mulliken_charges(self.neutral_text) or [],
                orca_parser.parse_mulliken_charges(self.cation_text) or [],
                orca_parser.parse_mulliken_charges(self.anion_text) or [])

    def _file_note(self, text: str) -> str:
        """How many atoms were read from one file, in words."""
        charges = orca_parser.parse_mulliken_charges(text)
        if not charges:
            return "no Mulliken table"
        return self._plural(len(charges), "atom")

    def _fukui_rows(self, neutral, cation, anion):
        """The eight columns of the table, worked out in one go.

        Built before anything goes on screen, so a failure here leaves no
        half-filled table to be read as a result.
        """
        rows = []
        for index, (q0, q_minus, q_plus) in enumerate(
                zip(neutral, cation, anion)):
            f_minus = q0.charge - q_minus.charge
            f_plus = q_plus.charge - q0.charge
            rows.append((str(index), q0.symbol, f"{q0.charge:.6f}",
                         f"{q_minus.charge:.6f}", f"{q_plus.charge:.6f}",
                         f"{f_minus:.6f}", f"{f_plus:.6f}",
                         f"{(f_minus + f_plus) / 2.0:.6f}"))
        return rows

    def update_table(self) -> None:
        if self.table is None:
            return
        neutral, cation, anion = self.states()
        if not neutral or not cation or not anion:
            # Clear rather than return: a table left over from an earlier pair
            # would be read as the answer for this one.
            self.table.setRowCount(0)
            self.state_label.setText(
                "Nothing is shown, because the indices need a readable Mulliken "
                "table in all three files: the neutral run has "
                f"{self._file_note(self.neutral_text)}, the cation "
                f"{self._file_note(self.cation_text)} and the anion "
                f"{self._file_note(self.anion_text)}."
            )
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
        try:
            rows = self._fukui_rows(neutral, cation, anion)
        except Exception as error:
            # A windowed exe shows no console, so an exception here would
            # otherwise look like a table that simply did not fill.
            self.table.setRowCount(0)
            text = (f"The three files were read, but the indices could not be "
                    f"worked out: {type(error).__name__}: {error}. Nothing is "
                    "shown, because a half-filled table would be read as a "
                    f"result. Neutral: {self._file_note(self.neutral_text)}, "
                    f"cation: {self._file_note(self.cation_text)}, anion: "
                    f"{self._file_note(self.anion_text)}.")
            self.state_label.setText(text)
            QMessageBox.warning(self, "Not worked out", text)
            return
        neutral_name = self.neutral_label or "the run in the window"
        if self.neutral_path and os.path.realpath(self.neutral_path) == os.path.realpath(
                self.output_path or ""):
            neutral_name = f"the run in this window, {neutral_name}"
        self.state_label.setText(
            f"Calculated from three states, {self._plural(len(rows), 'atom')} "
            f"in each. Neutral: {neutral_name} ({self.charge_text('neutral')}). "
            f"Cation: {self.cation_label} ({self.charge_text('cation')}). Anion: "
            f"{self.anion_label} ({self.charge_text('anion')})."
        )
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
