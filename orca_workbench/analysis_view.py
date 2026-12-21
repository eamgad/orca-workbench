"""The window that shows one Output analysis view."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QLabel, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from .analysis import AnalysisSection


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

    def __init__(self, section: AnalysisSection, parent=None) -> None:
        super().__init__(parent)
        self.section = section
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
