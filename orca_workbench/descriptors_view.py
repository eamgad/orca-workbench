"""The Descriptors page: the loaded molecule as numbers, and the QSPR row.

The numbers come from descriptors.py, which owns what is asked for and how it
is labelled; this file only shows them, filters them, sorts them and writes
them out.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import descriptors

NO_QUANTUM_NOTE = (
    "The quantum columns are empty because no job has run in this window. Run a "
    "single point, an optimization or any other SCF job and they fill from its "
    "output: the total energy, E(HOMO), E(LUMO), the gap, the values derived from "
    "those, and the dipole moment when ORCA printed one."
)


# The table sorts in Python rather than through QTableWidget's own sorting.
# A Python subclass of QTableWidgetItem crashes PySide6 6.12.1 as soon as the
# table sorts (segfault on the first comparison), and Qt's own sort compares the
# text it shows, which puts 10 before 9. Sorting here keeps the numbers numbers
# and costs nothing at this size.


class DescriptorsDialog(QDialog):
    """The descriptor table for the molecule on screen, with its QSPR export.

    `builder` is called each time the page is opened or recomputed and returns
    a descriptors.DescriptorSet, so the page always shows the current geometry,
    charge and last run rather than a copy taken when the window was built.
    """

    def __init__(self, builder, parent=None, *, molecule_name: str = "",
                 stem: str = "descriptors") -> None:
        super().__init__(parent)
        self.builder = builder
        self.molecule_name = molecule_name
        self.stem = stem
        self.setWindowTitle("Descriptors")
        self.resize(940, 620)
        self.result_set = None

        layout = QVBoxLayout(self)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Group"))
        self.group_box = QComboBox()
        self.group_box.addItem("All groups", "")
        for key, label in descriptors.GROUPS:
            self.group_box.addItem(label, key)
        controls.addWidget(self.group_box)
        controls.addSpacing(12)
        controls.addWidget(QLabel("Search"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("part of a name, for example chi or logP")
        self.search_edit.setClearButtonEnabled(True)
        controls.addWidget(self.search_edit, 1)
        self.count_label = QLabel("")
        controls.addWidget(self.count_label)
        layout.addLayout(controls)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Descriptor", "Value", "Unit", "Group", "Where it comes from"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(0, Qt.AscendingOrder)
        header.setToolTip("Click a column to sort by it; click again to reverse.")
        header.sectionClicked.connect(self.sort_by)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table, 1)
        self.sort_column = 0
        self.sort_descending = False

        self.problem_label = QLabel("")
        self.problem_label.setWordWrap(True)
        self.problem_label.setObjectName("analysisMissing")
        layout.addWidget(self.problem_label)
        self.bonds_label = QLabel("")
        self.bonds_label.setWordWrap(True)
        self.bonds_label.setObjectName("summaryNote")
        layout.addWidget(self.bonds_label)
        # Which conformation the geometrical numbers describe: the loaded one or
        # one generated here. Never left to be guessed.
        self.geometry_label = QLabel("")
        self.geometry_label.setWordWrap(True)
        self.geometry_label.setObjectName("summaryNote")
        layout.addWidget(self.geometry_label)
        # What the surface group actually holds, said once, in one line.
        self.surface_label = QLabel(descriptors.SURFACE_NOTE)
        self.surface_label.setWordWrap(True)
        self.surface_label.setObjectName("summaryNote")
        layout.addWidget(self.surface_label)
        self.quantum_label = QLabel("")
        self.quantum_label.setWordWrap(True)
        self.quantum_label.setObjectName("summaryNote")
        layout.addWidget(self.quantum_label)

        buttons = QHBoxLayout()
        self.export_button = QPushButton("Export QSPR row as CSV…")
        self.export_button.setToolTip(
            "One row for this molecule: the descriptor names as the header, their "
            "values underneath, and the quantum columns at the end. A quantum "
            "number no run has produced is left blank rather than filled in. The "
            "whole set is written, not the filtered view."
        )
        self.recompute_button = QPushButton("Recompute")
        self.recompute_button.setToolTip(
            "Compute again from the geometry and charge in the window now."
        )
        close_button = QPushButton("Close")
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.recompute_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.group_box.currentIndexChanged.connect(self.fill_table)
        self.group_box.currentIndexChanged.connect(self._update_notes)
        self.search_edit.textChanged.connect(self.fill_table)
        self.export_button.clicked.connect(self.export_csv)
        self.recompute_button.clicked.connect(self.recompute)
        close_button.clicked.connect(self.accept)
        self.recompute()

    # -- data ----------------------------------------------------------
    def recompute(self) -> None:
        self.result_set = self.builder()
        name = self.result_set.molecule_name or self.molecule_name
        if name:
            self.setWindowTitle(f"Descriptors - {name}")
        self.problem_label.setText(self.result_set.problem)
        self.problem_label.setVisible(bool(self.result_set.problem))
        self.bonds_label.setText(self.result_set.note)
        self.bonds_label.setVisible(bool(self.result_set.note))
        self.geometry_label.setText(self.result_set.geometry_note)
        self.surface_label.setVisible(
            self.result_set.usable and bool(self.result_set.of(descriptors.SURFACE))
        )
        self._update_notes()
        self.export_button.setEnabled(self.result_set.usable)
        if self.result_set.usable and self.result_set.quantum_note:
            # A run is there, but it was on another geometry: say so instead of
            # putting its numbers beside this molecule's structure.
            self.quantum_label.setText(self.result_set.quantum_note)
        elif self.result_set.usable and self.result_set.quantum_empty:
            self.quantum_label.setText(NO_QUANTUM_NOTE)
        else:
            self.quantum_label.setText("")
        self._update_notes()
        self.fill_table()

    def _update_notes(self) -> None:
        """Show each group's note only when that group is on screen.

        The bonds note is about the molecule, so it is always there; the others
        explain columns that are not visible when another group is picked, and
        three paragraphs of explanation above an unrelated table is noise.
        """
        group = self.group_box.currentData() or ""
        everything = not group
        self.geometry_label.setVisible(
            bool(self.geometry_label.text())
            and (everything or group == descriptors.GEOMETRICAL)
        )
        self.surface_label.setVisible(
            self.result_set is not None and self.result_set.usable
            and bool(self.result_set.of(descriptors.SURFACE))
            and (everything or group == descriptors.SURFACE)
        )
        self.quantum_label.setVisible(
            bool(self.quantum_label.text())
            and (everything or group == descriptors.QUANTUM)
        )

    def visible_rows(self) -> list[descriptors.Descriptor]:
        if self.result_set is None:
            return []
        group = self.group_box.currentData() or ""
        rows = self.result_set.of(group) if group else list(self.result_set.rows)
        text = self.search_edit.text().strip().lower()
        if text:
            rows = [row for row in rows if text in row.name.lower()]
        return rows

    def sort_by(self, column: int) -> None:
        """Sort by that column, reversing when it is clicked again."""
        if column == self.sort_column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            self.sort_descending = False
        self.table.horizontalHeader().setSortIndicator(
            column,
            Qt.DescendingOrder if self.sort_descending else Qt.AscendingOrder,
        )
        self.fill_table()

    def _sort_key(self, row: descriptors.Descriptor):
        labels = dict(descriptors.GROUPS)
        column = self.sort_column
        if column == 1:
            # Numbers sort as numbers, and a descriptor with no value goes last
            # whichever way the column is sorted.
            if row.empty:
                return (1, 0.0, "")
            if isinstance(row.value, (int, float)):
                return (0, float(row.value), "")
            return (0, 0.0, str(row.value))
        if column == 2:
            return (row.unit.lower(), row.name.lower())
        if column == 3:
            return (labels.get(row.group, row.group).lower(), row.name.lower())
        if column == 4:
            return (row.source.lower(), row.name.lower())
        return (row.name.lower(),)

    def fill_table(self, *_args) -> None:
        rows = self.visible_rows()
        blanks_last = self.sort_column == 1
        if blanks_last:
            rows.sort(key=lambda row: (row.empty, self._sort_key(row)),
                      reverse=False)
            if self.sort_descending:
                valued = [row for row in rows if not row.empty]
                empty = [row for row in rows if row.empty]
                valued.sort(key=self._sort_key, reverse=True)
                rows = valued + empty
        else:
            rows.sort(key=self._sort_key, reverse=self.sort_descending)
        self.table.setRowCount(0)
        labels = dict(descriptors.GROUPS)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            value_text = "" if row.empty else descriptors._format_value(row)
            self.table.setItem(index, 0, QTableWidgetItem(row.name))
            value_item = QTableWidgetItem(value_text)
            if isinstance(row.value, (int, float)):
                value_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(index, 1, value_item)
            self.table.setItem(index, 2, QTableWidgetItem(row.unit))
            self.table.setItem(index, 3,
                               QTableWidgetItem(labels.get(row.group, row.group)))
            self.table.setItem(index, 4, QTableWidgetItem(row.source))
        # Every column sized to what is in it, so "Constitutional" is not cut to
        # "Constituti"; the last column keeps the rest of the width.
        self.table.resizeColumnsToContents()
        total = len(self.result_set.rows) if self.result_set else 0
        shown = len(rows)
        self.count_label.setText(
            f"{shown} of {total} descriptors" if shown != total else f"{total} descriptors"
        )

    # -- export --------------------------------------------------------
    def suggested_name(self) -> str:
        stem = os.path.splitext(os.path.basename(self.stem))[0] or "molecule"
        return f"{stem}-descriptors.csv"

    def write_csv(self, path: str) -> None:
        """Write the QSPR row, or raise OSError with the reason."""
        text = descriptors.csv_text(self.result_set.rows,
                                    self.result_set.molecule_name or self.molecule_name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def export_csv(self) -> None:
        if self.result_set is None or not self.result_set.usable:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export the QSPR row", self.suggested_name(), "CSV file (*.csv)"
        )
        if not path:
            return
        try:
            self.write_csv(path)
        except OSError as error:
            QMessageBox.warning(
                self, "Not saved", f"The row could not be written to {path}: {error}"
            )
            return
        blanks = sum(1 for row in self.result_set.rows if row.empty)
        note = ""
        if blanks:
            note = (f" {blanks} descriptor(s) have no value and are written as blank "
                    "fields.")
        QMessageBox.information(
            self, "Saved", f"The QSPR row was written to {path}.{note}"
        )
