"""Avogadro's own picture of the geometry, and the buttons that move it.

Avogadro is a separate program with its own window and its own idea of the
molecule; this page shows what it drew. The window's own 3D view is the
"3D structure" tab, which needs nothing installed, so this page says which of
the two it is rather than calling itself the 3D view.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

IDLE_TEXT = (
    "Avogadro is a separate program and it is not running. The 3D structure on "
    "its own tab draws the same geometry and needs nothing installed. Send the "
    "geometry here, or press Open Avogadro to start it; Take back brings the "
    "result into the table."
)


class AvogadroPane(QGroupBox):
    """Shows what Avogadro drew, and offers the four moves."""

    open_requested = Signal()
    send_requested = Signal()
    pull_requested = Signal()
    refresh_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__("Avogadro 2 - a separate program", parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.open_button = QPushButton("Open Avogadro")
        self.send_button = QPushButton("Send to Avogadro")
        self.pull_button = QPushButton("Take back")
        self.refresh_button = QPushButton("Refresh picture")
        self.open_button.setToolTip("Start Avogadro and connect to it.")
        self.send_button.setToolTip("Send the table's geometry into Avogadro.")
        self.pull_button.setToolTip("Read the geometry back out of Avogadro.")
        self.refresh_button.setToolTip("Ask Avogadro for a fresh picture of its view.")
        for button in (
            self.open_button,
            self.send_button,
            self.pull_button,
            self.refresh_button,
        ):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)

        self.open_button.clicked.connect(self.open_requested)
        self.send_button.clicked.connect(self.send_requested)
        self.pull_button.clicked.connect(self.pull_requested)
        self.refresh_button.clicked.connect(self.refresh_requested)

        self.status = QLabel(IDLE_TEXT)
        self.status.setWordWrap(True)
        self.status.setObjectName("paneStatus")
        self.status.setProperty("tone", "idle")
        layout.addWidget(self.status)

        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setObjectName("paneError")
        self.error.hide()
        layout.addWidget(self.error)

        self.image = QLabel("No Avogadro picture yet.")
        self.image.setObjectName("viewport")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumHeight(200)
        self.image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        layout.addWidget(self.image, 1)
        self._pixmap: QPixmap | None = None

    # -- status --------------------------------------------------------
    def status_text(self) -> str:
        return self.status.text()

    def error_text(self) -> str:
        return self.error.text()

    def set_status(self, text: str, tone: str = "idle") -> None:
        self.status.setText(text)
        self.status.setProperty("tone", tone)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def show_problem(self, text: str) -> None:
        self.error.setText(text)
        self.error.show()

    def clear_problem(self) -> None:
        self.error.clear()
        self.error.hide()

    def set_busy(self, busy: bool) -> None:
        for button in (
            self.open_button,
            self.send_button,
            self.pull_button,
            self.refresh_button,
        ):
            button.setEnabled(not busy)

    # -- the picture ---------------------------------------------------
    def set_picture(self, path: str) -> bool:
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.show_problem(f"Avogadro's picture at {path} could not be read.")
            return False
        self._pixmap = pixmap
        self._rescale()
        return True

    def clear_picture(self) -> None:
        """Forget the picture, for a window that has started again."""
        self._pixmap = None
        self.image.setText("No picture yet.")
        self.image.setPixmap(QPixmap())

    def has_picture(self) -> bool:
        return self._pixmap is not None

    def picture_size(self) -> tuple[int, int]:
        width = max(640, self.image.width())
        height = max(400, self.image.height())
        return width, height

    def _rescale(self) -> None:
        if self._pixmap is None:
            return
        scaled = self._pixmap.scaled(
            self.image.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.image.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rescale()
