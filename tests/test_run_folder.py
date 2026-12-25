"""The run folder: the warning before a job, and the startup abort after it.

His job aborted in a Downloads folder and ran in a Desktop folder with the same
input and the same settings, and the window said only "exit code -3 (normal
exit)" and "nothing in the summary below is usable". These tests pin the three
things that came out of it: the exit-code sentence, the warning before a job in
a folder a sync client watches, and a startup abort that names the folder.
"""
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

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench import syncfolders  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.runner import RunResult  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STARTUP_ABORT = """ORCA finished by error termination in Startup
Calling Command: mpiexec -np 8 D:\\ORCA_7_0\\orca_startup_mpi.exe Bezene_sp.inp
[file orca_tools/qcmsg.cpp, line 424]:
  .... aborting the run
"""


def startup_result() -> RunResult:
    return RunResult(
        executable="orca.exe", input_path="Bezene_sp.inp", exit_code=-3,
        exit_status="normal exit", stopped_by_user=False, elapsed_seconds=2.0,
        output_text=STARTUP_ABORT, log_path=None,
    )


class FolderNameTests(unittest.TestCase):
    def test_a_synced_folder_is_named(self):
        for path, name in (
            ("C:/Users/eamga/OneDrive/Benzene", "OneDrive"),
            ("C:/Users/eamga/Dropbox/job", "Dropbox"),
            ("C:/Users/eamga/Google Drive/benzene", "Google Drive"),
            ("/home/eamga/iCloud Drive/job", "iCloud Drive"),
        ):
            self.assertEqual(syncfolders.synced_reason(path), name, path)

    def test_a_plain_folder_says_nothing(self):
        for path in ("C:/Users/eamga/Desktop/Benzene", "/tmp/job", ""):
            self.assertEqual(syncfolders.synced_reason(path), "", path)

    def test_the_warning_names_the_folder_and_the_last_one_that_worked(self):
        text = syncfolders.folder_warning(
            "C:/Users/eamga/OneDrive/Benzene", "C:/Users/eamga/Desktop/Benzene")
        self.assertIn("C:/Users/eamga/OneDrive/Benzene", text)
        self.assertIn("OneDrive", text)
        self.assertIn("Startup", text)
        self.assertIn("C:/Users/eamga/Desktop/Benzene", text)

    def test_a_plain_folder_has_no_warning(self):
        self.assertEqual(
            syncfolders.folder_warning("C:/Users/eamga/Desktop/Benzene", ""), "")


class ExitCodeTests(unittest.TestCase):
    def test_a_negative_code_is_not_called_a_normal_exit(self):
        text = startup_result().describe_end()
        self.assertIn("exit code -3", text)
        self.assertIn("0xFFFFFFFD", text)
        self.assertNotIn("normal exit", text)
        self.assertIn("not a crash", text)

    def test_a_stopped_run_says_so(self):
        result = startup_result()
        result.stopped_by_user = True
        self.assertEqual(result.describe_end(), "Stopped by you.")


class WriteCheckTests(unittest.TestCase):
    """The pre-flight: ask the operating system, not a list of names."""

    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.settings = Settings(
            QSettings(os.path.join(self.folder, "s.ini"), QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        try:
            os.chmod(self.folder, 0o700)
        except OSError:
            pass
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def test_a_folder_that_takes_a_file_says_nothing(self):
        self.assertEqual(self.window.check_run_folder(self.folder), "")
        # And it leaves nothing behind.
        self.assertEqual([name for name in os.listdir(self.folder)
                          if "write-test" in name], [])

    def test_a_folder_that_cannot_be_written_is_refused_with_the_reason(self):
        if os.name == "nt" or os.geteuid() == 0:
            self.skipTest("a chmod cannot make a folder unwritable here")
        locked = os.path.join(self.folder, "locked")
        os.makedirs(locked)
        os.chmod(locked, 0o500)
        message = self.window.check_run_folder(locked)
        self.assertIn("cannot be written to", message)
        self.assertIn(locked, message)
        self.assertIn("Startup", message)
        # What a student can do about it, in words he can act on.
        self.assertIn("Desktop", message)
        self.assertIn("local disk", message)
        self.assertIn("Permission denied", message)
        # It names what can refuse a write while looking like a folder.
        self.assertIn("junction", message)
        self.assertIn("network drive", message)
        # And it does not claim to know why before the system has said.
        self.assertLess(message.index("Permission denied"),
                        message.index("junction"))

    def test_a_run_in_an_unwritable_folder_never_starts(self):
        if os.name == "nt" or os.geteuid() == 0:
            self.skipTest("a chmod cannot make a folder unwritable here")
        locked = os.path.join(self.folder, "locked")
        os.makedirs(locked)
        os.chmod(locked, 0o500)
        self.window.folder = locked
        self.window.run_job()
        self.app.processEvents()
        self.assertFalse(self.window.runner.is_running())
        self.assertIn("cannot be written to", self.window.banner.text())
        self.assertIn(locked, self.window.banner.text())


class WindowTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(
            QSettings(os.path.join(self._tmp.name, "s.ini"), QSettings.IniFormat))
        self.window = MainWindow(self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self._tmp.cleanup()

    def test_a_job_in_a_synced_folder_warns_before_it_runs(self):
        self.window._last_good_folder = os.path.join(self._tmp.name, "Desktop")
        self.window.folder = os.path.join(self._tmp.name, "OneDrive", "Benzene")
        self.assertTrue(self.window.warn_about_run_folder())
        self.assertTrue(self.window.banner.isVisible())
        self.assertIn("OneDrive", self.window.banner.text())
        self.assertIn("Desktop", self.window.banner.text())

    def test_a_job_in_a_plain_folder_is_not_warned_about(self):
        self.window.folder = self._tmp.name
        self.assertFalse(self.window.warn_about_run_folder())
        self.assertFalse(self.window.banner.isVisible())

    def test_a_startup_abort_names_the_folder_and_says_what_to_check(self):
        self.window.folder = os.path.join(self._tmp.name, "OW-Tutorial-1")
        summary = orca_parser.summarize(STARTUP_ABORT)
        headline = self.window._failure_headline(startup_result(), summary)
        self.assertIn("before it read the molecule", headline)
        self.assertIn(self.window.folder, headline)
        self.assertIn("sync client", headline)
        self.assertIn("exit code -3", headline)
        self.assertNotIn("Nothing in the summary", headline)


if __name__ == "__main__":
    unittest.main()
