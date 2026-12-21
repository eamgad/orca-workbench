"""Where the window opens, and what it remembers."""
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

from PySide6.QtCore import QPoint, QRect, QSettings, QSize  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import window_placement as wp  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

_app = QApplication.instance() or QApplication([])


class StartupGeometryTests(unittest.TestCase):
    def test_half_the_screen_centred(self):
        rect = wp.startup_geometry(QRect(0, 0, 2560, 1440))
        self.assertEqual((rect.width(), rect.height()), (1280, 720))
        self.assertLessEqual(abs(rect.center().x() - 1280), 1)
        self.assertLessEqual(abs(rect.center().y() - 720), 1)

    def test_half_a_laptop_screen_still_clears_the_minimum(self):
        rect = wp.startup_geometry(QRect(0, 0, 1920, 1040))
        self.assertEqual((rect.width(), rect.height()), (960, 640))

    def test_never_below_the_usable_minimum(self):
        rect = wp.startup_geometry(QRect(0, 0, 2560, 1440), fraction=0.1)
        self.assertEqual((rect.width(), rect.height()), (wp.MIN_WIDTH, wp.MIN_HEIGHT))

    def test_a_small_screen_is_the_ceiling(self):
        rect = wp.startup_geometry(QRect(0, 0, 800, 600))
        self.assertEqual((rect.width(), rect.height()), (800, 600))
        self.assertEqual(rect, QRect(0, 0, 800, 600))

    def test_saved_size_is_clamped_to_the_screen(self):
        rect = wp.startup_geometry(QRect(0, 0, 1366, 728), QSize(2400, 1500), QPoint(100, 100))
        self.assertEqual((rect.width(), rect.height()), (1366, 728))
        self.assertTrue(QRect(0, 0, 1366, 728).contains(rect))

    def test_saved_place_is_kept_when_it_fits(self):
        rect = wp.startup_geometry(QRect(0, 0, 1920, 1040), QSize(1200, 800), QPoint(100, 80))
        self.assertEqual((rect.x(), rect.y()), (100, 80))
        self.assertEqual((rect.width(), rect.height()), (1200, 800))

    def test_saved_place_off_the_screen_is_pulled_back(self):
        rect = wp.startup_geometry(QRect(0, 0, 1920, 1040), QSize(1200, 800), QPoint(5000, 5000))
        self.assertEqual((rect.x(), rect.y()), (720, 240))
        self.assertTrue(QRect(0, 0, 1920, 1040).contains(rect))

    def test_second_screen_keeps_it_on_that_screen(self):
        rect = wp.startup_geometry(QRect(1920, 0, 1920, 1040))
        self.assertGreaterEqual(rect.x(), 1920)
        self.assertLessEqual(rect.right(), 1920 + 1920 - 1)

    def test_a_taskbar_is_respected(self):
        # available area excludes the taskbar, so the window never covers it
        available = QRect(0, 0, 1920, 1000)
        rect = wp.startup_geometry(available)
        self.assertTrue(available.contains(rect))


class RememberingTests(unittest.TestCase):
    def test_size_and_place_survive_a_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.ini")
            settings = Settings(QSettings(path, QSettings.Format.IniFormat))
            self.assertIsNone(settings.window_size())
            self.assertIsNone(settings.window_position())
            settings.set_window_size(QSize(1234, 789))
            settings.set_window_position(QPoint(11, 22))
            settings.sync()
            again = Settings(QSettings(path, QSettings.Format.IniFormat))
            self.assertEqual(again.window_size(), QSize(1234, 789))
            self.assertEqual(again.window_position(), QPoint(11, 22))

    def test_a_zero_size_is_not_a_remembered_size(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.ini")
            settings = Settings(QSettings(path, QSettings.Format.IniFormat))
            settings.set_window_size(QSize(0, 0))
            self.assertIsNone(settings.window_size())

    def test_closing_the_window_stores_what_it_was_left_at(self):
        from orca_workbench.main_window import MainWindow

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.ini")
            settings = Settings(QSettings(path, QSettings.Format.IniFormat))
            window = MainWindow(settings)
            window.setGeometry(120, 90, 1100, 700)
            window.close()
            _app.processEvents()
            self.assertEqual(settings.window_size(), QSize(1100, 700))
            self.assertEqual(settings.window_position(), QPoint(120, 90))


class SelftestUntouchedTests(unittest.TestCase):
    def test_selftest_still_reports_its_own_window_and_ink(self):
        import contextlib
        import io

        from orca_workbench import app as app_module

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = app_module.selftest(["orca-workbench", "--selftest"])
        output = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("SELFTEST OK", output)
        self.assertIn("size=1400x900", output)
        self.assertIn("fontweight=700", output)
        self.assertNotIn("ir_plot=0px", output)
        self.assertNotIn("nmr_plot=0px", output)


if __name__ == "__main__":
    unittest.main()
