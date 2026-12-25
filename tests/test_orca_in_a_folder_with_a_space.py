"""Does a real ORCA start when the run folder's name has a space in it?

Four of his runs failed in a folder called "OW Tutorial-1" and every run in a
folder without a space worked. The app hands ORCA one intact argument - that is
tested in test_runner_arguments - so if the space is the cause, it is the space
inside ORCA: the window makes the run folder ORCA's working directory, and
ORCA's launcher rebuilds its own command line from there.

This test can only be answered where ORCA is installed. Where it is not, it
skips and says so in those words; it does not pass quietly. Set
ORCA_WORKBENCH_REQUIRE_ORCA=1 to turn that skip into a failure, for a machine
that is supposed to have ORCA.

The control runs first: the same input in a folder with no space. If the
control fails, ORCA is not working here at all and the space has told us
nothing.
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

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

from orca_workbench.runner import OrcaRunner  # noqa: E402
from orca_workbench.settings import find_orca  # noqa: E402

WATER = """! B3LYP def2-SVP

* xyz 0 1
O   0.000000   0.000000   0.000000
H   0.000000   0.000000   0.960000
H   0.900000   0.000000   0.000000
*
"""

CANNOT_BE_VERIFIED = (
    "cannot be verified on this machine: ORCA is not installed here, so a run "
    "in a folder whose name has a space in it can only be answered where ORCA "
    "runs. Set ORCA_WORKBENCH_ORCA to an orca executable, or run this on the "
    "machine that has one."
)


def orca_here() -> str | None:
    configured = os.environ.get("ORCA_WORKBENCH_ORCA", "").strip()
    if configured:
        return configured
    found, _tried = find_orca()
    return found


class FolderWithASpaceTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmp.cleanup()

    def run_a_water_job(self, folder: str):
        os.makedirs(folder, exist_ok=True)
        input_path = os.path.join(folder, "water_sp.inp")
        log_path = os.path.join(folder, "water_sp.out")
        with open(input_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(WATER)
        runner = OrcaRunner()
        loop = QEventLoop()
        finished = {}

        def done(result):
            finished["result"] = result
            loop.quit()

        runner.finished.connect(done)
        self.assertTrue(runner.start(orca_here(), input_path, folder, log_path))
        QTimer.singleShot(600000, loop.quit)
        loop.exec()
        result = finished.get("result")
        self.assertIsNotNone(result, "the job never finished")
        return result.exit_code, result.output_text, log_path

    def require_orca(self) -> str:
        executable = orca_here()
        if executable:
            return executable
        if os.environ.get("ORCA_WORKBENCH_REQUIRE_ORCA") == "1":
            self.fail(CANNOT_BE_VERIFIED)
        self.skipTest(CANNOT_BE_VERIFIED)
        raise AssertionError("unreachable")

    def test_the_control_run_in_a_folder_without_a_space_works(self):
        self.require_orca()
        folder = os.path.join(self._tmp.name, "Benzene", "2026-12-25_163454")
        code, output, _log = self.run_a_water_job(folder)
        self.assertEqual(code, 0, output[-2000:])
        self.assertIn("TERMINATED NORMALLY", output)

    def test_a_water_job_runs_in_a_folder_whose_name_has_a_space(self):
        self.require_orca()
        folder = os.path.join(self._tmp.name, "OW Tutorial-1",
                              "2026-12-25_163454")
        code, output, log_path = self.run_a_water_job(folder)
        self.assertEqual(code, 0, output[-2000:])
        self.assertIn("TERMINATED NORMALLY", output)
        self.assertTrue(os.path.exists(log_path))
