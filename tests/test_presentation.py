"""The Presentation button, and the deck it opens.

The deck is a file inside the package, collected into the exe the same way the
About portrait is, so the button works on a machine with no network and nothing
installed beside the program. These tests cover the file travelling with the
build, its ten slides and their speaker notes, the click writing it out and
handing it to the system viewer, and the button's place in the menu bar beside
About.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QSettings  # noqa: E402

from orca_workbench import dialogs  # noqa: E402


class DeckTests(unittest.TestCase):
    """The deck itself, as it sits in the package."""

    def test_the_deck_is_in_the_package(self):
        path = dialogs.presentation_path()
        self.assertTrue(path, "the package carries no presentation file")
        self.assertTrue(path.endswith(dialogs.PRESENTATION_NAME))
        self.assertGreater(os.path.getsize(path), 50000)

    def test_the_deck_is_a_real_pptx(self):
        with open(dialogs.presentation_path(), "rb") as handle:
            self.assertEqual(handle.read(2), b"PK")

    def test_the_deck_has_its_ten_slides_and_the_speaker_notes(self):
        with zipfile.ZipFile(dialogs.presentation_path()) as deck:
            names = deck.namelist()
        slides = [
            name for name in names
            if name.startswith("ppt/slides/slide") and name.endswith(".xml")
        ]
        notes = [name for name in names if "notesSlide" in name and name.endswith(".xml")]
        self.assertEqual(len(slides), 10)
        self.assertEqual(len(notes), 10, "the speaker notes did not travel with the deck")


    def test_the_frozen_build_finds_the_deck_where_pyinstaller_puts_it(self):
        import shutil

        bundle = tempfile.mkdtemp(prefix="meipass-")
        folder = os.path.join(bundle, "orca_workbench", "assets")
        os.makedirs(folder)
        target = os.path.join(folder, dialogs.PRESENTATION_NAME)
        shutil.copyfile(dialogs.presentation_path(), target)
        with mock.patch.object(sys, "_MEIPASS", bundle, create=True):
            self.assertEqual(dialogs.presentation_path(), target)


class OpenTests(unittest.TestCase):
    """The click: write the deck out, then hand it to the system viewer."""

    def test_the_click_writes_the_deck_and_opens_it(self):
        source = dialogs.presentation_path()
        with open(source, "rb") as handle:
            expected = handle.read()
        with mock.patch.object(
            dialogs.QDesktopServices, "openUrl", return_value=True
        ) as opened:
            path, problem = dialogs.open_presentation()
        self.assertEqual(problem, "", "the click reported a problem")
        self.assertTrue(path, "the click opened nothing")
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), expected)
        self.assertEqual(opened.call_count, 1)
        url = opened.call_args[0][0]
        self.assertTrue(url.isLocalFile())
        self.assertEqual(os.path.abspath(url.toLocalFile()), os.path.abspath(path))

    def test_the_temp_copy_is_reused_rather_than_piled_up(self):
        with mock.patch.object(dialogs.QDesktopServices, "openUrl", return_value=True):
            first, _ = dialogs.open_presentation()
            second, _ = dialogs.open_presentation()
        self.assertEqual(first, second)
        self.assertEqual(
            os.path.dirname(first),
            os.path.join(tempfile.gettempdir(), "orca-workbench-presentation"),
        )

    def test_a_build_without_the_deck_is_refused_rather_than_opened(self):
        with mock.patch.object(dialogs, "presentation_path", return_value=""):
            with mock.patch.object(
                dialogs.QDesktopServices, "openUrl", return_value=True
            ) as opened:
                self.assertEqual(dialogs.open_presentation(), ("", "missing"))
        self.assertEqual(opened.call_count, 0)

    def test_a_viewer_that_refuses_the_file_is_named_as_the_problem(self):
        with mock.patch.object(dialogs.QDesktopServices, "openUrl", return_value=False):
            path, problem = dialogs.open_presentation()
        self.assertEqual(problem, "viewer")
        self.assertTrue(os.path.exists(path), "the deck should still be written out")

    def test_a_deck_that_cannot_be_written_says_so(self):
        with mock.patch.object(dialogs.shutil, "copyfile", side_effect=OSError("no room")):
            self.assertEqual(dialogs.open_presentation(), ("", "copy"))


class ButtonTests(unittest.TestCase):
    """The button in the menu bar, and what the window does when it is pressed."""

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def window(self):
        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        folder = tempfile.mkdtemp(prefix="presentation-menu-")
        settings = Settings(QSettings(os.path.join(folder, "s.ini"), QSettings.IniFormat))
        return MainWindow(settings)

    def test_the_button_sits_in_the_menu_bar_beside_about(self):
        window = self.window()
        titles = [action.text() for action in window.menuBar().actions()]
        self.assertIn("&Presentation", titles)
        self.assertEqual(titles.index("&Presentation"), titles.index("&About") + 1)

    def test_pressing_the_button_opens_the_deck(self):
        window = self.window()
        with mock.patch.object(
            dialogs.QDesktopServices, "openUrl", return_value=True
        ) as opened:
            window.presentation_action.trigger()
        self.assertEqual(opened.call_count, 1)
        self.assertTrue(os.path.exists(opened.call_args[0][0].toLocalFile()))

    def test_pressing_it_without_a_deck_says_so_instead_of_doing_nothing(self):
        window = self.window()
        with mock.patch.object(dialogs, "presentation_path", return_value=""):
            with mock.patch(
                "orca_workbench.main_window.QMessageBox.warning"
            ) as warned:
                window.presentation_action.trigger()
        self.assertEqual(warned.call_count, 1)
        self.assertIn("does not carry", warned.call_args[0][2])


if __name__ == "__main__":
    unittest.main()
