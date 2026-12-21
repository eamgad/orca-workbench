"""Application setup: style, window, event loop."""
from __future__ import annotations

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .settings import APP_NAME, ORG_NAME

STYLESHEET = """
QWidget { font-size: 13px; color: #1d2430; }
QMainWindow, QDialog { background: #f4f6f8; }
QMenuBar { background: #ffffff; border-bottom: 1px solid #dde2e8; }
QToolBar { background: #ffffff; border-bottom: 1px solid #dde2e8; spacing: 6px; padding: 4px; }
QStatusBar { background: #ffffff; border-top: 1px solid #dde2e8; color: #4a5462; }
QGroupBox {
    background: #ffffff;
    border: 1px solid #d7dce3;
    border-radius: 8px;
    margin-top: 16px;
    padding: 10px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 5px;
    color: #3a4454;
    font-weight: 800;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #c8cfd8;
    border-radius: 5px;
    padding: 5px 11px;
}
QPushButton:hover { background: #f2f5f9; }
QPushButton:pressed { background: #e6ebf1; }
QPushButton:disabled { color: #9aa3ae; border-color: #e1e5ea; }
QComboBox, QLineEdit, QSpinBox {
    background: #ffffff;
    border: 1px solid #c8cfd8;
    border-radius: 5px;
    padding: 4px 6px;
}
QPlainTextEdit {
    background: #fbfcfd;
    border: 1px solid #d7dce3;
    border-radius: 5px;
    selection-background-color: #cfe3ff;
}
QTableView {
    background: #ffffff;
    border: 1px solid #d7dce3;
    border-radius: 5px;
    gridline-color: #eef1f5;
    alternate-background-color: #f8fafc;
}
QHeaderView::section {
    background: #eef1f5;
    border: none;
    border-right: 1px solid #e2e7ed;
    padding: 5px 6px;
    color: #3a4454;
    font-weight: 800;
}
#fileLabel { font-weight: 800; }
#hint { color: #6b7480; }
#summaryValue { color: #1d2430; }
#summaryStatus { font-weight: 800; }
#summaryStatus[tone="ok"] { color: #17703a; }
#summaryStatus[tone="error"] { color: #b42318; }
#summaryStatus[tone="running"] { color: #8a5a00; }
#summaryStatus[tone="idle"] { color: #4a5462; }
#summaryNote { color: #6b7480; font-size: 12px; }
#banner {
    background: #fdecea;
    border: 1px solid #f0c2bc;
    border-radius: 6px;
    color: #8a1c13;
    padding: 9px 11px;
}
#inlineError { color: #b42318; }
#paneStatus { color: #4a5462; }
#paneStatus[tone="ok"] { color: #17703a; }
#paneStatus[tone="warn"] { color: #8a5a00; }
#paneError {
    background: #fdecea;
    border: 1px solid #f0c2bc;
    border-radius: 6px;
    color: #8a1c13;
    padding: 7px 9px;
}
#viewport {
    background: #121216;
    border: 1px solid #2a2d35;
    border-radius: 6px;
    color: #9aa3ae;
}
"""


def build_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName("ORCA Workbench")
    app.setStyle("Fusion")
    # One place sets the weight: every widget that does not ask for its own
    # inherits this, so the whole window is bold without touching each widget.
    font = app.font()
    font.setWeight(QFont.Weight.Bold)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)
    return app


def selftest(argv: list[str] | None = None) -> int:
    """Start the window with nobody at the keyboard, say what came up, exit.

    The Windows build runs this against the frozen exe, so "it starts and the
    window exists" is checked on a real Windows machine and not inferred from a
    successful PyInstaller exit code. Settings go to a throwaway file so the
    check cannot touch the user's own preferences.
    """
    import os
    import tempfile

    from PySide6.QtCore import QSettings, qVersion

    from .geometry import parse_geometry
    from .settings import Settings, find_avogadro, find_orca

    app = build_app(argv or [])
    settings_file = os.path.join(tempfile.gettempdir(), "orca-workbench-selftest.ini")
    settings = Settings(QSettings(settings_file, QSettings.IniFormat))
    window = MainWindow(settings)
    window.set_atoms(
        parse_geometry(
            "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
        ),
        "selftest",
    )
    window.show()
    app.processEvents()

    orca, orca_places = find_orca()
    avogadro, avogadro_places = find_avogadro()
    parts = [
        f"window={window.windowTitle()}",
        f"size={window.size().width()}x{window.size().height()}",
        f"atoms={window.atom_model.rowCount()}",
        f"input_lines={len(window.input_preview.toPlainText().splitlines())}",
        f"summary={window.summary.status_text()}",
        f"pane={window.avogadro.status_text()[:28]}",
        f"orca={orca or 'not found'} ({len(orca_places)} places)",
        f"avogadro={avogadro or 'not found'} ({len(avogadro_places)} places)",
        f"qt={qVersion()}",
        f"fontweight={int(app.font().weight())}",
        f"summaryfontweight={int(window.summary._values['energy_eh'].font().weight())}",
        f"frozen={getattr(sys, 'frozen', False)}",
    ]
    print("SELFTEST OK | " + " | ".join(parts))
    window.close()
    app.processEvents()
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    if "--selftest" in arguments:
        return selftest(arguments)
    app = build_app(arguments)
    window = MainWindow()
    window.show()
    return app.exec()
