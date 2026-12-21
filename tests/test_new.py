"""File > New: an empty window with nothing left behind."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

WATER = "3\nwater\nO 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n"

INPUT = """! B3LYP def2-SVP Opt

%pal nprocs 8 end

* xyz 0 1
O   0.00000000   0.00000000   0.11730000
H   0.00000000   0.75720000  -0.46920000
H   0.00000000  -0.75720000  -0.46920000
*
"""


class NewJobTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def setUp(self):
        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        self.window = MainWindow(settings)
        self.window.show()
        self.window.show_input_dialog = lambda: None
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def answer(self, yes: bool) -> None:
        """Stand in for the one question New asks."""
        from PySide6.QtWidgets import QMessageBox

        asked = {"count": 0}

        def fake_question(*args, **kwargs):
            asked["count"] += 1
            return QMessageBox.Yes if yes else QMessageBox.No

        real = QMessageBox.question
        QMessageBox.question = staticmethod(fake_question)
        self.addCleanup(lambda: setattr(QMessageBox, "question", real))
        self.asked = asked

    def refuse_to_ask(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        def boom(*args, **kwargs):
            raise AssertionError("New asked when there was nothing to lose")

        real = QMessageBox.question
        QMessageBox.question = staticmethod(boom)
        self.addCleanup(lambda: setattr(QMessageBox, "question", real))

    def test_new_on_an_empty_window_does_not_ask(self):
        self.refuse_to_ask()
        self.window.new_job()
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 0)

    def test_new_asks_once_and_clears_when_he_says_yes(self):
        self.window.load_geometry_file(self.write("water.xyz", WATER))
        self.window.log_view.appendPlainText("--- something from before")
        self.answer(True)
        self.window.new_job()
        self.app.processEvents()
        self.assertEqual(self.asked["count"], 1)
        self.assertEqual(len(self.window.atoms), 0)
        self.assertEqual(self.window.file_label.text(), "No file loaded")
        self.assertEqual(self.window.log_view.toPlainText(), "")
        # A fresh window has no geometry, so the pane says so rather than sitting
        # blank; what matters is that nothing from the cleared job is left in it.
        self.assertNotIn("water", self.window.input_preview.toPlainText())
        self.assertIn("No job has run yet", self.window.summary.status_text())

    def test_new_keeps_everything_when_he_says_no(self):
        self.window.load_geometry_file(self.write("water.xyz", WATER))
        self.answer(False)
        self.window.new_job()
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 3)

    def test_new_refuses_while_a_job_is_running(self):
        self.window.load_geometry_file(self.write("water.xyz", WATER))
        real = self.window.runner.is_running
        self.window.runner.is_running = lambda: True
        try:
            self.answer(True)
            self.window.new_job()
            self.app.processEvents()
            self.assertIn("A job is running", self.window.banner.text())
            self.assertEqual(len(self.window.atoms), 3)
            self.assertEqual(self.asked["count"], 0)
        finally:
            self.window.runner.is_running = real

    def test_new_forgets_an_opened_input(self):
        path = self.write("water.inp", INPUT)
        self.assertTrue(self.window.load_orca_input(path))
        self.answer(True)
        self.window.new_job()
        self.app.processEvents()
        self.assertIsNone(self.window.opened_input)
        self.assertIsNone(self.window.opened_mapping)
        self.assertIsNone(self.window.opened_signature)
        self.assertTrue(self.window.show_input_button.isHidden())
        self.assertNotIn("recognised", self.window.log_view.toPlainText())

    def test_new_puts_the_form_back_to_its_defaults(self):
        defaults = self.window.form_state()
        self.window.method_box.setCurrentText("PBE0")
        self.window.charge_spin.setValue(3)
        self.window.extra_edit.setText("RIJCOSX def2/J")
        self.window.load_geometry_file(self.write("water.xyz", WATER))
        self.answer(True)
        self.window.new_job()
        self.app.processEvents()
        self.assertEqual(self.window.form_state(), defaults)

    def test_new_forgets_the_last_run(self):
        class FakeResult:
            output_text = "some ORCA output"

        self.window._last_result = FakeResult()
        self.window._update_analysis_actions()
        self.answer(True)
        self.window.new_job()
        self.app.processEvents()
        self.assertIsNone(self.window._last_result)
        for action in self.window.analysis_actions.values():
            self.assertFalse(action.isEnabled())

    def test_new_clears_the_picture_from_avogadro(self):
        self.window.load_geometry_file(self.write("water.xyz", WATER))
        self.answer(True)
        self.window.new_job()
        self.app.processEvents()
        self.assertFalse(self.window.avogadro.has_picture())


if __name__ == "__main__":
    unittest.main()
