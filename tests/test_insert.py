"""Insert: a molecule by name from PubChem, and a string through Avogadro."""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from orca_workbench import pubchem  # noqa: E402

ASPIRIN_SDF = """2244
  -OEChem-12212614283D

 21 21  0     0  0  0  0  0  0999 V2000
    1.2333    0.5540    0.7792 O   0  0  0  0  0  0  0  0  0  0  0  0
   -0.6952   -2.7148   -0.7502 O   0  0  0  0  0  0  0  0  0  0  0  0
    0.7958   -2.1843    0.8685 O   0  0  0  0  0  0  0  0  0  0  0  0
    1.7813    0.8105   -1.4821 O   0  0  0  0  0  0  0  0  0  0  0  0
    1.5256   -0.7170    1.0831 C   0  0  0  0  0  0  0  0  0  0  0  0
    0.3245   -1.4377    1.1056 C   0  0  0  0  0  0  0  0  0  0  0  0
   -0.8951   -0.6867    0.8196 C   0  0  0  0  0  0  0  0  0  0  0  0
   -2.1273   -1.3765    0.8269 C   0  0  0  0  0  0  0  0  0  0  0  0
   -3.2341   -0.6573    0.5439 C   0  0  0  0  0  0  0  0  0  0  0  0
   -3.1302    0.7361    0.2519 C   0  0  0  0  0  0  0  0  0  0  0  0
   -1.9013    1.4219    0.2443 C   0  0  0  0  0  0  0  0  0  0  0  0
   -0.7887    0.7019    0.5258 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.4025   -1.4606    1.3530 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.5846   -2.6746    0.4166 C   0  0  0  0  0  0  0  0  0  0  0  0
    3.7070   -0.7457    1.2138 H   0  0  0  0  0  0  0  0  0  0  0  0
    2.3230   -1.8120    2.3812 H   0  0  0  0  0  0  0  0  0  0  0  0
    3.4980   -3.2344    0.6326 H   0  0  0  0  0  0  0  0  0  0  0  0
    1.7270   -3.3511    0.5751 H   0  0  0  0  0  0  0  0  0  0  0  0
    2.6096   -2.3604   -0.6203 H   0  0  0  0  0  0  0  0  0  0  0  0
   -4.1899   -1.1902    0.5483 H   0  0  0  0  0  0  0  0  0  0  0  0
   -1.8299    2.4907    0.0186 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  5  1  0  0  0  0
  5  6  1  0  0  0  0
  6  7  1  0  0  0  0
  7  8  2  0  0  0  0
  8  9  1  0  0  0  0
  9 10  2  0  0  0  0
 10 11  1  0  0  0  0
 11 12  2  0  0  0  0
 12  7  1  0  0  0  0
  5 13  1  0  0  0  0
 13 14  1  0  0  0  0
  5  2  2  0  0  0  0
  5  3  1  0  0  0  0
 13  4  2  0  0  0  0
 13 15  1  0  0  0  0
 13 16  1  0  0  0  0
 14 17  1  0  0  0  0
 14 18  1  0  0  0  0
 14 19  1  0  0  0  0
  9 20  1  0  0  0  0
 11 21  1  0  0  0  0
M  END
"""

TWO_RECORDS = ASPIRIN_SDF + "$$$$\n" + ASPIRIN_SDF.replace("2244", "2519", 1) + "$$$$\n"


class FakeResponse:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self.body = body

    def __call__(self, url, timeout):
        return self.status, self.body


class PubchemTests(unittest.TestCase):
    def test_a_name_that_has_a_3d_structure(self):
        original = pubchem._request
        pubchem._request = FakeResponse(200, ASPIRIN_SDF)
        try:
            found = pubchem.fetch_by_name("aspirin")
        finally:
            pubchem._request = original
        self.assertEqual(found.cid, "2244")
        self.assertEqual(len(found.records), 1)
        self.assertEqual(found.records[0].atom_count, 21)
        self.assertFalse(found.records[0].flat)
        self.assertIn("CID 2244", found.source_line)

    def test_a_name_pubchem_does_not_know(self):
        original = pubchem._request
        pubchem._request = FakeResponse(
            404, "Code: PUGREST.NotFound\nMessage: No CID found\n"
                 "Detail: No CID found that matches the given name\n")
        try:
            with self.assertRaises(pubchem.PubchemError) as caught:
                pubchem.fetch_by_name("polyethylene")
        finally:
            pubchem._request = original
        self.assertEqual(caught.exception.kind, pubchem.UNKNOWN_NAME)
        self.assertIn("does not know", caught.exception.message)

    def test_a_name_with_no_3d_structure(self):
        original = pubchem._request
        pubchem._request = FakeResponse(
            404, "Code: PUGREST.NotFound\n"
                 "Message: No records found for the given CID(s)\n")
        try:
            with self.assertRaises(pubchem.PubchemError) as caught:
                pubchem.fetch_by_name("sodium acetate")
        finally:
            pubchem._request = original
        self.assertEqual(caught.exception.kind, pubchem.NO_3D)
        self.assertIn("no 3D structure", caught.exception.message)

    def test_a_busy_service(self):
        original = pubchem._request
        pubchem._request = FakeResponse(503, "<html>busy</html>")
        try:
            with self.assertRaises(pubchem.PubchemError) as caught:
                pubchem.fetch_by_name("aspirin")
        finally:
            pubchem._request = original
        self.assertEqual(caught.exception.kind, pubchem.BUSY)
        self.assertIn("503", caught.exception.message)

    def test_a_network_that_is_not_there(self):
        import urllib.error

        original = pubchem._request
        pubchem._request = FakeResponse(200, ASPIRIN_SDF)
        pubchem._request = original
        real = pubchem.urllib.request.urlopen

        def fail(*args, **kwargs):
            raise urllib.error.URLError("no route to host")

        pubchem.urllib.request.urlopen = fail
        try:
            with self.assertRaises(pubchem.PubchemError) as caught:
                pubchem.fetch_by_name("aspirin")
        finally:
            pubchem.urllib.request.urlopen = real
        self.assertEqual(caught.exception.kind, pubchem.UNREACHABLE)
        self.assertIn("no route to host", caught.exception.message)

    def test_several_records_come_back_as_several(self):
        original = pubchem._request
        pubchem._request = FakeResponse(200, TWO_RECORDS)
        try:
            found = pubchem.fetch_by_name("triton")
        finally:
            pubchem._request = original
        self.assertEqual(len(found.records), 2)


class WindowTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app

        cls.app = build_app([])

    def setUp(self):
        import tempfile

        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        self._tmp = tempfile.TemporaryDirectory()
        settings = Settings(
            QSettings(os.path.join(self._tmp.name, "settings.ini"),
                      QSettings.IniFormat)
        )
        self.window = MainWindow(settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def patch_dialog(self, text: str) -> None:
        from orca_workbench import dialogs

        from PySide6.QtWidgets import QDialog

        def fake_exec(dialog):
            dialog.set_text(text)
            return QDialog.Accepted

        original = dialogs.TextInputDialog.exec
        dialogs.TextInputDialog.exec = fake_exec
        self.addCleanup(lambda: setattr(dialogs.TextInputDialog, "exec", original))

    def test_the_open_button_says_open(self):
        texts = [child.text() for child in self.window.findChildren(
            __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)]
        self.assertIn("Open", texts)
        self.assertNotIn("Open geometry…", texts)

    def test_the_insert_menu_holds_two_items_and_smiles_needs_avogadro(self):
        menus = [action.text() for action in self.window.menuBar().actions()]
        self.assertIn("&Insert", menus)
        self.assertEqual(menus.index("&Insert"), menus.index("&Settings") + 1)
        self.assertFalse(self.window.smiles_action.isEnabled())
        self.assertIn("needs Avogadro", self.window.smiles_action.toolTip())
        texts = [action.text() for action in self.window.menuBar().actions()]
        insert = self.window.menuBar().actions()[texts.index("&Insert")].menu()
        items = [action.text() for action in insert.actions()]
        self.assertEqual(items, ["&Molecule…", "&SMILES…"])

    def test_a_name_loads_the_structure_and_names_pubchem(self):
        original = pubchem._request
        pubchem._request = FakeResponse(200, ASPIRIN_SDF)
        self.addCleanup(lambda: setattr(pubchem, "_request", original))
        self.patch_dialog("aspirin")
        self.window.insert_molecule_dialog()
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 21)
        log = self.window.log_view.toPlainText()
        self.assertIn("PubChem, CID 2244", log)
        self.assertIn("aspirin", self.window.file_label.text())

    def test_an_unknown_name_says_so_and_loads_nothing(self):
        original = pubchem._request
        pubchem._request = FakeResponse(
            404, "Code: PUGREST.NotFound\nMessage: No CID found\n"
                 "Detail: No CID found that matches the given name\n")
        self.addCleanup(lambda: setattr(pubchem, "_request", original))
        self.patch_dialog("polyethylene")
        self.window.insert_molecule_dialog()
        self.app.processEvents()
        self.assertEqual(len(self.window.atoms), 0)
        self.assertIn("does not know", self.window.banner.text())

    def test_several_records_ask_which_one(self):
        from PySide6.QtWidgets import QInputDialog

        original = pubchem._request
        pubchem._request = FakeResponse(200, TWO_RECORDS)
        self.addCleanup(lambda: setattr(pubchem, "_request", original))
        self.patch_dialog("triton")
        asked = {}

        def fake_get_item(parent, title, label, items, current, editable):
            asked["items"] = list(items)
            return items[1], True

        real = QInputDialog.getItem
        QInputDialog.getItem = staticmethod(fake_get_item)
        self.addCleanup(lambda: setattr(QInputDialog, "getItem", real))
        self.window.insert_molecule_dialog()
        self.app.processEvents()
        self.assertEqual(len(asked["items"]), 2)
        self.assertEqual(len(self.window.atoms), 21)

    def test_a_smiles_is_refused_plainly_without_avogadro(self):
        self.window.insert_string_dialog("smi", "SMILES")
        self.app.processEvents()
        self.assertIn("needs Avogadro", self.window.banner.text())

    def test_what_avogadro_read_back_is_shown_beside_what_was_typed(self):
        self.window._on_inserted(
            [__import__("orca_workbench.geometry", fromlist=["Atom"]).Atom("C", 0, 0, 0)],
            'Avogadro read the SMILES "C(((" as C H4, 5 atoms',
            'C((( (Avogadro, C H4)',
        )
        self.app.processEvents()
        log = self.window.log_view.toPlainText()
        self.assertIn('"C((("', log)
        self.assertIn("C H4", log)


if __name__ == "__main__":
    unittest.main()
