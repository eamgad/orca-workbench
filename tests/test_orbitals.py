"""The HOMO/LUMO chain: the cube from orca_plot, and the window around it."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import analysis, orbitals  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.orbital_window import NO_AVOGADRO, OrbitalWindow  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    OPT_FREQ = handle.read()

HOMO = orbitals.Orbital("HOMO", 4, -0.288390, -7.8475)
LUMO = orbitals.Orbital("LUMO", 5, 0.049987, 1.3602)

_app = QApplication.instance() or QApplication([])


def _picture(path: str, colour: str = "#3355aa") -> str:
    image = QImage(240, 200, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    for x in range(40, 200):
        for y in range(40, 160):
            image.setPixelColor(x, y, QColor(colour))
    image.save(path)
    return path


class FakeBridge(QObject):
    """Stands in for Avogadro: records the calls and hands back a picture."""

    cube_rendered = Signal(str, str)
    problem = Signal(str)

    def __init__(self, connected: bool = True, image: str = "") -> None:
        super().__init__()
        self.connected = connected
        self.image = image
        self.calls: list[tuple[str, float]] = []

    def is_connected(self) -> bool:
        return self.connected

    def render_cube(self, cube_path: str, isovalue: float, width: int = 0,
                    height: int = 0) -> None:
        self.calls.append((cube_path, isovalue))
        if self.image:
            self.cube_rendered.emit(cube_path, self.image)


class GbwTests(unittest.TestCase):
    def test_gbw_beside_the_output(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water_optfreq.out")
            open(out, "w").close()
            self.assertIsNone(orbitals.gbw_path(out))
            gbw = os.path.join(folder, "water_optfreq.gbw")
            open(gbw, "w").close()
            self.assertEqual(orbitals.gbw_path(out), gbw)
            self.assertEqual(orbitals.expected_gbw(out), gbw)

    def test_no_output_path(self):
        self.assertIsNone(orbitals.gbw_path(None))
        self.assertEqual(orbitals.expected_gbw(None), "")


class OrcaPlotLocationTests(unittest.TestCase):
    def test_found_beside_orca(self):
        with tempfile.TemporaryDirectory() as folder:
            orca = os.path.join(folder, "orca.exe")
            open(orca, "w").close()
            self.assertIsNone(orbitals.find_orca_plot(orca)[0])
            plot = os.path.join(folder, "orca_plot.exe")
            open(plot, "w").close()
            found, tried = orbitals.find_orca_plot(orca)
            self.assertEqual(found, plot)
            self.assertIn(plot, tried)

    def test_no_orca_path(self):
        found, tried = orbitals.find_orca_plot(None)
        self.assertIsNone(found)
        self.assertEqual(tried, [])


class SequenceTests(unittest.TestCase):
    def test_cube_name_follows_the_manual(self):
        self.assertEqual(orbitals.cube_name("/x/pyridine_scf.gbw", 20), "pyridine_scf.mo20a.cube")
        self.assertEqual(orbitals.cube_name("/x/pyridine_scf.gbw", 20, 1), "pyridine_scf.mo20b.cube")

    def test_sequence_is_the_manuals_own_order(self):
        self.assertEqual(
            orbitals.plot_sequence(20, 0, 80),
            "2\n20\n3\n0\n4\n80\n8\n0\n11\n12\n",
        )

    def test_sequence_carries_the_beta_operator(self):
        self.assertEqual(orbitals.plot_sequence(7, 1, 60).splitlines()[:4],
                         ["2", "7", "3", "1"])


class PlotOrbitalTests(unittest.TestCase):
    def test_cube_written_and_returned(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()
            seen = {}

            def fake_run(command, **kwargs):
                seen["command"] = command
                seen["input"] = kwargs["input"]
                seen["cwd"] = kwargs["cwd"]
                with open(os.path.join(folder, "water.mo4a.cube"), "w") as handle:
                    handle.write("cube")
                return subprocess.CompletedProcess(command, 0, "done", "")

            cube = orbitals.plot_orbital("orca_plot.exe", gbw, 4, 80, run=fake_run)
            self.assertEqual(cube, os.path.join(folder, "water.mo4a.cube"))
            self.assertEqual(seen["command"], ["orca_plot.exe", gbw, "-i"])
            self.assertEqual(seen["input"], orbitals.plot_sequence(4, 0, 80))
            self.assertEqual(seen["cwd"], folder)

    def test_stale_cube_is_not_mistaken_for_a_new_one(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()
            stale = os.path.join(folder, "water.mo4a.cube")
            open(stale, "w").close()

            def fake_run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, "no plot", "")

            with self.assertRaises(orbitals.OrbitalPlotError):
                orbitals.plot_orbital("orca_plot.exe", gbw, 4, run=fake_run)
            self.assertFalse(os.path.exists(stale))

    def test_no_cube_keeps_what_orca_plot_said(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, "some output\n*** error ***", "")

            with self.assertRaises(orbitals.OrbitalPlotError) as caught:
                orbitals.plot_orbital("orca_plot.exe", gbw, 4, run=fake_run)
            self.assertIn("*** error ***", caught.exception.output)
            self.assertIn("water.mo4a.cube", str(caught.exception))

    def test_missing_orca_plot_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                raise FileNotFoundError(command[0])

            with self.assertRaises(orbitals.OrbitalPlotError):
                orbitals.plot_orbital("nowhere/orca_plot.exe", gbw, 4, run=fake_run)

    def test_pair_writes_both_cubes(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                index = kwargs["input"].splitlines()[1]
                with open(os.path.join(folder, f"water.mo{index}a.cube"), "w") as handle:
                    handle.write("cube")
                return subprocess.CompletedProcess(command, 0, "", "")

            cubes = orbitals.plot_pair("orca_plot.exe", gbw, HOMO, LUMO, run=fake_run)
            self.assertEqual([orbital.role for orbital, _ in cubes], ["HOMO", "LUMO"])
            self.assertTrue(cubes[0][1].endswith("water.mo4a.cube"))
            self.assertTrue(cubes[1][1].endswith("water.mo5a.cube"))


class WindowTests(unittest.TestCase):
    def _window(self, bridge=None, plotter=None, lumo=LUMO):
        folder = tempfile.mkdtemp()
        out = os.path.join(folder, "water.out")
        open(out, "w").close()
        return OrbitalWindow(HOMO, lumo, out, os.path.join(folder, "orca.exe"),
                             bridge=bridge, plotter=plotter), folder

    def _cubes(self, folder):
        cubes = []
        for index in (4, 5):
            path = os.path.join(folder, f"water.mo{index}a.cube")
            open(path, "w").close()
            cubes.append(path)
        return cubes

    def test_labels_carry_the_index_and_the_energy(self):
        window, _ = self._window()
        self.assertIn("orbital 4", window.homo_panel.orbital.label)
        self.assertIn("-7.8475 eV", window.homo_panel.orbital.label)
        self.assertIn("orbital 5", window.lumo_panel.orbital.label)

    def test_missing_gbw_says_which_file(self):
        window, _ = self._window()
        window.draw()
        self.assertIn("water.gbw", window.message)
        self.assertIn(".gbw", window.message)

    def test_missing_orca_plot_says_where_it_looked(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, os.path.join(folder, "orca.exe"))
            window.draw()
            self.assertIn("orca_plot", window.message)
            self.assertIn("orca_plot.exe", window.message)

    def test_both_panels_get_a_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()
            cubes = self._cubes(folder)
            image = _picture(os.path.join(folder, "orbital.png"))
            bridge = FakeBridge(image=image)
            window = OrbitalWindow(
                HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                bridge=bridge,
                plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            )
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertEqual(len(bridge.calls), 2)
            self.assertEqual(bridge.calls[0][0], cubes[0])
            self.assertTrue(window.homo_panel.image_path)
            self.assertTrue(window.lumo_panel.image_path)
            self.assertFalse(window.message)

    def test_isovalue_is_the_one_avogadro_is_given(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()
            cubes = self._cubes(folder)
            image = _picture(os.path.join(folder, "orbital.png"))
            bridge = FakeBridge(image=image)
            window = OrbitalWindow(
                HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                bridge=bridge,
                plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            )
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertEqual(bridge.calls[0][1], 0.03)
            window.isovalue_box.setValue(0.05)
            self.assertEqual(bridge.calls[-1][1], 0.05)

    def test_no_avogadro_says_the_cube_is_there(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()
            cubes = self._cubes(folder)
            bridge = FakeBridge(connected=False)
            window = OrbitalWindow(
                HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                bridge=bridge,
                plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            )
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertEqual(window.homo_panel.status.text(), NO_AVOGADRO)

    def test_avogadro_problem_is_shown(self):
        window, _ = self._window(bridge=FakeBridge())
        window.show_problem("This Avogadro has no renderCube command.")
        self.assertIn("renderCube", window.message)

    def test_failed_plot_shows_what_orca_plot_said(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()

            def failing():
                raise orbitals.OrbitalPlotError("no cube", "orca_plot said this")

            window = OrbitalWindow(HOMO, LUMO, out,
                                   os.path.join(folder, "orca.exe"), plotter=failing)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertIn("orca_plot said this", window.message)

    def test_no_lumo_is_said_rather_than_drawn(self):
        window, _ = self._window(lumo=None)
        self.assertIsNone(window.lumo_panel)
        self.assertIn("no unoccupied orbital", window.message_label.text())

    def test_saved_png_has_both_pictures(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()
            cubes = self._cubes(folder)
            image = _picture(os.path.join(folder, "orbital.png"))
            bridge = FakeBridge(image=image)
            window = OrbitalWindow(
                HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                bridge=bridge,
                plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            )
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            sheet = window.compose_image()
            self.assertFalse(sheet.isNull())
            self.assertGreater(sheet.width(), 500)
            target = os.path.join(folder, "sheet.png")
            self.assertTrue(window.save_png_to(target))
            self.assertTrue(os.path.isfile(target))
            self.assertGreater(os.path.getsize(target), 1000)


class AnalysisWiringTests(unittest.TestCase):
    def test_mo_section_marks_homo_and_lumo(self):
        section = analysis.mo_energy(OPT_FREQ)
        homo, lumo = section.orbital_payload
        self.assertEqual(homo.role, "HOMO")
        self.assertEqual(homo.index, 4)
        self.assertEqual(lumo.role, "LUMO")
        self.assertEqual(lumo.index, 5)

    def test_no_orbital_table_means_no_payload(self):
        section = analysis.mo_energy("nothing here")
        self.assertIsNone(section.orbital_payload)

    def test_mo_view_has_the_button_and_nmr_does_not(self):
        dialog = AnalysisDialog(analysis.mo_energy(OPT_FREQ))
        self.assertIsNotNone(dialog.orbital_button)
        self.assertIn("HOMO", dialog.orbital_button.text())
        other = AnalysisDialog(analysis.nmr(OPT_FREQ))
        self.assertIsNone(other.orbital_button)

    def test_button_builds_the_window_with_the_marks(self):
        dialog = AnalysisDialog(analysis.mo_energy(OPT_FREQ), None,
                                output_path="/tmp/water.out", orca_path="/tmp/orca.exe")
        window = dialog.make_orbital_window()
        self.assertIsNotNone(window)
        self.assertEqual(window.homo.index, 4)
        self.assertEqual(window.lumo.index, 5)


if __name__ == "__main__":
    unittest.main()
