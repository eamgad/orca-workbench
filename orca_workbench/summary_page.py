"""The summary as a page of its own: whole, resizable, scrollable, copyable.

The pane beside the log is a column, and a chain's summary is longer than a
column can show at once. This window shows the same text with nothing cut off,
takes any size he drags it to, and carries the two things worth doing with it:
copy it, or save the whole report.
"""
from __future__ import annotations

import os

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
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

        # The charts this file supports, under the words. A file with none of a
        # kind simply has none of it here: no empty frames.
        self.charts: list = []
        self.charts_box = QWidget()
        self.charts_layout = QVBoxLayout(self.charts_box)
        self.charts_layout.setContentsMargins(0, 0, 0, 0)
        self.charts_layout.setSpacing(10)
        self.charts_area = QScrollArea()
        self.charts_area.setWidgetResizable(True)
        self.charts_area.setWidget(self.charts_box)
        self.charts_area.setMinimumHeight(220)
        self.charts_area.hide()
        layout.addWidget(self.charts_area, 2)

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

    def set_charts(self, charts) -> None:
        """Show these charts under the text, each with its own Save PNG."""
        while self.charts_layout.count():
            item = self.charts_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Out of the window at once, not at the next event loop pass:
                # a chart that lingers for a frame can paint over its neighbour.
                widget.setParent(None)
                widget.deleteLater()
        self.charts = list(charts or [])
        for chart in self.charts:
            holder = QWidget()
            row = QVBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)
            row.addWidget(chart)
            buttons = QHBoxLayout()
            buttons.addStretch(1)
            save = QPushButton("Save PNG…")
            save.setToolTip(f"Write this chart ({chart.title}) to a PNG file.")
            save.clicked.connect(
                lambda _checked=False, widget=chart: self.save_chart(widget)
            )
            buttons.addWidget(save)
            row.addLayout(buttons)
            self.charts_layout.addWidget(holder)
        self.charts_area.setVisible(bool(self.charts))

    def save_chart(self, chart) -> None:
        stem = os.path.join(os.path.expanduser("~"),
                            chart.title.lower().replace(" ", "_") + ".png")
        path, _chosen = QFileDialog.getSaveFileName(
            self, f"Save {chart.title} as PNG", stem, "PNG image (*.png)"
        )
        if not path:
            return
        if chart.save_png(path):
            self.note.setText(f"Chart written to {path}.")
        else:
            self.note.setText(f"The chart could not be written to {path}.")

    def copy_all(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.text())
            self.note.setText("Copied to the clipboard.")

    def save_report(self) -> None:
        if self._save is not None:
            self._save()
