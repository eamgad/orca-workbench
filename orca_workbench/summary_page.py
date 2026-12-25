"""The summary as a page of its own: whole, resizable, scrollable, copyable.

The pane beside the log is a column, and a chain's summary is longer than a
column can show at once. This window shows the same text with nothing cut off,
takes any size he drags it to, and carries the two things worth doing with it:
copy it, or save the whole report.
"""
from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
)


class SummaryPage(QDialog):
    """The summary text, whole, in a window he can size."""

    def __init__(self, text: str, parent=None, save=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Summary")
        self.resize(780, 680)
        self._save = save

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.view.setObjectName("summaryPage")
        self.view.setPlainText(text)
        layout.addWidget(self.view, 1)

        buttons = QHBoxLayout()
        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip(
            "Put the whole summary on the clipboard, exactly as it is here."
        )
        self.copy_button.clicked.connect(self.copy_all)
        buttons.addWidget(self.copy_button)
        self.save_button = QPushButton("Save report…")
        self.save_button.setToolTip(
            "Write the run as one text file: header, this summary, then every "
            "output file the run produced."
        )
        self.save_button.clicked.connect(self.save_report)
        buttons.addWidget(self.save_button)
        self.note = QLabel("")
        self.note.setObjectName("summaryNote")
        buttons.addWidget(self.note, 1)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    # -- what the buttons do -------------------------------------------
    def text(self) -> str:
        return self.view.toPlainText()

    def set_text(self, text: str) -> None:
        """Replace the text, keeping the reader where they were in it."""
        if text == self.view.toPlainText():
            return
        position = self.view.verticalScrollBar().value()
        self.view.setPlainText(text)
        self.view.verticalScrollBar().setValue(position)

    def copy_all(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.text())
            self.note.setText("Copied to the clipboard.")

    def save_report(self) -> None:
        if self._save is not None:
            self._save()
