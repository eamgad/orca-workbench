"""The window's own 3D structure view: bonds, the camera and the drawing.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import (  # noqa: E402
    QEventLoop,
    QPoint,
    QPointF,
    QSettings,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QImage, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from orca_workbench import structure_view  # noqa: E402
from orca_workbench.geometry import Atom, parse_geometry  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STUB = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")
CAFFEINE_SDF = os.path.join(HERE, "data", "caffeine.sdf")

WATER = parse_geometry(open(WATER_XYZ, encoding="utf-8").read())

METHANE = [
    Atom("C", 0.0000, 0.0000, 0.0000),
    Atom("H", 0.6291, 0.6291, 0.6291),
    Atom("H", -0.6291, -0.6291, 0.6291),
    Atom("H", -0.6291, 0.6291, -0.6291),
    Atom("H", 0.6291, -0.6291, -0.6291),
]


def ink(image) -> int:
    """How many sampled pixels are not background: proof something was drawn."""
    return sum(
        1
        for y in range(0, image.height(), 3)
        for x in range(0, image.width(), 3)
        if image.pixelColor(x, y).lightness() > 40
    )


class BondTests(unittest.TestCase):
    def test_water_has_two_bonds_and_no_h_h_bond(self):
        bonds = structure_view.perceive_bonds(WATER)
        pairs = {tuple(sorted((first, second))) for first, second, _ in bonds}
        self.assertEqual(pairs, {(0, 1), (0, 2)})
        self.assertTrue(all(order == 1 for _, _, order in bonds))

    def test_methane_has_four_bonds(self):
        bonds = structure_view.perceive_bonds(METHANE)
        self.assertEqual(len(bonds), 4)
        self.assertTrue(all(first == 0 for first, _, _ in bonds))

    def test_a_hydrogen_bond_is_not_a_bond(self):
        """1.9 A between O and H is a hydrogen bond, not a covalent one."""
        atoms = [Atom("O", 0.0, 0.0, 0.0), Atom("H", 0.0, 0.0, 1.9)]
        self.assertEqual(structure_view.perceive_bonds(atoms), ())

    def test_two_atoms_on_top_of_each_other_are_not_bonded(self):
        atoms = [Atom("C", 0.0, 0.0, 0.0), Atom("C", 0.0, 0.0, 0.0)]
        self.assertEqual(structure_view.perceive_bonds(atoms), ())

    def test_a_metal_bonds_to_its_ligand(self):
        atoms = [Atom("Fe", 0.0, 0.0, 0.0), Atom("N", 0.0, 0.0, 1.9)]
        self.assertEqual(structure_view.perceive_bonds(atoms), ((0, 1, 1),))

    def test_one_atom_has_no_bonds(self):
        self.assertEqual(structure_view.perceive_bonds([Atom("C", 0.0, 0.0, 0.0)]), ())


class ElementTests(unittest.TestCase):
    def test_the_common_elements_are_coloured_and_sized(self):
        for symbol in ("H", "C", "N", "O", "F", "P", "S", "Cl", "Br", "I"):
            style = structure_view.element_style(symbol)
            self.assertGreater(style.vdw, 0.0, symbol)
            self.assertGreater(style.covalent, 0.0, symbol)
        self.assertEqual(structure_view.element_style("O").colour, (255, 13, 13))
        self.assertEqual(structure_view.element_style("N").colour, (48, 80, 248))

    def test_an_element_outside_the_table_still_draws(self):
        style = structure_view.element_style("Uuo")
        self.assertGreater(style.vdw, 0.0)
        self.assertGreater(style.covalent, 0.0)


class CanvasTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_canvas(self, atoms=None, bonds=None):
        canvas = structure_view.StructureCanvas()
        canvas.resize(420, 340)
        canvas.set_geometry(atoms if atoms is not None else WATER, bonds)
        return canvas

    # -- the camera ----------------------------------------------------
    def test_a_drag_turns_the_molecule(self):
        canvas = self.make_canvas()
        before = canvas.camera.yaw
        canvas.mousePressEvent(self._mouse(QMouseEvent.Type.MouseButtonPress, 20, 20))
        canvas.mouseMoveEvent(self._mouse(QMouseEvent.Type.MouseMove, 70, 40))
        canvas.mouseReleaseEvent(
            self._mouse(QMouseEvent.Type.MouseButtonRelease, 70, 40,
                        button=Qt.MouseButton.NoButton, buttons=Qt.MouseButton.NoButton)
        )
        self.assertGreater(canvas.camera.yaw, before)
        self.assertGreater(canvas.camera.pitch, 0.32)

    def test_a_shift_drag_moves_the_molecule_instead(self):
        canvas = self.make_canvas()
        yaw = canvas.camera.yaw
        canvas.mousePressEvent(
            self._mouse(QMouseEvent.Type.MouseButtonPress, 20, 20,
                        modifiers=Qt.KeyboardModifier.ShiftModifier)
        )
        canvas.mouseMoveEvent(
            self._mouse(QMouseEvent.Type.MouseMove, 60, 50,
                        modifiers=Qt.KeyboardModifier.ShiftModifier)
        )
        self.assertAlmostEqual(canvas.camera.yaw, yaw)
        self.assertAlmostEqual(canvas.camera.pan_x, 40.0)
        self.assertAlmostEqual(canvas.camera.pan_y, 30.0)

    def test_a_middle_drag_also_moves_it(self):
        canvas = self.make_canvas()
        canvas.mousePressEvent(
            self._mouse(QMouseEvent.Type.MouseButtonPress, 20, 20,
                        button=Qt.MouseButton.MiddleButton)
        )
        canvas.mouseMoveEvent(self._mouse(QMouseEvent.Type.MouseMove, 10, 20))
        self.assertAlmostEqual(canvas.camera.pan_x, -10.0)
        self.assertAlmostEqual(canvas.camera.yaw, 0.55)

    def test_the_wheel_zooms_both_ways_and_stops_at_the_limits(self):
        canvas = self.make_canvas()
        canvas.wheelEvent(self._wheel(120))
        self.assertGreater(canvas.camera.zoom, 1.0)
        for _ in range(60):
            canvas.wheelEvent(self._wheel(120))
        self.assertAlmostEqual(canvas.camera.zoom, structure_view.ZOOM_MAX)
        for _ in range(120):
            canvas.wheelEvent(self._wheel(-120))
        self.assertAlmostEqual(canvas.camera.zoom, structure_view.ZOOM_MIN)

    def test_reset_puts_the_view_back(self):
        canvas = self.make_canvas()
        canvas.camera.yaw = 2.4
        canvas.camera.pitch = -0.9
        canvas.camera.zoom = 3.0
        canvas.camera.pan_x = 120.0
        canvas.reset_view()
        self.assertAlmostEqual(canvas.camera.yaw, structure_view.DEFAULT_YAW)
        self.assertAlmostEqual(canvas.camera.pitch, structure_view.DEFAULT_PITCH)
        self.assertAlmostEqual(canvas.camera.zoom, 1.0)
        self.assertAlmostEqual(canvas.camera.pan_x, 0.0)

    # -- the geometry on the canvas ------------------------------------
    def test_bonds_the_file_states_are_used_as_stated(self):
        canvas = self.make_canvas(WATER, ((0, 1, 2), (0, 2, 1)))
        self.assertEqual(canvas.bond_source, "file")
        self.assertEqual(canvas.bonds, ((0, 1, 2), (0, 2, 1)))

    def test_a_geometry_without_bonds_has_them_perceived(self):
        canvas = self.make_canvas(WATER)
        self.assertEqual(canvas.bond_source, "distances")
        self.assertEqual(canvas.bond_count(), 2)

    def test_a_bond_to_an_atom_that_is_not_there_is_dropped(self):
        canvas = self.make_canvas(WATER, ((0, 1, 1), (0, 9, 1), (2, 2, 1)))
        self.assertEqual(canvas.bonds, ((0, 1, 1),))

    def test_an_aromatic_bond_is_drawn_as_a_single_stick(self):
        canvas = self.make_canvas(WATER, ((0, 1, 4),))
        self.assertEqual(canvas.bonds, ((0, 1, 1),))

    def test_a_cleared_canvas_has_nothing(self):
        canvas = self.make_canvas()
        canvas.clear()
        self.assertFalse(canvas.has_geometry)
        self.assertEqual(canvas.bond_count(), 0)

    # -- the background ------------------------------------------------
    def test_the_background_starts_dark(self):
        canvas = structure_view.StructureCanvas()
        self.assertEqual(canvas.background.name(),
                         structure_view.DEFAULT_BACKGROUND)
        self.assertLess(canvas.background.lightness(), 128)

    def test_a_chosen_background_is_the_colour_behind_the_molecule(self):
        canvas = self.make_canvas()
        canvas.set_background(QColor("#ffffff"))
        image = canvas.render_image(200, 160)
        corner = image.pixelColor(4, 4)
        self.assertGreater(corner.lightness(), 235)
        self.assertGreater(corner.red(), 235)

    def test_a_nonsense_colour_is_ignored(self):
        canvas = self.make_canvas()
        before = canvas.background.name()
        canvas.set_background(QColor())
        self.assertEqual(canvas.background.name(), before)

    def test_the_hint_text_stays_readable_on_either_background(self):
        canvas = self.make_canvas()
        dark_hint = canvas.hint_colour.lightness()
        canvas.set_background(QColor("#f4f6f8"))
        light_hint = canvas.hint_colour.lightness()
        self.assertGreater(dark_hint, 120)
        self.assertLess(light_hint, 120)

    # -- the drawing ---------------------------------------------------
    def test_the_molecule_is_drawn(self):
        canvas = self.make_canvas()
        self.assertGreater(ink(canvas.render_image(420, 340)), 2000)

    def test_an_empty_canvas_still_draws_its_hint(self):
        canvas = structure_view.StructureCanvas()
        canvas.resize(420, 340)
        self.assertGreater(ink(canvas.render_image(420, 340)), 20)

    def test_zooming_in_covers_more_of_the_canvas(self):
        canvas = self.make_canvas()
        plain = ink(canvas.render_image(420, 340))
        canvas.camera.zoom = 2.0
        zoomed = ink(canvas.render_image(420, 340))
        self.assertGreater(zoomed, plain)

    def test_a_caffeine_ball_and_stick_draws(self):
        from orca_workbench import molfiles

        record = molfiles.read_mol_file(CAFFEINE_SDF)[0]
        canvas = self.make_canvas(list(record.atoms), record.bond_list)
        self.assertEqual(canvas.bond_source, "file")
        self.assertEqual(canvas.bond_count(), 25)
        self.assertGreater(ink(canvas.render_image(500, 400)), 1500)

    # -- helpers -------------------------------------------------------
    def _mouse(self, kind, x, y, button=Qt.MouseButton.LeftButton,
               buttons=Qt.MouseButton.LeftButton, modifiers=None):
        modifiers = modifiers or Qt.KeyboardModifier.NoModifier
        return QMouseEvent(kind, QPointF(x, y), QPointF(x, y), button, buttons,
                           modifiers)

    def _wheel(self, delta):
        return QWheelEvent(
            QPointF(100, 100), QPointF(100, 100), QPoint(0, 0), QPoint(0, delta),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase, False,
        )


class PaneTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_pane(self, settings=None):
        pane = structure_view.StructurePane(settings)
        pane.resize(560, 340)
        return pane

    def test_the_loaded_geometry_is_what_is_shown(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        self.assertEqual(pane.atom_count(), 3)
        self.assertIn("water.xyz", pane.status_text())
        self.assertIn("2 bonds", pane.status_text())
        self.assertIn("from the distances", pane.status_text())

    def test_a_run_geometry_takes_over_and_can_be_left(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        pane.set_run_geometry(METHANE, "water_opt.out")
        self.assertEqual(pane.showing, "run")
        self.assertEqual(pane.atom_count(), 5)
        self.assertIn("Final geometry", pane.status_text())
        self.assertIn("water_opt.out", pane.status_text())
        self.assertTrue(pane.source_button.isVisibleTo(pane))
        pane.toggle_source()
        self.assertEqual(pane.showing, "loaded")
        self.assertEqual(pane.atom_count(), 3)
        self.assertIn("water.xyz", pane.status_text())

    def test_a_loaded_geometry_drops_the_old_run_geometry(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        pane.set_run_geometry(METHANE, "water_opt.out")
        pane.set_geometry(METHANE, None, "methane.xyz")
        self.assertEqual(pane.showing, "loaded")
        self.assertFalse(pane.source_button.isVisibleTo(pane))

    def test_clearing_says_there_is_nothing(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        pane.clear()
        self.assertEqual(pane.atom_count(), 0)
        self.assertIn("No geometry loaded", pane.status_text())

    def test_the_big_window_shows_the_same_molecule_and_shares_the_view(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        window = pane.open_window()
        try:
            self.assertIs(window.canvas.camera, pane.canvas.camera)
            self.assertEqual(len(window.canvas.atoms), 3)
            self.assertIn("water.xyz", window.windowTitle())
            pane.canvas.camera.yaw = 1.1
            pane.set_geometry(METHANE, None, "methane.xyz")
            self.assertEqual(len(window.canvas.atoms), 5)
            self.assertIn("methane.xyz", window.windowTitle())
        finally:
            window.close()
            window.deleteLater()

    def test_the_background_is_remembered_between_sessions(self):
        folder = tempfile.mkdtemp()
        try:
            ini = os.path.join(folder, "settings.ini")
            first = self.make_pane(
                Settings(QSettings(ini, QSettings.IniFormat))
            )
            first.set_background(QColor("#f4f6f8"))
            second = self.make_pane(
                Settings(QSettings(ini, QSettings.IniFormat))
            )
            self.assertEqual(second.canvas.background.name(), "#f4f6f8")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_the_default_background_is_used_when_nothing_is_saved(self):
        folder = tempfile.mkdtemp()
        try:
            pane = self.make_pane(
                Settings(QSettings(os.path.join(folder, "settings.ini"),
                                   QSettings.IniFormat))
            )
            self.assertEqual(pane.canvas.background.name(),
                             structure_view.DEFAULT_BACKGROUND)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_the_big_window_shares_the_background_both_ways(self):
        folder = tempfile.mkdtemp()
        try:
            settings = Settings(QSettings(os.path.join(folder, "settings.ini"),
                                          QSettings.IniFormat))
            pane = self.make_pane(settings)
            pane.set_geometry(WATER, None, "water.xyz")
            window = pane.open_window()
            try:
                pane.set_background(QColor("#20303a"))
                self.assertEqual(window.canvas.background.name(), "#20303a")
                window.background_changed.emit(QColor("#ffffff"))
                self.assertEqual(pane.canvas.background.name(), "#ffffff")
                self.assertEqual(settings.structure_background(), "#ffffff")
            finally:
                window.close()
                window.deleteLater()
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_the_big_window_saves_a_png(self):
        pane = self.make_pane()
        pane.set_geometry(WATER, None, "water.xyz")
        window = pane.open_window()
        folder = tempfile.mkdtemp()
        try:
            target = os.path.join(folder, "structure.png")
            self.assertTrue(window.save_png_to(target))
            self.assertGreater(os.path.getsize(target), 1000)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            window.close()
            window.deleteLater()


def make_stub_executable() -> str:
    os.chmod(STUB, os.stat(STUB).st_mode | stat.S_IXUSR | stat.S_IXGRP)
    return STUB


class WindowTests(unittest.TestCase):
    """The view inside the window: what is loaded, and what a run leaves behind."""

    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.settings = Settings(
            QSettings(os.path.join(self.folder, "settings.ini"), QSettings.IniFormat)
        )
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def load_water(self) -> str:
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        self.assertTrue(self.window.load_xyz_file(target))
        return target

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

    def test_the_view_is_a_tab_beside_avogadro(self):
        titles = [self.window.view_tabs.tabText(index)
                  for index in range(self.window.view_tabs.count())]
        self.assertEqual(titles, ["3D structure", "Avogadro 2"])
        self.assertIs(self.window.view_tabs.widget(0), self.window.structure)
        self.assertIs(self.window.view_tabs.widget(1), self.window.avogadro)

    def test_loading_a_geometry_fills_the_view(self):
        self.load_water()
        self.assertEqual(self.window.structure.atom_count(), 3)
        self.assertIn("water.xyz", self.window.structure.status_text())

    # -- the two ways a geometry arrives, from the action the user chooses --
    def menu_action(self, text: str):
        """The File menu entry itself, not the handler behind it."""
        for menu in self.window.menuBar().actions():
            if menu.text().replace("&", "") != "File":
                continue
            for action in menu.menu().actions():
                if action.text().replace("&", "").startswith(text):
                    return action
        self.fail(f"no File > {text} entry")

    def assert_shown_everywhere(self, source: str) -> None:
        """The table, the view's model and the view's own pixels, together."""
        self.assertEqual(self.window.atom_model.rowCount(), 3)
        canvas = self.window.structure.canvas
        self.assertEqual(len(canvas.atoms), 3)
        self.assertEqual(canvas.bond_count(), 2)
        self.assertIn(source, self.window.structure.status_text())
        self.assertIs(self.window.view_tabs.currentWidget(), self.window.structure)
        # Avogadro is not running here, so the page he lands on must be the
        # structure and never the empty "not running" notice.
        self.assertFalse(self.window.avogadro_bridge.is_connected())
        self.assertFalse(self.window.avogadro.has_picture())
        self.assertTrue(self.window.structure.isVisible())
        # grab() runs paintEvent, so a view that holds the atoms and draws
        # nothing is a failure here rather than a green test.
        self.assertGreater(ink(canvas.grab().toImage()), 0)

    def test_a_paste_fills_the_table_and_the_view(self):
        from PySide6.QtWidgets import QDialog
        from orca_workbench.dialogs import PasteGeometryDialog

        problems: list[str] = []
        self.window.show_problem = problems.append
        with open(WATER_XYZ, encoding="utf-8") as handle:
            text = handle.read()
        with mock.patch.object(PasteGeometryDialog, "exec",
                               return_value=QDialog.Accepted), \
                mock.patch.object(PasteGeometryDialog, "geometry_text",
                                  return_value=text):
            self.menu_action("Paste geometry").trigger()
        self.app.processEvents()
        self.assertEqual(problems, [])
        self.assert_shown_everywhere("pasted geometry")

    def test_a_new_geometry_is_framed_whatever_the_last_view_was(self):
        """He should never have to press Reset to find a molecule that loaded."""
        self.load_water()
        canvas = self.window.structure.canvas
        canvas.camera.zoom = 0.35
        canvas.camera.pan_x = 40.0
        canvas.camera.pan_y = -25.0
        canvas.camera.yaw = 0.4
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(target, "")):
            self.menu_action("Open…").trigger()
        self.app.processEvents()
        self.assertEqual(canvas.camera.zoom, 1.0)
        self.assertEqual(canvas.camera.pan_x, 0.0)
        self.assertEqual(canvas.camera.pan_y, 0.0)
        # The angle is the part he set on purpose, so it is kept.
        self.assertAlmostEqual(canvas.camera.yaw, 0.4)

    def test_switching_between_the_run_and_loaded_geometry_keeps_the_zoom(self):
        self.load_water()
        pane = self.window.structure
        pane.set_run_geometry(list(WATER), "a run")
        pane.canvas.camera.zoom = 1.6
        pane.show_loaded()
        self.assertEqual(pane.canvas.camera.zoom, 1.6)
        pane.show_run()
        self.assertEqual(pane.canvas.camera.zoom, 1.6)

    def test_the_pane_starts_on_the_structure_page(self):
        self.assertIs(self.window.view_tabs.currentWidget(), self.window.structure)
        self.assertFalse(self.window.avogadro_bridge.is_connected())

    def park_on_avogadro(self) -> None:
        """What he was looking at: the Avogadro page, in front of the structure.

        Its heading read "3D view - Avogadro 2" and its body "No picture yet",
        so an empty Avogadro page was indistinguishable from a broken 3D view.
        """
        self.window.view_tabs.setCurrentWidget(self.window.avogadro)
        self.app.processEvents()
        self.assertIs(self.window.view_tabs.currentWidget(), self.window.avogadro)

    def test_a_load_brings_the_structure_page_in_front_of_avogadro(self):
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        self.park_on_avogadro()
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(target, "")):
            self.menu_action("Open…").trigger()
        self.app.processEvents()
        self.assertIs(self.window.view_tabs.currentWidget(),
                      self.window.structure)
        self.assertEqual(len(self.window.structure.canvas.atoms), 3)

    def test_a_paste_brings_the_structure_page_in_front_of_avogadro(self):
        from PySide6.QtWidgets import QDialog
        from orca_workbench.dialogs import PasteGeometryDialog

        with open(WATER_XYZ, encoding="utf-8") as handle:
            text = handle.read()
        self.park_on_avogadro()
        with mock.patch.object(PasteGeometryDialog, "exec",
                               return_value=QDialog.Accepted), \
                mock.patch.object(PasteGeometryDialog, "geometry_text",
                                  return_value=text):
            self.menu_action("Paste geometry").trigger()
        self.app.processEvents()
        self.assertIs(self.window.view_tabs.currentWidget(),
                      self.window.structure)
        self.assertEqual(len(self.window.structure.canvas.atoms), 3)

    def test_an_avogadro_picture_keeps_its_page(self):
        picture = os.path.join(self.folder, "avogadro.png")
        image = QImage(40, 30, QImage.Format.Format_ARGB32)
        image.fill(QColor("#204060"))
        self.assertTrue(image.save(picture, "PNG"))
        self.assertTrue(self.window.avogadro.set_picture(picture))
        self.park_on_avogadro()
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(target, "")):
            self.menu_action("Open…").trigger()
        self.app.processEvents()
        self.assertIs(self.window.view_tabs.currentWidget(), self.window.avogadro)

    def test_the_avogadro_page_says_it_is_a_separate_program(self):
        pane = self.window.avogadro
        self.assertNotIn("3D view", pane.title())
        self.assertIn("separate program", pane.title())
        self.assertIn("3D structure", pane.status.text())

    def test_file_open_fills_the_table_and_the_view(self):
        target = os.path.join(self.folder, "water.xyz")
        shutil.copy(WATER_XYZ, target)
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=(target, "")):
            self.menu_action("Open…").trigger()
        self.app.processEvents()
        self.assert_shown_everywhere("water.xyz")

    def test_a_molfile_keeps_its_bond_orders(self):
        target = os.path.join(self.folder, "caffeine.sdf")
        shutil.copy(CAFFEINE_SDF, target)
        self.assertTrue(self.window.load_mol_file(target))
        canvas = self.window.structure.canvas
        self.assertEqual(canvas.bond_source, "file")
        self.assertEqual(canvas.bond_count(), 25)
        self.assertTrue(any(order == 2 for _, _, order in canvas.bonds))

    # The stub ORCA is a .py with a shebang; QProcess cannot run one on
    # Windows. The Linux run of the suite covers this one.
    @unittest.skipIf(os.name == "nt", "the stub ORCA needs a POSIX shebang")
    def test_a_finished_run_shows_the_geometry_orca_reported(self):
        self.load_water()
        self.settings.set_orca_path(make_stub_executable())
        self.assertTrue(self.run_and_wait())
        self.assertEqual(self.window.structure.showing, "run")
        self.assertEqual(self.window.structure.atom_count(), 3)
        self.assertIn("Final geometry", self.window.structure.status_text())

    def test_a_new_job_empties_the_view(self):
        self.load_water()
        self.window._clear_for_new()
        self.assertEqual(self.window.structure.atom_count(), 0)
        self.assertIn("No geometry loaded", self.window.structure.status_text())


if __name__ == "__main__":
    unittest.main()
