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

import numpy as np  # noqa: E402
from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import analysis, cube as cube_module, isosurface, orbitals  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.orbital_window import NO_AVOGADRO, OrbitalWindow  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    OPT_FREQ = handle.read()

ATOMS = orca_parser.parse_cartesian_coordinates(OPT_FREQ) or []

HOMO = orbitals.Orbital("HOMO", 4, -0.288390, -7.8475)
LUMO = orbitals.Orbital("LUMO", 5, 0.049987, 1.3602)

_app = QApplication.instance() or QApplication([])


def _write_cube(path: str, counts: int = 16, half_width: float = 4.0,
                sign: float = 1.0) -> str:
    """A small but real cube file: a sphere of radius 2 bohr."""
    import numpy as np

    grid = cube_module.synthetic_cube(
        lambda x, y, z: sign * (2.0 - np.sqrt(x * x + y * y + z * z)),
        counts=counts, half_width=half_width,
    )
    lines = ["cube written by the test", "1 %.6f %.6f %.6f" % grid.origin]
    lines.append("8 8.0 0.0 0.0 0.0")
    for axis in range(3):
        step = grid.steps[axis]
        lines.append(f"{grid.counts[axis]} {step[0]:.6f} {step[1]:.6f} {step[2]:.6f}")
    values = grid.values.reshape(-1)
    for start in range(0, values.size, 6):
        lines.append(" ".join(f"{value:.6f}" for value in values[start:start + 6]))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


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

    def test_found_beside_the_second_orca_it_knows_about(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            plot = os.path.join(two, "orca_plot.exe")
            open(plot, "w").close()
            found, tried = orbitals.find_orca_plot(
                [os.path.join(one, "orca.exe"), os.path.join(two, "orca.exe")]
            )
            self.assertEqual(found, plot)
            self.assertTrue(any(one in path for path in tried))

    def test_same_folder_is_not_looked_in_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            orca = os.path.join(folder, "orca.exe")
            found, tried = orbitals.find_orca_plot([orca, orca, os.path.join(folder, ".", "orca.exe")])
            self.assertIsNone(found)
            self.assertEqual(len(tried), 2)  # orca_plot.exe and orca_plot, once

    def test_missing_message_names_the_paths_and_the_way_out(self):
        text = orbitals.missing_orca_plot_message(
            ["C:\\ORCA_7.0\\orca_plot.exe"], ["C:\\ORCA_7.0\\orca.exe"]
        )
        self.assertIn("C:\\ORCA_7.0\\orca_plot.exe", text)
        self.assertIn("C:\\ORCA_7.0\\orca.exe", text)
        self.assertIn("Settings > Programs", text)
        self.assertIn("Write a plot job", text)
        self.assertNotIn("no ORCA path is set", text)


class InputFileTests(unittest.TestCase):
    """The input file from manual section 9.2.7.7, line for line."""

    def test_cube_name_is_the_one_we_ask_for(self):
        self.assertEqual(orbitals.cube_name("/x/pyridine_scf.gbw", 20), "pyridine_scf.mo20a.cube")
        self.assertEqual(orbitals.cube_name("/x/pyridine_scf.gbw", 20, 1), "pyridine_scf.mo20b.cube")

    def test_lines_are_in_the_manuals_order(self):
        text = orbitals.plot_input_text(20, 0, "pyridine_scf.mo20a.cube", 80,
                                        ((-10.0, 10.0), (-11.0, 11.0), (-12.0, 12.0)))
        lines = text.splitlines()
        self.assertEqual(lines[0], "1")          # plot type: MO
        self.assertEqual(lines[1], "7")          # format: Gaussian cube
        self.assertEqual(lines[2], "20 0")       # orbital, operator
        self.assertEqual(lines[3], "0")          # state
        self.assertEqual(lines[4], "-")          # input file
        self.assertEqual(lines[5], "pyridine_scf.mo20a.cube")
        self.assertEqual(lines[11], "80 80 80")
        self.assertEqual(lines[12], "-10.000000 10.000000")
        self.assertEqual(lines[15], "0 1 2")
        self.assertEqual(lines[18], "0.0 0.0 1.0")
        self.assertEqual(len(lines), 19)

    def test_box_is_the_atoms_plus_seven_bohr(self):
        extents = orbitals.box_extents(ATOMS)
        (x0, x1), (y0, y1), (z0, z1) = extents
        # water's oxygens sit at the origin; the box is symmetric about it
        self.assertAlmostEqual(x0, -7.0, places=6)
        self.assertAlmostEqual(y1, 0.757134 * orbitals.BOHR_PER_ANGSTROM + 7.0, places=5)

    def test_box_needs_a_geometry(self):
        with self.assertRaises(orbitals.OrbitalPlotError):
            orbitals.box_extents([])


class IndexDerivationTests(unittest.TestCase):
    def test_electrons_from_the_atoms_and_the_charge(self):
        self.assertEqual(orbitals.electrons_for(ATOMS, 0), 10)
        self.assertEqual(orbitals.electrons_for(ATOMS, 2), 8)
        self.assertEqual(orbitals.electrons_for(ATOMS, -1), 11)

    def test_closed_shell_numbers_match_the_table(self):
        derived = orbitals.homo_lumo_indices(10, 1)
        self.assertTrue(derived.ok)
        self.assertEqual((derived.homo, derived.lumo, derived.operator), (4, 5, 0))
        # and the table in the real output marks exactly those two
        section = analysis.mo_energy(OPT_FREQ)
        self.assertEqual(section.orbital_payload[0].index, derived.homo)
        self.assertEqual(section.orbital_payload[1].index, derived.lumo)

    def test_open_shell_is_refused_with_a_reason(self):
        derived = orbitals.homo_lumo_indices(10, 3)
        self.assertFalse(derived.ok)
        self.assertIn("open-shell", derived.reason)

    def test_odd_electrons_with_multiplicity_one_is_refused(self):
        derived = orbitals.homo_lumo_indices(11, 1)
        self.assertFalse(derived.ok)
        self.assertIn("closed shell", derived.reason)


class InputEchoTests(unittest.TestCase):
    def test_echo_and_charge_are_read_from_the_output(self):
        echoed = orbitals.input_echo(OPT_FREQ)
        self.assertTrue(any(line.startswith("!") for line in echoed))
        self.assertEqual(orbitals.charge_and_multiplicity(echoed), (0, 1))

    def test_no_echo_no_answer(self):
        self.assertEqual(orbitals.input_echo("nothing"), [])
        self.assertIsNone(orbitals.charge_and_multiplicity([]))


class PlotJobTests(unittest.TestCase):
    def test_plots_block_syntax(self):
        block = orbitals.plots_block(4, 5, stem="water_plots")
        self.assertIn("%plots", block)
        self.assertIn("Format Gaussian_Cube", block)
        self.assertIn("dim1 80", block)
        self.assertIn('MO("water_plots.mo4a.cube", 4, 0)', block)
        self.assertIn('MO("water_plots.mo5a.cube", 5, 0)', block)
        self.assertTrue(block.rstrip().endswith("end"))

    def test_job_is_a_single_point_with_the_runs_own_keywords(self):
        text = orbitals.plot_job_input(OPT_FREQ, ATOMS, 4, 5, stem="water_plots")
        self.assertIsNotNone(text)
        header = [line for line in text.splitlines() if line.startswith("!")][0]
        self.assertIn("SP", header.split())
        self.assertIn("B3LYP", header)
        self.assertIn("def2-SVP", header)
        self.assertNotIn("Freq", header)
        self.assertNotIn("TightOpt", header)
        self.assertIn("* xyz 0 1", text)
        self.assertIn('MO("water_plots.mo5a.cube", 5, 0)', text)
        self.assertEqual(sum(1 for line in text.splitlines() if line.startswith("O ")), 1)

    def test_no_echo_means_no_job(self):
        self.assertIsNone(orbitals.plot_job_input("nothing", ATOMS, 4, 5))


class PlotOrbitalTests(unittest.TestCase):
    def test_input_file_written_and_cube_returned(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()
            seen = {}
            lines = []

            def fake_run(command, **kwargs):
                seen["command"] = command
                seen["cwd"] = kwargs["cwd"]
                with open(os.path.join(folder, "water.mo4a.cube"), "w") as handle:
                    handle.write("cube")
                return subprocess.CompletedProcess(command, 0, "done", "")

            cube = orbitals.plot_orbital("orca_plot.exe", gbw, 4, ATOMS,
                                         run=fake_run, log=lines.append)
            self.assertEqual(cube, os.path.join(folder, "water.mo4a.cube"))
            self.assertEqual(seen["command"][0], "orca_plot.exe")
            self.assertEqual(seen["command"][1], gbw)
            self.assertTrue(seen["command"][2].endswith("water.mo4a.plotinp"))
            self.assertEqual(seen["cwd"], folder)
            self.assertTrue(os.path.isfile(seen["command"][2]))
            with open(seen["command"][2], encoding="utf-8") as handle:
                text = handle.read().splitlines()
            self.assertEqual(text[2], "4 0")
            self.assertIn("command: ", lines[0])
            self.assertTrue(any("exit code: 0" in line for line in lines))

    def test_stale_cube_is_not_mistaken_for_a_new_one(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()
            stale = os.path.join(folder, "water.mo4a.cube")
            open(stale, "w").close()

            def fake_run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, "no plot", "")

            with self.assertRaises(orbitals.OrbitalPlotError):
                orbitals.plot_orbital("orca_plot.exe", gbw, 4, ATOMS, run=fake_run)
            self.assertFalse(os.path.exists(stale))

    def test_no_cube_keeps_what_orca_plot_said(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, "some output\n*** error ***", "")

            with self.assertRaises(orbitals.OrbitalPlotError) as caught:
                orbitals.plot_orbital("orca_plot.exe", gbw, 4, ATOMS, run=fake_run)
            self.assertIn("*** error ***", caught.exception.output)
            self.assertIn("water.mo4a.cube", str(caught.exception))

    def test_missing_orca_plot_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                raise FileNotFoundError(command[0])

            with self.assertRaises(orbitals.OrbitalPlotError):
                orbitals.plot_orbital("nowhere/orca_plot.exe", gbw, 4, ATOMS, run=fake_run)

    def test_pair_writes_both_cubes(self):
        with tempfile.TemporaryDirectory() as folder:
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()

            def fake_run(command, **kwargs):
                with open(command[2], encoding="utf-8") as handle:
                    text = handle.read().splitlines()
                index = text[2].split()[0]
                with open(os.path.join(folder, f"water.mo{index}a.cube"), "w") as handle:
                    handle.write("cube")
                return subprocess.CompletedProcess(command, 0, "", "")

            cubes = orbitals.plot_pair("orca_plot.exe", gbw, HOMO, LUMO, ATOMS,
                                       run=fake_run)
            self.assertEqual([orbital.role for orbital, _ in cubes], ["HOMO", "LUMO"])
            self.assertTrue(cubes[0][1].endswith("water.mo4a.cube"))
            self.assertTrue(cubes[1][1].endswith("water.mo5a.cube"))


class RealSubprocessTests(unittest.TestCase):
    """The same call the app makes, against a stand-in orca_plot on disk."""

    def test_stand_in_orca_plot_writes_the_cube_it_is_asked_for(self):
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, "orca_plot")
            with open(script, "w", encoding="utf-8") as handle:
                handle.write(
                    "#!/bin/sh\n"
                    "# stand-in: read the input file, write the cube it names\n"
                    'cube=$(sed -n "6p" "$2")\n'
                    'orb=$(sed -n "3p" "$2" | cut -d" " -f1)\n'
                    'echo "plot type 1, orbital $orb"\n'
                    'printf "cube for orbital %s\\n" "$orb" > "$cube"\n'
                )
            os.chmod(script, 0o755)
            gbw = os.path.join(folder, "water.gbw")
            open(gbw, "w").close()
            lines = []
            cube = orbitals.plot_orbital(script, gbw, 4, ATOMS, log=lines.append)
            self.assertTrue(os.path.isfile(cube))
            with open(cube, encoding="utf-8") as handle:
                self.assertIn("orbital 4", handle.read())
            joined = "\n".join(lines)
            self.assertIn("command:", joined)
            self.assertIn("plot type 1, orbital 4", joined)


class WindowTests(unittest.TestCase):
    def _window(self, bridge=None, plotter=None, lumo=LUMO):
        folder = tempfile.mkdtemp()
        out = os.path.join(folder, "water.out")
        open(out, "w").close()
        return OrbitalWindow(HOMO, lumo, out, os.path.join(folder, "orca.exe"),
                             bridge=bridge, plotter=plotter, atoms=ATOMS,
                             output_text=OPT_FREQ), folder

    def _cubes(self, folder, sign: float = 1.0):
        cubes = []
        for index in (4, 5):
            path = os.path.join(folder, f"water.mo{index}a.cube")
            _write_cube(path, sign=sign)
            cubes.append(path)
        return cubes

    def _drawn(self, window, folder):
        cubes = self._cubes(folder)
        window.cubes = {"HOMO": cubes[0], "LUMO": cubes[1]}
        self.assertTrue(window._show_surfaces())
        return window

    def test_a_resize_keeps_the_view_the_isovalue_and_the_panels(self):
        window, folder = self._window()
        self._drawn(window, folder)
        window.show()
        window.resize(1100, 800)
        QApplication.processEvents()
        before = (window.camera.yaw, window.camera.pitch, window.camera.zoom
                  if hasattr(window.camera, "zoom") else 1.0)
        window.resize(600, 500)
        QApplication.processEvents()
        after = (window.camera.yaw, window.camera.pitch, window.camera.zoom
                 if hasattr(window.camera, "zoom") else 1.0)
        self.assertEqual(before, after)
        self.assertEqual(window.isovalue_box.value(), 0.03)
        self.assertTrue(window.homo_panel.isVisible())
        self.assertTrue(window.lumo_panel.isVisible())
        # Both panels follow the one camera, before and after the resize.
        window.camera.yaw = 0.9
        window._sync_views()
        QApplication.processEvents()
        self.assertAlmostEqual(window.homo_panel.canvas.camera.yaw, 0.9)
        self.assertAlmostEqual(window.lumo_panel.canvas.camera.yaw, 0.9)

    def test_large_puts_one_orbital_across_the_window_and_back(self):
        window, folder = self._window()
        self._drawn(window, folder)
        window.show()
        window.resize(1100, 800)
        QApplication.processEvents()
        narrow = window.homo_panel.width()
        window.show_one_large(window.homo_panel)
        QApplication.processEvents()
        self.assertFalse(window.lumo_panel.isVisible())
        self.assertGreater(window.homo_panel.width(), narrow * 1.5)
        self.assertEqual(window.homo_panel.large_button.text(), "Both")
        window.show_one_large(window.homo_panel)
        QApplication.processEvents()
        self.assertTrue(window.lumo_panel.isVisible())
        self.assertEqual(window.homo_panel.large_button.text(), "Large")

    def test_a_cube_with_two_comment_lines_is_read_without_a_complaint(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "two_comments.cube")
        grid = cube_module.synthetic_cube(lambda x, y, z: 2.0 - (x * x + y * y + z * z) ** 0.5,
                                          counts=8, half_width=3.0)
        lines = ["first comment", "second comment",
                 "1 %.6f %.6f %.6f" % grid.origin, "8 8.0 0.0 0.0 0.0"]
        for axis in range(3):
            step = grid.steps[axis]
            lines.append(f"{grid.counts[axis]} {step[0]:.6f} {step[1]:.6f} {step[2]:.6f}")
        values = grid.values.reshape(-1)
        for start in range(0, values.size, 6):
            lines.append(" ".join(f"{value:.6f}" for value in values[start:start + 6]))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        read = cube_module.read_cube(path)
        self.assertEqual(read.counts, (8, 8, 8))
        self.assertEqual(read.atoms[0][0], 8)

    def cube_text(self, grid) -> list[str]:
        lines = ["comment", "1 %.6f %.6f %.6f" % grid.origin, "8 8.0 0.0 0.0 0.0"]
        for axis in range(3):
            step = grid.steps[axis]
            lines.append(f"{grid.counts[axis]} {step[0]:.6f} {step[1]:.6f} {step[2]:.6f}")
        values = grid.values.reshape(-1)
        for start in range(0, values.size, 6):
            lines.append(" ".join(f"{value:.6f}" for value in values[start:start + 6]))
        return lines

    def test_a_cube_with_a_blank_line_after_every_line_is_read_whole(self):
        # A doubled line ending puts an empty line after every line of the file,
        # which is what his own .out carried. The grid is the same either way.
        grid = cube_module.synthetic_cube(
            lambda x, y, z: 2.0 - (x * x + y * y + z * z) ** 0.5,
            counts=8, half_width=3.0)
        folder = tempfile.mkdtemp()
        plain = os.path.join(folder, "plain.cube")
        doubled = os.path.join(folder, "doubled.cube")
        lines = self.cube_text(grid)
        with open(plain, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        with open(doubled, "w", encoding="utf-8") as handle:
            handle.write("\n\n".join(lines) + "\n\n")
        one = cube_module.read_cube(plain)
        two = cube_module.read_cube(doubled)
        self.assertEqual(two.counts, one.counts)
        self.assertEqual(two.atoms, one.atoms)
        self.assertEqual(two.origin, one.origin)
        self.assertTrue((two.values == one.values).all())

    def test_his_real_orca_cube_is_read(self):
        # ORCA writes the three grid axes straight after the atom count, marks
        # an orbital cube with a negative atom count, and puts the dataset line
        # after the atoms. This is his own file, unmodified.
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "benzene_sp_mo20a.cube")
        grid = cube_module.read_cube(path)
        self.assertEqual(grid.counts, (80, 80, 80))
        self.assertEqual(len(grid.atoms), 12)
        self.assertEqual(grid.datasets, 1)
        self.assertEqual(grid.orbital, 20)
        self.assertEqual(grid.values.size, 80 * 80 * 80)
        self.assertLess(grid.values.min(), 0.0)
        self.assertGreater(grid.values.max(), 0.0)
        self.assertEqual(grid.atoms[0][0], 1)

    def test_a_malformed_line_names_what_it_expected_and_found(self):
        grid = cube_module.synthetic_cube(lambda x, y, z: x + y + z,
                                          counts=8, half_width=3.0)
        lines = self.cube_text(grid)
        lines[2] = "not a counts line"
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "bad.cube")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        with self.assertRaises(cube_module.CubeError) as caught:
            cube_module.read_cube(path)
        message = str(caught.exception)
        self.assertIn("should hold an atom", message)
        self.assertIn("not a counts line", message)
        self.assertNotIn("is not in cube format", message)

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

    def test_orca_plot_missing_offers_the_plot_job(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca.exe"), "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, [os.path.join(folder, "orca.exe")],
                                   atoms=ATOMS, output_text=OPT_FREQ)
            window.draw()
            self.assertIn("Write a plot job", window.message)
            self.assertIn("orca_plot.exe", window.message)
            self.assertTrue(window.plot_job_button.isDefault())
            self.assertTrue(window.plot_job_button.isEnabled())

    def test_missing_orca_plot_says_where_it_looked(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                                   atoms=ATOMS, output_text=OPT_FREQ)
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
                atoms=ATOMS, output_text=OPT_FREQ,
            )
            window.mode_box.setCurrentIndex(1)  # Avogadro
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
                atoms=ATOMS, output_text=OPT_FREQ,
            )
            window.mode_box.setCurrentIndex(1)  # Avogadro
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertEqual(bridge.calls[0][1], 0.03)
            window.isovalue_box.setValue(0.05)
            self.assertEqual(bridge.calls[-1][1], 0.05)

    def test_the_bridge_is_asked_even_when_it_says_it_is_not_connected(self):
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
                atoms=ATOMS, output_text=OPT_FREQ,
            )
            window.mode_box.setCurrentIndex(1)  # Avogadro
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            # it must ask anyway: the bridge starts Avogadro and reports what
            # happened, which is the whole point of the log
            self.assertEqual(len(bridge.calls), 1)
            self.assertEqual(bridge.calls[0][0], cubes[0])

    def test_no_bridge_at_all_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            open(os.path.join(folder, "orca_plot.exe"), "w").close()
            cubes = self._cubes(folder)
            window = OrbitalWindow(
                HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
                atoms=ATOMS, output_text=OPT_FREQ,
            )
            window.mode_box.setCurrentIndex(1)  # Avogadro, with no bridge at all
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
                                   os.path.join(folder, "orca.exe"), plotter=failing,
                                   atoms=ATOMS, output_text=OPT_FREQ)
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
                atoms=ATOMS, output_text=OPT_FREQ,
            )
            window.mode_box.setCurrentIndex(1)  # Avogadro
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


class DiagnosticsTests(unittest.TestCase):
    def test_failed_draw_writes_a_log_beside_the_output(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                                   atoms=ATOMS, output_text=OPT_FREQ)
            window.draw()
            log = os.path.join(folder, "water-orbitals.log")
            self.assertTrue(os.path.isfile(log))
            with open(log, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("pressed Draw both", text)
            self.assertIn("no .gbw", text)
            self.assertIn("orca:", text)

    def test_plot_job_button_writes_the_input(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
                                   atoms=ATOMS, output_text=OPT_FREQ)
            path = window.write_plot_job()
            self.assertTrue(path.endswith("water_plots.inp"))
            self.assertTrue(os.path.isfile(path))
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("%plots", text)
            self.assertIn("MO(\"water_plots.mo4a.cube\", 4, 0)", text)
            self.assertIn("SP", text.splitlines()[4])

    def test_no_geometry_is_said_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "water.out")
            open(out, "w").close()
            open(os.path.join(folder, "water.gbw"), "w").close()
            window = OrbitalWindow(HOMO, LUMO, out, os.path.join(folder, "orca.exe"))
            window.draw()
            self.assertIn("coordinates", window.message)


class CubeFileTests(unittest.TestCase):
    def test_read_back_what_was_written(self):
        with tempfile.TemporaryDirectory() as folder:
            path = _write_cube(os.path.join(folder, "sphere.cube"), counts=20)
            grid = cube_module.read_cube(path)
            self.assertEqual(grid.shape, (20, 20, 20))
            self.assertEqual(len(grid.atoms), 1)
            # the grid samples the sphere at -4 .. 4, so the centre sits
            # between two points and interpolates just under the radius
            centre = grid.value_at(np.array([0.0, 0.0, 0.0]))
            self.assertGreater(centre, 1.4)
            self.assertLessEqual(centre, 2.0)

    def test_a_file_that_is_not_a_cube_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "junk.cube")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("not a cube\n")
            with self.assertRaises(cube_module.CubeError):
                cube_module.read_cube(path)

    def test_a_grid_that_is_too_short_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "short.cube")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("c\n1 0 0 0\n8 0 0 0\n4 0.1 0 0\n4 0 0.1 0\n4 0 0 0.1\n1 2 3\n")
            with self.assertRaises(cube_module.CubeError):
                cube_module.read_cube(path)


class IsosurfaceTests(unittest.TestCase):
    def _sphere(self, counts=40, radius=2.0):
        import numpy as np

        return cube_module.synthetic_cube(
            lambda x, y, z: radius - np.sqrt(x * x + y * y + z * z),
            counts=counts, half_width=5.0,
        )

    def test_a_sphere_comes_out_at_its_radius(self):
        import numpy as np

        surface = isosurface.surface_nets(self._sphere(), 0.0, sign=1.0)
        self.assertFalse(surface.empty)
        radius = np.linalg.norm(surface.vertices, axis=1)
        self.assertAlmostEqual(radius.min(), 2.0, places=1)
        self.assertAlmostEqual(radius.max(), 2.0, places=1)

    def test_a_level_the_field_never_reaches_is_empty(self):
        surface = isosurface.surface_nets(self._sphere(), 99.0, sign=1.0)
        self.assertTrue(surface.empty)

    def test_the_two_signs_are_two_surfaces(self):
        import numpy as np

        grid = cube_module.synthetic_cube(
            lambda x, y, z: 5.0 * z * np.exp(-1.5 * (x * x + y * y + z * z)),
            counts=40, half_width=5.0,
        )
        up = isosurface.surface_nets(grid, 0.05, sign=1.0)
        down = isosurface.surface_nets(grid, 0.05, sign=-1.0)
        self.assertGreater(up.vertices[:, 2].mean(), 0.2)
        self.assertLess(down.vertices[:, 2].mean(), -0.2)


class AppRendererTests(unittest.TestCase):
    def _window(self, folder):
        out = os.path.join(folder, "water.out")
        open(out, "w").close()
        open(os.path.join(folder, "water.gbw"), "w").close()
        open(os.path.join(folder, "orca_plot.exe"), "w").close()
        cubes = []
        for index in (4, 5):
            cubes.append(_write_cube(os.path.join(folder, f"water.mo{index}a.cube")))
        window = OrbitalWindow(
            HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
            plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            atoms=ATOMS, output_text=OPT_FREQ,
        )
        return window, cubes

    def test_the_app_draws_both_panels_with_no_avogadro(self):
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            self.assertEqual(window.mode_box.currentData(), "app")
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertTrue(window.homo_panel.canvas.has_surface)
            self.assertTrue(window.lumo_panel.canvas.has_surface)
            self.assertTrue(window.save_button.isEnabled())
            self.assertFalse(window.message)

    def test_both_panels_share_one_camera(self):
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            window.homo_panel.canvas.camera.yaw = 1.2
            window.homo_panel.canvas.view_changed.emit()
            self.assertIs(window.homo_panel.canvas.camera, window.lumo_panel.canvas.camera)
            self.assertAlmostEqual(window.lumo_panel.canvas.camera.yaw, 1.2)

    def test_a_drag_rotates_the_shared_camera(self):
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent

        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            canvas = window.homo_panel.canvas
            before = window.camera.yaw
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(20, 20),
                                QPointF(20, 20), Qt.MouseButton.LeftButton,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            move = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(60, 20),
                               QPointF(60, 20), Qt.MouseButton.NoButton,
                               Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(60, 20),
                                  QPointF(60, 20), Qt.MouseButton.LeftButton,
                                  Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            canvas.mousePressEvent(press)
            canvas.mouseMoveEvent(move)
            canvas.mouseReleaseEvent(release)
            self.assertGreater(window.camera.yaw, before)

    def test_reset_view_puts_it_back(self):
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            window.draw()
            window.wait_for_plots()
            window.camera.yaw = 2.0
            window.camera.zoom = 0.5
            window.reset_view()
            self.assertAlmostEqual(window.camera.yaw, 0.55)
            self.assertAlmostEqual(window.camera.zoom, 1.0)

    def test_the_isovalue_re_extracts(self):
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            canvas = window.homo_panel.canvas
            faces_before = sum(len(surface.faces) for surface in canvas.surfaces[1])
            window.isovalue_box.setValue(1.5)
            faces_after = sum(len(surface.faces) for surface in canvas.surfaces[1])
            self.assertGreater(faces_before, 0)
            self.assertNotEqual(faces_before, faces_after)

    def test_saving_keeps_the_angle_on_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._window(folder)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            first = os.path.join(folder, "a.png")
            window.save_png_to(first)
            window.camera.yaw += 1.0
            window._sync_views()
            second = os.path.join(folder, "b.png")
            window.save_png_to(second)
            self.assertTrue(os.path.isfile(first) and os.path.isfile(second))
            with open(first, "rb") as handle:
                one = handle.read()
            with open(second, "rb") as handle:
                two = handle.read()
            self.assertNotEqual(one, two)


class ModeClarityTests(unittest.TestCase):
    """A still picture must never look like a panel that can be turned."""

    def _window(self, folder):
        out = os.path.join(folder, "water.out")
        open(out, "w").close()
        open(os.path.join(folder, "water.gbw"), "w").close()
        open(os.path.join(folder, "orca_plot.exe"), "w").close()
        cubes = []
        for index in (4, 5):
            cubes.append(_write_cube(os.path.join(folder, f"water.mo{index}a.cube")))
        image = _picture(os.path.join(folder, "orbital.png"))
        bridge = FakeBridge(image=image)
        window = OrbitalWindow(
            HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
            bridge=bridge,
            plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
            atoms=ATOMS, output_text=OPT_FREQ,
        )
        return window

    def test_a_fresh_window_starts_with_the_interactive_panels(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self._window(folder)
            self.assertEqual(window.mode_box.currentData(), "app")
            self.assertIn("turn them with the mouse", window.heading.text())

    def test_avogadro_mode_says_it_is_a_still_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self._window(folder)
            window.mode_box.setCurrentIndex(1)
            self.assertIn("still picture", window.heading.text())
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertIn("dragging does nothing", window.homo_panel.status.text())
            self.assertIn("This window", window.homo_panel.status.text())

    def test_clicking_the_still_picture_explains_itself(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self._window(folder)
            window.mode_box.setCurrentIndex(1)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            window.homo_panel.image.clicked.emit()
            self.assertIn("cannot be turned", window.message)
            self.assertIn("This window", window.message)

    def test_reset_view_is_offered_only_where_it_does_something(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self._window(folder)
            self.assertTrue(window.reset_button.isEnabled())
            window.mode_box.setCurrentIndex(1)
            self.assertFalse(window.reset_button.isEnabled())
            window.mode_box.setCurrentIndex(0)
            self.assertTrue(window.reset_button.isEnabled())

    def test_the_interactive_mode_carries_no_such_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self._window(folder)
            window.draw()
            window.wait_for_plots()
            _app.processEvents()
            self.assertNotIn("dragging does nothing", window.homo_panel.status.text())
            self.assertNotIn("still picture", window.heading.text())


class SearchPathTests(unittest.TestCase):
    """The orbital window looks where the runs actually get ORCA from."""

    def test_the_resolved_orca_is_among_the_places_looked(self):
        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(QSettings(os.path.join(folder, "s.ini"),
                                          QSettings.Format.IniFormat))
            window = MainWindow(settings)
            paths = window.orca_search_paths()
            window.close()
        self.assertTrue(paths)
        # the usual install folders come from the same search the runner uses
        self.assertTrue(any("ORCA" in path.upper() for path in paths))

    def test_a_configured_orca_comes_first(self):
        from PySide6.QtCore import QSettings

        from orca_workbench.main_window import MainWindow
        from orca_workbench.settings import Settings

        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(QSettings(os.path.join(folder, "s.ini"),
                                          QSettings.Format.IniFormat))
            settings.set_orca_path(r"C:\ORCA_7.0\orca.exe")
            window = MainWindow(settings)
            paths = window.orca_search_paths()
            window.close()
        self.assertEqual(paths[0], r"C:\ORCA_7.0\orca.exe")


class AvogadroLaunchDiagnosisTests(unittest.TestCase):
    """A window that flashes and closes has to leave a record behind."""

    def test_a_crashing_avogadro_is_reported_with_its_output(self):
        import time

        from PySide6.QtCore import QSettings

        from orca_workbench.avogadro_bridge import AvogadroBridge
        from orca_workbench.settings import Settings

        with tempfile.TemporaryDirectory() as folder:
            fake = os.path.join(folder, "avogadro")
            with open(fake, "w", encoding="utf-8") as handle:
                handle.write(
                    "#!/bin/sh\n"
                    'echo "boom: no OpenGL context"\n'
                    "exit 3\n"
                )
            os.chmod(fake, 0o755)
            settings = Settings(QSettings(os.path.join(folder, "s.ini"),
                                          QSettings.Format.IniFormat))
            settings.set_avogadro_path(fake)
            bridge = AvogadroBridge(settings)
            bridge.start_timeout = 5.0
            problems, lines = [], []
            bridge.problem.connect(problems.append)
            bridge.diag.connect(lines.append)
            bridge.render_cube(os.path.join(folder, "x.cube"), 0.03)
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not problems:
                _app.processEvents()
                time.sleep(0.05)
            self.assertTrue(problems, "nothing was reported about the failed launch")
            joined = "\n".join(problems)
            self.assertIn("exit code 3", joined)
            self.assertIn("boom: no OpenGL context", joined)
            self.assertTrue(any("starting" in line for line in lines))
            self.assertTrue(any("working directory" in line for line in lines))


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
                                output_path="/tmp/water.out",
                                orca_paths=["/tmp/orca.exe"],
                                output_text=OPT_FREQ)
        window = dialog.make_orbital_window()
        self.assertIsNotNone(window)
        self.assertEqual(window.homo.index, 4)
        self.assertEqual(window.lumo.index, 5)


if __name__ == "__main__":
    unittest.main()
