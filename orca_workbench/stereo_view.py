"""The Stereochemistry page: L or D for every amino acid, decided two ways.

The answers come from stereo.py, which owns both routes and the arithmetic;
this file shows them, marks a disagreement in red, and says what the two
routes mean in words that do not need the code.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from . import stereo

DISAGREEMENT_COLOUR = "#b3261e"
HEADERS = ("Atom", "Element", "Residue", "CIP", "Alpha carbon",
           "L or D from CIP", "a.(b x c)", "L or D from geometry", "Note")


class StereoDialog(QDialog):
    """The stereocentre table for the molecule on screen.

    `builder` is called when the page opens and returns a stereo.StereoReport,
    so the page always describes the geometry that is loaded now rather than a
    copy taken when the window was built.
    """

    def __init__(self, builder, parent=None, *, molecule_name: str = "") -> None:
        super().__init__(parent)
        self.builder = builder
        self.molecule_name = molecule_name
        self.setWindowTitle("Stereochemistry")
        self.resize(1000, 640)
        self.report = None

        layout = QVBoxLayout(self)
        heading = QLabel("Stereochemistry")
        heading.setObjectName("analysisHeading")
        layout.addWidget(heading)

        self.state_label = QLabel("")
        self.state_label.setWordWrap(True)
        self.state_label.setObjectName("summaryNote")
        layout.addWidget(self.state_label)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(list(HEADERS))
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setObjectName("summaryNote")
        layout.addWidget(self.note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.refresh()

    # -- filling the page ----------------------------------------------
    def refresh(self) -> None:
        report = self.builder()
        self.report = report
        if report.problem:
            self.state_label.setText(report.problem)
            self.table.setRowCount(0)
            self.note.setText("")
            return
        self.state_label.setText(self._summary(report))
        self.table.setRowCount(0)
        for centre in report.centres:
            position = self.table.rowCount()
            self.table.insertRow(position)
            values = (
                str(centre.index),
                centre.symbol,
                self._residue_text(centre),
                centre.cip or "not assigned",
                "yes" if centre.alpha else "",
                centre.ld_cip or "",
                "" if centre.triple is None else f"{centre.triple:+.4f}",
                centre.ld_geometry or "",
                self._row_note(centre),
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if centre.disagreement:
                    # The whole row, not one cell: the disagreement is about the
                    # atom, and a red cell alone is easy to miss.
                    item.setForeground(QColor(DISAGREEMENT_COLOUR))
                self.table.setItem(position, column, item)
        self.table.resizeColumnsToContents()
        self.note.setText(report.note)

    def _residue_text(self, centre: stereo.Centre) -> str:
        if centre.atom_name and centre.residue:
            return f"{centre.atom_name} of {centre.residue}"
        return centre.residue or centre.atom_name or centre.residue_name

    def _where(self, centre: stereo.Centre) -> str:
        """How to name this atom in a sentence: by residue when the file did."""
        residue = self._residue_text(centre)
        return f"{residue} (atom {centre.index})" if residue else f"atom {centre.index}"

    def _summary(self, report: stereo.StereoReport) -> str:
        alpha = report.alpha_centres
        if not alpha:
            return ("No alpha carbon was found in this molecule, so there is no "
                    "L or D to assign. The stereocentres below are the general "
                    "ones, with their R and S.")
        parts = []
        for centre in alpha:
            if centre.ld_cip and centre.ld_geometry:
                parts.append(f"{self._where(centre)}: {centre.ld_cip}")
            elif centre.ld_cip:
                parts.append(f"{self._where(centre)}: {centre.ld_cip} from the CIP "
                             "label, no geometry answer")
            elif centre.cip:
                parts.append(f"{self._where(centre)}: CIP {centre.cip} only, no L "
                             "or D (the residue is not in the table)")
            else:
                parts.append(f"{self._where(centre)}: no L or D")
        parts[0] = parts[0][:1].upper() + parts[0][1:]
        text = f"{len(alpha)} alpha carbon(s). " + "; ".join(parts) + "."
        if report.disagreements:
            atoms = ", ".join(self._where(centre)
                              for centre in report.disagreements)
            text += (f" The two routes DISAGREE on atom {atoms}. "
                     + stereo.DISAGREEMENT_CAUSE)
        return text

    def _row_note(self, centre: stereo.Centre) -> str:
        if centre.disagreement:
            return (f"The CIP label gives {centre.ld_cip} and the triple product "
                    f"gives {centre.ld_geometry}.")
        return centre.note
