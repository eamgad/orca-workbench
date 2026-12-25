"""Stopping a job ends its whole process tree, and the next job waits for it.

ORCA's launcher starts mpiexec, and mpiexec starts one ORCA rank per process.
QProcess reaches the launcher only, so a stopped job used to leave the ranks
running: the window said it had finished, the next job started beside them, and
that one aborted in Startup with "error termination in Startup", which reads as
the chemistry and is not.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import runner  # noqa: E402

SPAWNER = (
    "import subprocess, sys, time\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
    "print(child.pid, flush=True)\n"
    "time.sleep(120)\n"
)


def start_a_tree():
    """A process with a child of its own, both still running."""
    parent = subprocess.Popen([sys.executable, "-c", SPAWNER],
                              stdout=subprocess.PIPE, text=True)
    line = parent.stdout.readline().strip()
    child = int(line) if line.isdigit() else 0
    return parent, child


class TreeTests(unittest.TestCase):
    def test_the_whole_tree_dies_and_not_only_the_parent(self):
        parent, child = start_a_tree()
        self.assertTrue(child)
        try:
            self.assertEqual(runner.pids_alive([parent.pid, child]),
                             [parent.pid, child])
            killed = runner.kill_process_tree(parent.pid)
            deadline = time.time() + 10
            while time.time() < deadline and runner.pids_alive([parent.pid, child]):
                time.sleep(0.1)
            self.assertEqual(runner.pids_alive([parent.pid, child]), [])
            self.assertIn(parent.pid, killed)
        finally:
            try:
                parent.kill()
            except OSError:
                pass

    def test_a_process_that_is_gone_is_not_reported_alive(self):
        done = subprocess.Popen([sys.executable, "-c", "pass"])
        done.wait()
        self.assertEqual(runner.pids_alive([done.pid]), [])

    def test_an_empty_list_is_not_a_process(self):
        self.assertEqual(runner.pids_alive([]), [])
        self.assertEqual(runner.pids_alive([0, None]), [])


class WaitTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._ceiling = runner.TREE_WAIT_SECONDS
        runner.TREE_WAIT_SECONDS = 0.5
        self.addCleanup(setattr, runner, "TREE_WAIT_SECONDS", self._ceiling)
        self.orc = runner.OrcaRunner()
        self.lines: list[str] = []
        self.orc.output_received.connect(self.lines.append)

    def test_the_next_job_waits_for_the_last_tree_to_leave(self):
        parent, child = start_a_tree()
        try:
            self.orc._killed_pids = [parent.pid, child]
            started = time.monotonic()
            self.orc._wait_for_the_last_tree()
            self.assertLess(time.monotonic() - started, 5.0)
            # It waited, could not end them, and said so rather than starting
            # a job beside them in silence.
            self.assertTrue(self.lines)
            self.assertIn("still running", self.lines[0])
            self.assertIn(str(child), self.lines[0])
        finally:
            runner.kill_process_tree(parent.pid)

    def test_a_tree_that_is_already_gone_is_forgotten(self):
        self.orc._killed_pids = [999999]
        self.orc._wait_for_the_last_tree()
        self.assertEqual(self.orc._killed_pids, [])
        self.assertEqual(self.lines, [])

    def test_no_previous_run_means_no_wait(self):
        started = time.monotonic()
        self.orc._wait_for_the_last_tree()
        self.assertLess(time.monotonic() - started, 0.5)


if __name__ == "__main__":
    unittest.main()
