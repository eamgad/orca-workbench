"""After a run, the table is the geometry the run ended on, not the one it began with.

Pressing Run again is how a frequency job is started. Before this, the 3D pane
showed the optimised geometry while the atom table still held the file he
loaded, and the next job was built from the table: the picture in front of him
said one thing and the job used another, and nothing on screen said so. That is
the classic wrong answer in computational chemistry, and it looked right.

Run through the menu, as he does it, against the stand-in ORCA.
"""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QEventLoop, QSettings, QTimer  # noqa: E402

from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STUB = os.path.join(HERE, "stub_orca.py")

# A stretched water: nothing like the geometry the stand-in ORCA reports at the
# end of an optimisation, so "the table followed the run" is visible in the
# numbers rather than assumed.
START = """3
water, stretched
O   0.000000   0.000000   0.000000
H   0.000000   0.000000   1.100000
H   1.100000   0.000000   0.000000
"""

# The stand-in's final geometry, from tests/stub_orca.py.
END = [("O", 0.000000, 0.000000, 0.117300),
       ("H", 0.000000, 0.757200, -0.469200),
       ("H", 0.000000, -0.757200, -0.469200)]


def stub_executable() -> str:
    if not os.access(STUB, os.X_OK):
        os.chmod(STUB, os.stat(STUB).st_mode | stat.S_IXUSR | stat.S_IXGRP)
    return STUB


@unittest.skipIf(os.name == "nt", "the stub ORCA needs a POSIX shebang")
class RunGeometryTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = build_app([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()
        self.settings.set_orca_path(stub_executable())

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    # -- helpers -------------------------------------------------------
    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def choose(self, key: str) -> None:
        self.window.job_box.setCurrentIndex(self.window.job_box.findData(key))
        self.window._update_job_fields()
        self.app.processEvents()

    def run_and_wait(self, timeout: float = 120.0) -> bool:
        finished = {"done": False}
        loop = QEventLoop()

        def on_done() -> None:
            finished["done"] = True
            loop.quit()

        self.window.job_finished.connect(on_done)
        self.window.run_job()
        if not finished["done"]:
            QTimer.singleShot(int(timeout * 1000), loop.quit)
            loop.exec()
        self.window.job_finished.disconnect(on_done)
        return finished["done"]

    def table(self):
        return [(atom.symbol, atom.x, atom.y, atom.z) for atom in self.window.atoms]

    def written_input(self):
        folder = self.window.folder
        names = [name for name in os.listdir(folder) if name.endswith(".inp")]
        self.assertEqual(len(names), 1, names)
        with open(os.path.join(folder, names[0]), encoding="utf-8") as handle:
            return names[0], handle.read()

    # -- the promise ---------------------------------------------------
    def test_the_table_follows_the_geometry_the_run_ended_on(self):
        self.window.load_xyz_file(self.write("stretched.xyz", START))
        self.choose("optimization")
        self.assertTrue(self.run_and_wait())

        table = self.table()
        self.assertEqual(len(table), 3)
        for row, expected in zip(table, END):
            self.assertEqual(row[0], expected[0])
            for value, want in zip(row[1:], expected[1:]):
                self.assertAlmostEqual(value, want, places=6)
        self.assertNotAlmostEqual(table[1][3], 1.100000, places=6)

    def test_the_label_names_the_output_the_geometry_came_from(self):
        self.window.load_xyz_file(self.write("stretched.xyz", START))
        self.choose("optimization")
        self.assertTrue(self.run_and_wait())

        label = self.window.file_label.text()
        self.assertIn(".out", label)
        self.assertIn(os.path.basename(self.window.source_name), label)
        self.assertNotIn("stretched.xyz", label)
        self.assertIn(".out", self.window.structure.status_text())

    def test_an_output_about_another_molecule_says_so_where_the_table_is(self):
        """The sentence goes on the table's own label, not only in the pane.

        After opening a file he reads the table and the label above it; the hint
        line in the 3D pane is the last place he looks.
        """
        self.window.load_xyz_file(self.write("water.xyz", START))
        text = (
            "CARTESIAN COORDINATES (ANGSTROEM)\n"
            "----------------------------------\n"
            "  C   0.000000   0.000000   0.000000\n"
            "  C   1.400000   0.000000   0.000000\n"
            "  H   0.000000   1.000000   0.000000\n\n"
        )
        atoms = self.window._show_run_geometry(text, "benzene.out")
        self.assertEqual([atom.symbol for atom in atoms], ["C", "C", "H"])
        label = self.window.file_label.text()
        self.assertIn("benzene.out", label)
        self.assertIn("the output's molecule, C2H", label)
        self.assertIn("the table held H2O", label)
        self.assertIn("another molecule", self.window.structure.status_text())
        self.assertIn("another molecule", self.window.file_label.toolTip())

    def test_a_frequency_job_right_after_writes_the_optimised_geometry(self):
        self.window.load_xyz_file(self.write("stretched.xyz", START))
        self.choose("optimization")
        self.assertTrue(self.run_and_wait())

        self.choose("frequency")
        self.assertTrue(self.run_and_wait())
        name, text = self.written_input()
        self.assertIn("Freq", text)
        self.assertIn("0.117300", text)
        self.assertIn("0.757200", text)
        self.assertNotIn("1.100000", text)
        self.assertIn(".out", text)

    def test_the_file_he_opened_can_be_got_back(self):
        path = self.write("stretched.inp", """! B3LYP def2-SVP

* xyz 0 1
O   0.000000   0.000000   0.000000
H   0.000000   0.000000   1.100000
H   1.100000   0.000000   0.000000
*
""")
        self.window.show_input_dialog = lambda: None  # no modal dialog in tests
        self.assertTrue(self.window.load_orca_input(path))
        self.app.processEvents()
        self.choose("optimization")
        self.assertTrue(self.run_and_wait())
        self.assertAlmostEqual(self.table()[1][3], -0.469200, places=6)

        self.assertFalse(self.window.restore_button.isHidden())
        self.window.restore_button.click()
        self.app.processEvents()
        self.assertAlmostEqual(self.table()[1][3], 1.100000, places=6)
        self.assertEqual(self.window.source_name, "stretched.inp")
        self.assertIn("stretched.inp", self.window.file_label.text())


if __name__ == "__main__":
    unittest.main()
