"""The window's own dialogs: pasting a geometry, pointing the app at ORCA, and
the About page.

About is a page in the program, not a hand-off to a browser: everything it says
is in the build itself, so it reads the same with no internet and no browser.
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
import tempfile

from PySide6.QtCore import Qt, QUrl, qVersion
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QGroupBox,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from . import __version__
from .geometry import GeometryError, parse_geometry
from .settings import (
    DEFAULT_AVOGADRO_SOCKET,
    avogadro_candidates,
    candidate_paths,
    is_runnable,
)


class PasteGeometryDialog(QDialog):
    """Paste 'Element x y z' lines (or a whole .xyz) and see them checked."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Paste geometry")
        self.resize(460, 380)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("One atom per line: element, then x, y and z. An .xyz file "
                   "with its first line and comment line is fine too.")
        )
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("O   0.000000   0.000000   0.117300\n"
                                       "H   0.000000   0.757200  -0.469200\n"
                                       "H   0.000000  -0.757200  -0.469200")
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        layout.addWidget(self.editor)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setObjectName("inlineError")
        layout.addWidget(self.message)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, Qt.Horizontal, self
        )
        self.buttons.button(QDialogButtonBox.Ok).setText("Use this geometry")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

        self.editor.textChanged.connect(self._check)
        self._check()

    def _check(self) -> None:
        text = self.editor.toPlainText()
        ok = self.buttons.button(QDialogButtonBox.Ok)
        if not text.strip():
            self.message.setText("")
            ok.setEnabled(False)
            return
        try:
            atoms = parse_geometry(text)
        except GeometryError as error:
            self.message.setText(str(error))
            ok.setEnabled(False)
            return
        self.message.setText(f"{len(atoms)} atoms read.")
        ok.setEnabled(True)

    def geometry_text(self) -> str:
        return self.editor.toPlainText()


class SettingsDialog(QDialog):
    """Where the two programs live: the ORCA executable and Avogadro 2."""

    def __init__(self, orca_path: str, avogadro_path: str, socket_name: str,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Programs")
        self.resize(680, 520)

        layout = QVBoxLayout(self)

        # -- ORCA ------------------------------------------------------
        orca_box = QGroupBox("ORCA executable")
        orca_layout = QVBoxLayout(orca_box)
        orca_layout.addWidget(
            QLabel("The full path to the ORCA program (orca.exe on Windows). "
                   "It is remembered between runs.")
        )
        orca_row = QHBoxLayout()
        self.path_edit = QLineEdit(orca_path)
        orca_browse = QPushButton("Browse…")
        orca_browse.clicked.connect(lambda: self._browse(self.path_edit, "ORCA executable"))
        orca_row.addWidget(self.path_edit, 1)
        orca_row.addWidget(orca_browse)
        orca_layout.addLayout(orca_row)
        orca_search_row = QHBoxLayout()
        orca_search = QPushButton("Search this machine")
        orca_search.clicked.connect(self._search_orca)
        orca_search_row.addWidget(orca_search)
        orca_search_row.addStretch(1)
        orca_layout.addLayout(orca_search_row)
        self.found = QListWidget()
        self.found.itemDoubleClicked.connect(self._use_item)
        self.found.setMaximumHeight(120)
        orca_layout.addWidget(self.found)
        layout.addWidget(orca_box)

        # -- Avogadro --------------------------------------------------
        avo_box = QGroupBox("Avogadro 2")
        avo_layout = QVBoxLayout(avo_box)
        avo_layout.addWidget(
            QLabel("The 3D view is Avogadro's own window, driven over its local "
                   "socket. Point this at avogadro2.exe (2.1 or newer).")
        )
        avo_row = QHBoxLayout()
        self.avogadro_edit = QLineEdit(avogadro_path)
        avo_browse = QPushButton("Browse…")
        avo_browse.clicked.connect(
            lambda: self._browse(self.avogadro_edit, "Avogadro executable")
        )
        avo_row.addWidget(self.avogadro_edit, 1)
        avo_row.addWidget(avo_browse)
        avo_layout.addLayout(avo_row)
        avo_search_row = QHBoxLayout()
        avo_search = QPushButton("Search this machine")
        avo_search.clicked.connect(self._search_avogadro)
        avo_search_row.addWidget(avo_search)
        avo_search_row.addStretch(1)
        avo_layout.addLayout(avo_search_row)
        self.found_avogadro = QListWidget()
        self.found_avogadro.itemDoubleClicked.connect(self._use_avogadro_item)
        self.found_avogadro.setMaximumHeight(110)
        avo_layout.addWidget(self.found_avogadro)

        socket_row = QHBoxLayout()
        self.socket_edit = QLineEdit(socket_name)
        self.socket_edit.setToolTip(
            "The socket name this window uses. Its own Avogadro listens here, so "
            "an Avogadro you already have open is left alone."
        )
        socket_row.addWidget(QLabel("Socket name"))
        socket_row.addWidget(self.socket_edit, 1)
        avo_layout.addLayout(socket_row)
        layout.addWidget(avo_box)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # -- helpers -------------------------------------------------------
    def _browse(self, edit: QLineEdit, title: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, f"Select the {title}", edit.text())
        if path:
            edit.setText(path)

    def _fill(self, widget: QListWidget, paths: list[str]) -> None:
        widget.clear()
        runnable = 0
        for path in paths:
            usable = is_runnable(path)
            item = QListWidgetItem(("found: " if usable else "not there: ") + path)
            item.setData(Qt.UserRole, path)
            widget.addItem(item)
            runnable += 1 if usable else 0
        return runnable

    def _search_orca(self) -> None:
        runnable = self._fill(self.found, candidate_paths())
        self.message.setText(
            f"{runnable} usable ORCA program(s) found. Double-click one to use it."
            if runnable else
            "No ORCA program was found in those places. Use Browse… to point at "
            "orca.exe yourself."
        )

    def _search_avogadro(self) -> None:
        runnable = self._fill(self.found_avogadro, avogadro_candidates())
        self.message.setText(
            f"{runnable} usable Avogadro program(s) found. Double-click one to use it."
            if runnable else
            "No Avogadro program was found in those places. Install Avogadro 2.1 "
            "from https://two.avogadro.cc/ or use Browse…."
        )

    def _use_item(self, item: QListWidgetItem) -> None:
        self.path_edit.setText(str(item.data(Qt.UserRole)))

    def _use_avogadro_item(self, item: QListWidgetItem) -> None:
        self.avogadro_edit.setText(str(item.data(Qt.UserRole)))

    # -- answers -------------------------------------------------------
    def chosen_path(self) -> str:
        return self.path_edit.text().strip()

    def chosen_avogadro_path(self) -> str:
        return self.avogadro_edit.text().strip()

    def chosen_socket_name(self) -> str:
        return self.socket_edit.text().strip() or DEFAULT_AVOGADRO_SOCKET


class InputFileDialog(QDialog):
    """The input file as it is on disk, with what was and was not taken from it."""

    def __init__(self, path: str, text: str, recognised, not_mapped,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Your input file")
        self.resize(720, 620)
        layout = QVBoxLayout(self)

        heading = QLabel(
            f"{path}\n\nThe text below is your file exactly as it is on disk. "
            "While the form is untouched, Run writes this text out again "
            "unchanged; nothing here is rewritten."
        )
        heading.setWordWrap(True)
        layout.addWidget(heading)

        taken = QGroupBox("Taken into the form")
        taken_layout = QVBoxLayout(taken)
        taken_text = QLabel(
            "\n".join(f"\u2022 {item}" for item in recognised)
            if recognised else "Nothing on the simple line could be mapped."
        )
        taken_text.setWordWrap(True)
        taken_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        taken_layout.addWidget(taken_text)
        layout.addWidget(taken)

        left = QGroupBox("Not carried into a regenerated input")
        left_layout = QVBoxLayout(left)
        left_text = QLabel(
            "\n".join(f"\u2022 {item}" for item in not_mapped)
            if not_mapped else
            "Nothing: every line of this file was mapped onto the form."
        )
        left_text.setWordWrap(True)
        left_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_layout.addWidget(left_text)
        layout.addWidget(left)

        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setLineWrapMode(QPlainTextEdit.NoWrap)
        view.setPlainText(text)
        layout.addWidget(view, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class TextInputDialog(QDialog):
    """One line of text: a chemical name, a SMILES or an InChI."""

    def __init__(self, title: str, prompt: str, placeholder: str = "",
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 0)
        layout = QVBoxLayout(self)
        label = QLabel(prompt)
        label.setWordWrap(True)
        layout.addWidget(label)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.returnPressed.connect(self.accept)
        layout.addWidget(self.edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def text(self) -> str:
        return self.edit.text().strip()

    def set_text(self, text: str) -> None:
        self.edit.setText(text)


ABOUT_DESCRIPTION = (
    "A window for running ORCA 7 jobs on a molecule you already have: it opens "
    "an .xyz, .mol, .sdf or .pdb geometry, writes the ORCA input for the job "
    "type you pick, runs the ORCA executable you point it at, streams the output "
    "into the window, and reads the important numbers back out of it. It draws "
    "the structure, the spectra and the orbitals itself, so nothing has to be "
    "installed beside it."
)

ABOUT_AUTHOR = (
    "Elshafie A.M. Gad\n"
    "Professor of Petroleum & Petrochemicals, Egyptian Petroleum Research "
    "Institute, Cairo."
)

# The program is released under GPL-3.0, the licence in the LICENSE file at the
# top of the repository, so the page names it and repeats the warranty
# disclaimer the licence carries.
ABOUT_LICENCE = (
    "GPL-3.0. This program comes with no warranty, as the licence says."
)

# The portrait is a file in the package, collected into the exe by the
# PyInstaller spec, so the page shows it with no network and nothing to load
# from disk beside the program. The site holds one size, 323x445, so the page
# draws it smaller than that and never upscales it into a blur.
PORTRAIT_WIDTH = 96
PORTRAIT_NAME = "portrait.jpeg"


def portrait_path() -> str:
    """Where the portrait is: in a copy from source, or inside the exe."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, "assets", PORTRAIT_NAME)]
    bundle = getattr(sys, "_MEIPASS", "")
    if bundle:
        candidates.insert(
            0, os.path.join(bundle, "orca_workbench", "assets", PORTRAIT_NAME)
        )
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return ""


def portrait_pixmap(ratio: float = 2.0) -> QPixmap | None:
    """The portrait at ``ratio`` device pixels per point, or None.

    It is built for a high-DPI screen and carries its own device pixel ratio, so
    a 2x display gets every pixel of it and a 1x display draws it down, sharp
    either way.
    """
    path = portrait_path()
    if not path:
        return None
    source = QPixmap(path)
    if source.isNull():
        return None
    width = int(round(PORTRAIT_WIDTH * ratio))
    height = int(round(width * source.height() / source.width()))
    scaled = source.scaled(
        width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation
    )
    scaled.setDevicePixelRatio(ratio)
    return scaled


# The deck is a file in the package too, collected into the exe by the same
# spec that collects the portrait, so the Presentation button works with no
# network and nothing to download. It is written out to a temp path on the
# click and handed to whatever program the machine uses for a .pptx.
PRESENTATION_NAME = "ORCA-Workbench-presentation.pptx"


def presentation_path() -> str:
    """Where the deck is: in a copy from source, or inside the exe."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, "assets", PRESENTATION_NAME)]
    bundle = getattr(sys, "_MEIPASS", "")
    if bundle:
        candidates.insert(
            0, os.path.join(bundle, "orca_workbench", "assets", PRESENTATION_NAME)
        )
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return ""


def presentation_temp_path() -> str:
    """The stable temp path the deck is written to before it is opened.

    One path, reused: a second click overwrites the copy rather than leaving a
    pile of decks in the temp folder, and a viewer that is already open on the
    old file gets the current one next time.
    """
    folder = os.path.join(tempfile.gettempdir(), "orca-workbench-presentation")
    return os.path.join(folder, PRESENTATION_NAME)


def open_presentation() -> tuple[str, str]:
    """Write the deck out and hand it to the system's default viewer.

    Returns ``(path, problem)``. ``path`` is "" when the build carries no deck.
    ``problem`` is "" when the deck reached the viewer, and otherwise says which
    of the three things went wrong: "missing", "copy" or "viewer". The window
    turns that into a sentence, because a button that fails silently, or blames
    the wrong thing, is worse than no button at all.
    """
    source = presentation_path()
    if not source:
        return "", "missing"
    target = presentation_temp_path()
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
    except OSError:
        return "", "copy"
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(target)):
        return target, "viewer"
    return target, ""


ABOUT_LINKS = (
    ("Author's site", "https://eamgad.github.io/"),
    ("Releases", "https://github.com/eamgad/eamgad.github.io/releases"),
)


class AboutDialog(QDialog):
    """What this build is, in the build, with the links as copyable text."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About ORCA Workbench")
        self.resize(620, 520)

        layout = QVBoxLayout(self)

        # The portrait sits beside the name, not above it: the page is about the
        # build, and the photo is there to say whose it is.
        header = QHBoxLayout()
        header.setSpacing(14)
        self.portrait_label = QLabel()
        self.portrait_label.setObjectName("aboutPortrait")
        self.portrait_label.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        pixmap = portrait_pixmap()
        if pixmap is None:
            self.portrait_label.hide()
        else:
            self.portrait_label.setPixmap(pixmap)
            self.portrait_label.setFixedSize(
                PORTRAIT_WIDTH,
                int(round(PORTRAIT_WIDTH * pixmap.height() / pixmap.width())),
            )
            self.portrait_label.setAccessibleName("Portrait of Prof. Dr Elshafie Gad")
            self.portrait_label.setToolTip("Prof. Dr Elshafie Gad")
        header.addWidget(self.portrait_label)

        heading = QVBoxLayout()
        heading.setSpacing(6)
        self.title_label = QLabel(f"ORCA Workbench {__version__}")
        title_font = self.title_label.font()
        title_font.setPointSize(title_font.pointSize() + 7)
        title_font.setBold(True)
        self.title_label.setFont(title_font)
        self.title_label.setObjectName("aboutTitle")
        heading.addWidget(self.title_label)

        self.build_label = QLabel(self.build_text())
        self.build_label.setObjectName("hint")
        self.build_label.setWordWrap(True)
        heading.addWidget(self.build_label)
        heading.addStretch(1)
        header.addLayout(heading, 1)
        layout.addLayout(header)

        facts = QFormLayout()
        facts.setLabelAlignment(Qt.AlignLeft | Qt.AlignTop)
        facts.setHorizontalSpacing(14)
        facts.setVerticalSpacing(7)
        self.version_value = QLabel(__version__)
        self.version_value.setObjectName("summaryValue")
        facts.addRow(QLabel("Version"), self.version_value)
        self.running_value = QLabel(self.running_text())
        self.running_value.setObjectName("summaryValue")
        self.running_value.setWordWrap(True)
        facts.addRow(QLabel("Running"), self.running_value)
        self.author_value = QLabel(ABOUT_AUTHOR)
        self.author_value.setObjectName("summaryValue")
        self.author_value.setWordWrap(True)
        facts.addRow(QLabel("Author"), self.author_value)
        self.licence_value = QLabel(ABOUT_LICENCE)
        self.licence_value.setObjectName("summaryValue")
        self.licence_value.setWordWrap(True)
        facts.addRow(QLabel("Licence"), self.licence_value)
        layout.addLayout(facts)

        description = QLabel(ABOUT_DESCRIPTION)
        description.setWordWrap(True)
        description.setObjectName("summaryValue")
        layout.addWidget(description)

        links_box = QGroupBox("Links")
        links_layout = QVBoxLayout(links_box)
        links_layout.addWidget(QLabel(
            "Select the text and copy it, or use Copy. Nothing is opened for you."
        ))
        self.link_edits: list[QLineEdit] = []
        for title, url in ABOUT_LINKS:
            row = QHBoxLayout()
            label = QLabel(title)
            label.setMinimumWidth(96)
            edit = QLineEdit(url)
            edit.setReadOnly(True)
            edit.setCursorPosition(0)
            edit.setToolTip("Read-only text: select it, or press Copy.")
            copy = QPushButton("Copy")
            copy.clicked.connect(lambda _checked=False, e=edit: self.copy_link(e))
            row.addWidget(label)
            row.addWidget(edit, 1)
            row.addWidget(copy)
            links_layout.addLayout(row)
            self.link_edits.append(edit)
        layout.addWidget(links_box)
        layout.addStretch(1)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Close, Qt.Horizontal, self)
        self.buttons.button(QDialogButtonBox.Close).setText("Close")
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.accept)
        layout.addWidget(self.buttons)

    def build_text(self) -> str:
        """Which build this is, said plainly, from the running program."""
        if getattr(sys, "frozen", False):
            return ("This is the packaged Windows build: the program is the exe "
                    "itself, with no Python needed beside it.")
        return ("This is a copy run from source, so its version is whatever "
                "the orca_workbench package in the folder it was started from "
                "says.")

    def running_text(self) -> str:
        parts = [f"Python {platform.python_version()}", f"Qt {qVersion()}"]
        if getattr(sys, "frozen", False):
            parts.insert(0, "packaged exe")
        return ", ".join(parts)

    def copy_link(self, edit: QLineEdit) -> None:
        clipboard = self.clipboard()
        if clipboard is not None:
            clipboard.setText(edit.text())

    def clipboard(self):
        from PySide6.QtWidgets import QApplication

        return QApplication.clipboard()

    def text(self) -> str:
        """Everything the page says, as plain text (used by the tests)."""
        return "\n".join(
            [
                self.title_label.text(),
                self.build_label.text(),
                "Version: " + self.version_value.text(),
                "Running: " + self.running_value.text(),
                "Author: " + self.author_value.text(),
                "Licence: " + self.licence_value.text(),
                self.description_text(),
            ]
        )

    def description_text(self) -> str:
        return ABOUT_DESCRIPTION
