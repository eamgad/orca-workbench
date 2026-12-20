"""The summary panel: the few numbers that matter, or a plain 'not reported'."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QGroupBox, QLabel, QVBoxLayout

from .parser import EH_TO_KCAL_MOL, Summary

NOT_REPORTED = "not reported"

ROWS = (
    ("status", "Status"),
    ("energy_eh", "Final energy (Eh)"),
    ("energy_kcal", "Final energy (kcal/mol)"),
    ("scf", "SCF"),
    ("gap", "HOMO-LUMO gap"),
    ("wall_time", "Wall time"),
)


class SummaryPanel(QGroupBox):
    """Read-only view of a parsed run. Every row says what the output said."""

    def __init__(self, parent=None) -> None:
        super().__init__("Summary", parent)
        self._values: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(7)
        for key, title in ROWS:
            label = QLabel(NOT_REPORTED)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            label.setObjectName("summaryValue")
            if key == "status":
                label.setObjectName("summaryStatus")
            form.addRow(QLabel(title), label)
            self._values[key] = label
        layout.addLayout(form)

        self._note = QLabel()
        self._note.setWordWrap(True)
        self._note.setObjectName("summaryNote")
        layout.addWidget(self._note)
        layout.addStretch(1)
        self.show_idle()

    # -- reading (used by the tests as well as the window) -------------
    def value_text(self, key: str) -> str:
        return self._values[key].text()

    def status_text(self) -> str:
        return self._values["status"].text()

    def note_text(self) -> str:
        return self._note.text()

    # -- writing -------------------------------------------------------
    def _set_status(self, text: str, tone: str) -> None:
        label = self._values["status"]
        label.setText(text)
        label.setProperty("tone", tone)
        label.style().unpolish(label)
        label.style().polish(label)

    def _clear_values(self) -> None:
        for key, _ in ROWS[1:]:
            self._values[key].setText(NOT_REPORTED)

    def show_idle(self) -> None:
        self._clear_values()
        self._set_status("No job has run yet.", "idle")
        self._note.setText("")

    def show_running(self) -> None:
        self._clear_values()
        self._set_status("Running…", "running")
        self._note.setText("")

    def show_problem(self, headline: str) -> None:
        """A run that never produced output: the reason, and nothing invented."""
        self._clear_values()
        self._set_status(headline, "error")
        self._note.setText("")

    def show_summary(self, summary: Summary, end_line: str = "") -> None:
        if summary.terminated_normally:
            self._set_status("Terminated normally", "ok")
        elif summary.error_line:
            self._set_status("ORCA stopped with an error", "error")
        else:
            self._set_status("Did not terminate normally", "error")

        if summary.final_energy_eh is None:
            self._values["energy_eh"].setText(NOT_REPORTED)
            self._values["energy_kcal"].setText(NOT_REPORTED)
        else:
            self._values["energy_eh"].setText(f"{summary.final_energy_eh:.9f} Eh")
            kcal = summary.energy_kcal
            self._values["energy_kcal"].setText(f"{kcal:,.2f} kcal/mol")

        self._values["scf"].setText(summary.scf.detail)

        if summary.gap is None:
            self._values["gap"].setText(NOT_REPORTED)
        else:
            self._values["gap"].setText(
                f"{summary.gap.ev:.3f} eV ({summary.gap.eh:.5f} Eh)"
            )

        if summary.wall_time is None:
            self._values["wall_time"].setText(NOT_REPORTED)
        else:
            self._values["wall_time"].setText(summary.wall_time.as_text())
            self._values["wall_time"].setToolTip(
                "ORCA reported: " + summary.wall_time.as_orca_text()
            )

        notes = []
        if summary.final_energy_eh is not None:
            notes.append(
                "kcal/mol is that same energy converted at "
                f"{EH_TO_KCAL_MOL:.6f} kcal/mol per Eh; nothing is subtracted from it."
            )
        if summary.gap is None:
            notes.append(summary.gap_reason)
        else:
            notes.append(
                "The gap is the printed LUMO energy minus the printed HOMO "
                "energy from the orbital table; ORCA does not print a gap line "
                "of its own."
            )
        if summary.error_line:
            notes.append(summary.error_line)
        if end_line:
            notes.append(end_line)
        self._note.setText(" ".join(notes))
