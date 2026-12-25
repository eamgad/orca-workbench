"""File > Open output and the recent runs list.

An output opened this way has to behave exactly like a finished run: the
summary fills, the Job > analysis items come alive, and the window says which
file it is describing. The recent list reopens the same path, survives a
restart, and an entry whose file has gone is shown as missing and does nothing.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from unittest import mock  # noqa: E402

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QPushButton  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

WATER_OUT = os.path.join(HERE, "fixtures", "water_optfreq.out")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")


class DialogFilterTests(unittest.TestCase):
    """One filter for every Open, and its default entry hides nothing.

    His dialog listed only .GS.hess, .inp, .out, .property.txt and .spectrum,
    and only All files revealed them: a file the app can read must never need
    All files.
    """

    def test_the_first_filter_lists_everything_the_readers_accept(self):
        filters = MainWindow.OUTPUT_DIALOG_FILTER.split(";;")
        first = filters[0]
        for pattern in ("*.out", "*.log", "*.txt", "*.inp", "*.xyz", "*.mol",
                        "*.sdf", "*.pdb", "*.spectrum", "*.cube", "*.hess"):
            self.assertIn(pattern, first)
        self.assertEqual(filters[-1], "All files (*)")

    def test_every_open_uses_the_same_filter(self):
        from orca_workbench import main_window
        self.assertIs(MainWindow.OUTPUT_DIALOG_FILTER, main_window.OPEN_FILTER)

    def test_the_records_have_an_entry_of_their_own(self):
        filters = MainWindow.OUTPUT_DIALOG_FILTER.split(";;")
        self.assertTrue(any("run records" in entry.lower() and "*.txt" in entry
                            for entry in filters), filters)


class MenuOpenTests(unittest.TestCase):
    """Every menu entry that opens something asks for a file when it is chosen.

    The test triggers the menu action itself, not the handler: an entry whose
    handler raises (a name that is not there, a dialog asked with a broken
    argument) does nothing at all when chosen, and a test that called the
    handler directly would have passed while File > Open output was dead.
    """

    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        settings = Settings(QSettings(os.path.join(self.folder, "s.ini"),
                                      QSettings.IniFormat))
        settings.set_last_directory(self.folder)
        self.window = MainWindow(settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def menu_action(self, text: str):
        for menu in self.window.menuBar().actions():
            if menu.text().replace("&", "") != "File":
                continue
            for action in menu.menu().actions():
                if action.text().replace("&", "").startswith(text):
                    return action
        self.fail(f"no File > {text} entry")

    def test_file_open_output_asks_for_a_file(self):
        action = self.menu_action("Open output")
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("", "")) as asked:
            action.trigger()
        self.assertEqual(asked.call_count, 1)
        title, start, filters = asked.call_args[0][1:4]
        self.assertEqual(title, "Open an output")
        self.assertIn("*.out", filters)
        self.assertIn("*.txt", filters)
        self.assertIn("*.inp", filters)
        self.assertIn("*.spectrum", filters)

    def test_file_open_asks_for_a_geometry(self):
        action = self.menu_action("Open…")
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("", "")) as asked:
            action.trigger()
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(asked.call_args[0][1], "Open a geometry")
        self.assertIn("*.xyz", asked.call_args[0][3])
        self.assertIn("*.out", asked.call_args[0][3])

    def test_file_open_orca_input_asks_for_a_file(self):
        action = self.menu_action("Open ORCA input")
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("", "")) as asked:
            action.trigger()
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(asked.call_args[0][1], "Open ORCA input")
        self.assertIn("*.inp", asked.call_args[0][3])
        self.assertIn("*.txt", asked.call_args[0][3])

    # -- Open output is available whatever is open in the window ----------
    def test_open_output_is_available_with_a_chain_record_open(self):
        record = os.path.join(HERE, "data", "benzene_esd_chain.txt")
        self.assertTrue(self.window.load_output_file(record))
        self.app.processEvents()
        self.assertTrue(self.window.open_output_action.isEnabled())
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(record, "")) as asked:
            self.menu_action("Open output").trigger()
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(asked.call_args[0][1], "Open an output")
        # The list starts in the folder of the document that is open.
        self.assertEqual(os.path.abspath(asked.call_args[0][2]),
                         os.path.dirname(os.path.abspath(record)))
        self.assertGreaterEqual(self.window.summary.file_box.count(), 1)

    def test_open_output_is_available_with_an_output_open(self):
        self.assertTrue(self.window.load_output_file(WATER_OUT))
        self.app.processEvents()
        self.assertTrue(self.window.open_output_action.isEnabled())
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(WATER_OUT, "")) as asked:
            self.menu_action("Open output").trigger()
        self.assertEqual(asked.call_count, 1)
        self.assertGreaterEqual(self.window.summary.file_box.count(), 1)

    def test_open_output_is_available_with_nothing_open(self):
        self.assertFalse(self.window.atoms)
        self.assertTrue(self.window.open_output_action.isEnabled())
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("", "")) as asked:
            self.menu_action("Open output").trigger()
        self.assertEqual(asked.call_count, 1)

    def test_a_cube_is_named_as_a_cube_and_not_as_text(self):
        """A cube is a file the app understands; the refusal must say so.

        Opening one from File > Open used to say the file "is text, not an ORCA
        output", which is the app refusing something it knows perfectly well.
        """
        cube = os.path.join(HERE, "data", "benzene_sp_mo20a.cube")
        problems: list[str] = []
        self.window.show_problem = problems.append
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(cube, "")):
            self.menu_action("Open…").trigger()
        self.assertEqual(len(problems), 1)
        self.assertIn("is an ORCA cube", problems[0])
        self.assertIn("HOMO and LUMO", problems[0])
        self.assertNotIn("is text", problems[0])

    def test_open_output_refuses_a_cube_as_a_cube_and_loads_nothing(self):
        """A cube offered to the output entry is refused, and nothing follows it.

        He picked Benzene_sp.mo20a.cube in File > Open output and the window
        built an empty document: every field "not reported", no geometry, and
        then a banner saying the file was not an output. A refusal has to leave
        the window exactly as it was.
        """
        cube = os.path.join(HERE, "data", "benzene_sp_mo20a.cube")
        self.assertTrue(self.window.load_output_file(WATER_OUT))
        self.app.processEvents()
        before_title = self.window.windowTitle()
        before_rows = self.window.atom_model.rowCount()
        before_summary = self.window.summary.as_text()
        problems: list[str] = []
        self.window.show_problem = problems.append
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(cube, "")):
            self.menu_action("Open output").trigger()
        self.app.processEvents()
        self.assertEqual(len(problems), 1)
        self.assertIn("is an ORCA cube", problems[0])
        self.assertIn("HOMO and LUMO", problems[0])
        self.assertNotIn("does not look like an ORCA output", problems[0])
        self.assertEqual(self.window.windowTitle(), before_title)
        self.assertEqual(self.window.atom_model.rowCount(), before_rows)
        self.assertEqual(self.window.summary.as_text(), before_summary)

    def test_new_clears_the_summary_header_too(self):
        """After File > New the summary names no job at all.

        An empty summary that still carries the last job's name is what made an
        empty window read as a document something had just built.
        """
        from PySide6.QtWidgets import QMessageBox
        self.assertTrue(self.window.load_output_file(WATER_OUT))
        self.app.processEvents()
        with mock.patch.object(QMessageBox, "question",
                               return_value=QMessageBox.StandardButton.Yes):
            self.window.new_job()
        self.app.processEvents()
        text = self.window.summary.as_text()
        self.assertIn("No job has run yet", text)
        self.assertNotIn("water_optfreq", text)
        self.assertEqual(self.window.atom_model.rowCount(), 0)
        self.assertEqual(self.window.windowTitle(), "ORCA Workbench")

    def button(self, text: str) -> QPushButton:
        for candidate in self.window.findChildren(QPushButton):
            if candidate.text().replace("\u2026", "").strip() == text:
                return candidate
        self.fail(f"no {text} button")

    def test_the_geometry_panes_open_asks_for_a_file(self):
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("", "")) as asked:
            self.button("Open").click()
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(asked.call_args[0][1], "Open a geometry")

    def test_the_geometry_panes_paste_opens_its_dialog(self):
        from PySide6.QtWidgets import QDialog
        from orca_workbench.dialogs import PasteGeometryDialog
        # Accepting the dialog has to carry on into the paste: the handler used
        # to compare against a name the dialog does not have, which raised after
        # the dialog closed and pasted nothing.
        problems = []
        self.window.show_problem = problems.append
        with mock.patch.object(PasteGeometryDialog, "exec",
                               return_value=QDialog.Accepted) as opened, \
                mock.patch.object(PasteGeometryDialog, "geometry_text",
                                  return_value="3\nwater\nO 0 0 0.1\n"
                                                 "H 0 0.75 -0.47\nH 0 -0.75 -0.47\n"):
            self.button("Paste").click()
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(problems, [])
        self.assertEqual(len(self.window.atoms), 3)


class OutputOpenTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.settings_path = os.path.join(self.folder, "settings.ini")
        self.window = self.new_window()
        self.problems: list[str] = []
        self.window.show_problem = self.problems.append

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def new_window(self):
        settings = Settings(QSettings(self.settings_path, QSettings.IniFormat))
        window = MainWindow(settings)
        window.show()
        self.app.processEvents()
        return window

    def copy_output(self, name: str = "water.out") -> str:
        target = os.path.join(self.folder, name)
        shutil.copy(WATER_OUT, target)
        return target

    # -- opening -------------------------------------------------------
    def test_an_output_is_read_and_the_window_names_it(self):
        path = self.copy_output()
        self.assertTrue(self.window.load_output_file(path))
        self.assertIsNotNone(self.window._last_result)
        self.assertEqual(self.window._output_path, path)
        self.assertIn("water.out", self.window.output_label.text())
        # The analysis items are live, exactly as they are after a run.
        for action in self.window.analysis_actions.values():
            self.assertTrue(action.isEnabled())

    def test_the_geometry_of_the_output_fills_an_empty_table(self):
        self.assertEqual(len(self.window.atoms), 0)
        self.assertTrue(self.window.load_output_file(self.copy_output()))
        self.assertEqual(len(self.window.atoms), 3)
        self.assertEqual([atom.symbol for atom in self.window.atoms],
                         ["O", "H", "H"])

    def test_a_geometry_file_is_refused_with_the_other_route_named(self):
        self.assertFalse(self.window.load_output_file(WATER_XYZ))
        self.assertIn("geometry file", self.problems[-1])
        self.assertIn("File > Open", self.problems[-1])
        self.assertIsNone(self.window._last_result)

    def test_a_file_that_is_not_an_orca_output_is_refused(self):
        path = os.path.join(self.folder, "notes.out")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("shopping list\nmilk\n")
        self.assertFalse(self.window.load_output_file(path))
        self.assertIn("does not look like an ORCA output", self.problems[-1])

    def test_an_output_through_open_is_opened_as_an_output(self):
        # No dead end and no menu advice: the file is opened as what it is.
        path = self.copy_output()
        self.assertTrue(self.window.load_geometry_file(path))
        self.assertIsNotNone(self.window._last_result)
        self.assertIn(path, self.window._output_path)

    def test_every_analysis_view_works_from_the_opened_output(self):
        from orca_workbench import analysis

        self.assertTrue(self.window.load_output_file(self.copy_output()))
        text = self.window._last_result.output_text
        for key in analysis.MENU_ORDER:
            section = analysis.section(key, text)
            # Either the view has its table, or it says which section is
            # missing; never an empty window with nothing said.
            self.assertTrue(section.present or section.missing, key)
        self.assertTrue(analysis.section(analysis.MASS_SPEC, text).present)

    # -- the recent list -----------------------------------------------
    def test_a_loaded_output_joins_the_list(self):
        path = self.copy_output()
        self.assertTrue(self.window.load_output_file(path))
        texts = [action.text() for action in self.window.recent_menu.actions()]
        self.assertIn("water.out", texts)

    def test_the_newest_output_is_first(self):
        first = self.copy_output("first.out")
        second = self.copy_output("second.out")
        self.window.load_output_file(first)
        self.window.load_output_file(second)
        texts = [action.text() for action in self.window.recent_menu.actions()]
        self.assertEqual(texts[0], "second.out")
        self.assertEqual(texts[1], "first.out")

    def test_the_list_survives_a_restart(self):
        path = self.copy_output()
        self.window.load_output_file(path)
        self.window.close()
        self.window = self.new_window()
        self.window.show_problem = self.problems.append
        texts = [action.text() for action in self.window.recent_menu.actions()]
        self.assertIn("water.out", texts)

    def test_a_missing_entry_is_marked_and_does_nothing(self):
        path = self.copy_output("gone.out")
        self.window.load_output_file(path)
        os.remove(path)
        self.window._update_recent_menu()
        actions = {action.text(): action
                   for action in self.window.recent_menu.actions()}
        self.assertIn("gone.out (missing)", actions)
        self.assertFalse(actions["gone.out (missing)"].isEnabled())
        # Clicking a live entry whose file has gone since the menu was built
        # says so instead of raising.
        self.window._open_recent(path)
        self.assertIn("no longer there", self.problems[-1])

    def test_clear_empties_the_list(self):
        self.window.load_output_file(self.copy_output())
        self.window._clear_recent()
        texts = [action.text() for action in self.window.recent_menu.actions()]
        self.assertEqual(texts, ["No outputs opened yet"])


if __name__ == "__main__":
    unittest.main()
