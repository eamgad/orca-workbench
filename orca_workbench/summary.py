"""The summary panel: the few numbers that matter, or a plain 'not reported'."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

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

    # True once a run has left a summary in the pane, False when it is empty or
    # running. The Save button and the File menu entry both follow it.
    contentChanged = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__("Summary", parent)
        self._values: dict[str, QLabel] = {}
        self._finished = False
        self._geometry_label = "Final geometry"

        # A job with many result rows can be taller than the panel, so the
        # contents scroll rather than being cut off at the bottom.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Save sits in the top right corner of the pane, where the summary
        # starts, so the way to keep the result is beside the result.
        top = QHBoxLayout()
        top.setContentsMargins(6, 4, 6, 0)
        # Which file of the run this pane is showing. A run with one output
        # file needs no chooser, so it stays hidden until there is a choice.
        self.file_box = QComboBox()
        self.file_box.setObjectName("summaryFile")
        self.file_box.setToolTip(
            "Pick a file of this run to see that file's own summary, and its "
            "own pictures with it."
        )
        self.file_box.setMinimumWidth(220)
        self.file_box.hide()
        top.addWidget(self.file_box, 1)
        top.addStretch(1)
        self.save_button = QPushButton("Save report…")
        self.save_button.setObjectName("saveReport")
        self.save_button.setToolTip(
            "Write one text file for this run: a short header, this summary "
            "exactly as it stands, then every output file the run produced, "
            "each after a line naming it."
        )
        self.save_button.setEnabled(False)
        # The pane is a column, and a chain's summary is longer than a column
        # can show. This opens the same text in a window he can size.
        self.page_button = QPushButton("Open as page")
        self.page_button.setObjectName("openSummaryPage")
        self.page_button.setToolTip(
            "Show the whole summary in its own window, scrollable and "
            "resizable, with Copy and Save report there."
        )
        self.page_button.setEnabled(False)
        top.addWidget(self.page_button)
        top.addWidget(self.save_button)
        outer.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        layout = QVBoxLayout(inner)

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

        self._job_box = QGroupBox("This job's results")
        self._job_form = QFormLayout()
        self._job_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._job_form.setHorizontalSpacing(14)
        self._job_form.setVerticalSpacing(7)
        self._job_box.setLayout(self._job_form)
        self._geometry = None
        self._job_rows: list[tuple[QLabel, QLabel]] = []
        self._job_box.setVisible(False)
        layout.addWidget(self._job_box)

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

    def job_rows(self) -> list[tuple[str, str]]:
        return [(title.text(), value.text()) for title, value in self._job_rows]

    def geometry_text(self) -> str:
        return "" if self._geometry is None else self._geometry.toPlainText()

    def job_visible(self) -> bool:
        return self._job_box.isVisible() or not self._job_box.isHidden()

    def set_files(self, labels, index: int = 0) -> None:
        """Offer the run's files, the whole run first, and show one of them."""
        self.file_box.blockSignals(True)
        self.file_box.clear()
        for label in labels:
            self.file_box.addItem(label)
        if labels:
            self.file_box.setCurrentIndex(max(0, min(index, len(labels) - 1)))
        self.file_box.setVisible(len(labels) > 1)
        self.file_box.blockSignals(False)

    def selected_file(self) -> int:
        return self.file_box.currentIndex()

    def has_content(self) -> bool:
        """True when a run has left something in the pane worth saving."""
        return self._finished

    def as_text(self) -> str:
        """The pane as plain text, in the order it is shown on screen.

        This is what a saved report carries under the header: the same rows,
        the same values, the same wording, and the same note, so the file and
        the window cannot drift apart.
        """
        lines = [f"{title}: {self._values[key].text()}" for key, title in ROWS]
        if self._job_rows:
            lines.extend(["", "This job's results"])
            for title, value in self._job_rows:
                lines.append(f"{title.text()}: {value.text()}")
            if self._geometry is not None:
                lines.append(f"{self._geometry_label}:")
                lines.append(self._geometry.toPlainText())
        note = self._note.text().strip()
        if note:
            lines.extend(["", note])
        return "\n".join(lines)

    def notify_changed(self) -> None:
        """Say the pane's text changed, for an open page to re-read it."""
        self.contentChanged.emit(self._finished)

    def _set_finished(self, finished: bool) -> None:
        finished = bool(finished)
        if finished == self._finished:
            return
        self._finished = finished
        self.save_button.setEnabled(finished)
        self.page_button.setEnabled(finished)
        self.contentChanged.emit(finished)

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

    def clear_job_results(self) -> None:
        # removeRow deletes the widgets it removes, so the text block is made
        # fresh on every fill instead of being reused and freed under us.
        while self._job_form.rowCount():
            self._job_form.removeRow(0)
        self._job_rows = []
        self._geometry = None
        self._geometry_label = "Final geometry"
        self._job_box.setVisible(False)

    def show_job_results(self, rows, geometry_text: str = "",
                         text_label: str = "Final geometry") -> None:
        """The rows this job type reports, each one a line of the output.

        A row whose value is None reads "not reported": the output did not
        contain it, and nothing here fills the gap.
        """
        self.clear_job_results()
        for title, value in rows:
            title_label = QLabel(title)
            value_label = QLabel(NOT_REPORTED if value is None else str(value))
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value_label.setObjectName("summaryValue")
            self._job_form.addRow(title_label, value_label)
            self._job_rows.append((title_label, value_label))
        if geometry_text:
            self._geometry_label = text_label or "Final geometry"
            self._geometry = QPlainTextEdit()
            self._geometry.setReadOnly(True)
            self._geometry.setObjectName("summaryGeometry")
            self._geometry.setMaximumHeight(110)
            self._geometry.setPlainText(geometry_text)
            self._job_form.addRow(QLabel(self._geometry_label), self._geometry)
        self._job_box.setVisible(bool(self._job_rows))
        # The rows are part of the summary, so an open page is told about them
        # as well as about the values above them.
        self.notify_changed()

    def show_idle(self) -> None:
        self._set_finished(False)
        self.clear_job_results()
        self._clear_values()
        self._set_status("No job has run yet.", "idle")
        self._note.setText("")

    def show_running(self) -> None:
        self._set_finished(False)
        self.clear_job_results()
        self._clear_values()
        self._set_status("Running…", "running")
        self._note.setText("")

    def show_problem(self, headline: str, finished: bool = False) -> None:
        """A run that never produced output: the reason, and nothing invented.

        ``finished`` says the pane still holds a result worth opening as a page
        or saving, which an opened record with a missing file does.
        """
        self._set_finished(finished)
        self.clear_job_results()
        self._clear_values()
        self._set_status(headline, "error")
        self._note.setText("")

    def show_summary(self, summary: Summary, end_line: str = "") -> None:
        if summary.input_rejection:
            # The run never started, so this is not a calculation that stopped
            # part-way, and the status says what ORCA refused.
            self._set_status(summary.input_rejection, "error")
        elif summary.terminated_normally:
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
        # Last, not first: the signal goes out after the pane holds this run's
        # values, so an open page is handed the summary and not the last one.
        self._set_finished(True)
