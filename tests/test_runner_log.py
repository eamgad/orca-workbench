"""One log file per run, whoever writes it.

ORCA writes an output file of its own, named after its input, and the input now
carries the charge, so that file can be the same path the window keeps. Two
writers on one path garble the file, so the window captures the stream beside it
and adopts one of the two at the end. Both cases are checked here with a stand-in
executable: one that only prints, and one that also writes its own .out.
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

from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402

from orca_workbench.runner import OrcaRunner  # noqa: E402

PRINTS_ONLY = """#!/bin/sh
echo "printed to stdout only"
echo "MULLIKEN ATOMIC CHARGES"
"""

PRINTS_AND_WRITES = """#!/bin/sh
echo "printed to stdout"
out="${1%.inp}.out"
echo "ORCA wrote this file itself" > "$out"
echo "MULLIKEN ATOMIC CHARGES" >> "$out"
"""


class RunnerLogTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        # A QApplication, not a QCoreApplication: other modules build the
        # window in the same process and reuse whatever instance exists.
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def script(self, body: str, name: str = "fake_orca.sh") -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path

    def run_to_completion(self, executable: str, input_name: str = "job_sp.inp"):
        input_path = os.path.join(self.folder, input_name)
        with open(input_path, "w", encoding="utf-8") as handle:
            handle.write("!HF def2-SVP\n* xyz 0 1\nO 0 0 0\n*\n")
        log_path = os.path.join(self.folder, "job_sp.out")
        runner = OrcaRunner()
        finished = {"result": None}
        loop = QEventLoop()

        def done(result):
            finished["result"] = result
            loop.quit()

        runner.finished.connect(done)
        runner.failed_to_start.connect(lambda message: loop.quit())
        self.assertTrue(runner.start(executable, input_path, self.folder, log_path))
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        return log_path, finished["result"]

    def test_a_program_that_only_prints_keeps_the_captured_stream(self):
        log_path, result = self.run_to_completion(self.script(PRINTS_ONLY))
        self.assertIsNotNone(result)
        with open(log_path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("printed to stdout only", text)
        self.assertFalse(os.path.exists(log_path + ".stream"))

    def test_a_program_that_writes_its_own_output_keeps_that_file(self):
        log_path, result = self.run_to_completion(self.script(PRINTS_AND_WRITES))
        self.assertIsNotNone(result)
        with open(log_path, encoding="utf-8") as handle:
            text = handle.read()
        # The file the program wrote is the run; the captured copy is dropped,
        # so the log is never two streams written over one another.
        self.assertIn("ORCA wrote this file itself", text)
        self.assertNotIn("printed to stdout", text)
        self.assertFalse(os.path.exists(log_path + ".stream"))


if __name__ == "__main__":
    unittest.main()
