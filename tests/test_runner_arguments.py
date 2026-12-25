"""What ORCA is handed when the run folder has a space in its name.

ORCA's launcher builds its own mpiexec command line and does not quote what it
is given. His run died in Startup with

    mpiexec -np 8 D:\\ORCA_7_0\\orca_startup_mpi.exe C:\\Users\\...\\OW Tutorial-1\\...\\benzene_sp.inp

and the line reads as though the ranks were handed the folder up to the space.
The app never builds that line: ORCA's launcher prints it. These tests settle
what the app does hand over, by running a program that records exactly what it
received - a job that "finishes" is not evidence that it was given the right
file. A path with spaces has to arrive as one argument, unsplit.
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

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

from orca_workbench.runner import OrcaRunner  # noqa: E402

RECORDER = """#!/bin/sh
# Records exactly what it was handed, and what it can open from where it stands.
{
  echo "cwd=$PWD"
  number=0
  for argument in "$@"; do
    number=$((number + 1))
    echo "arg$number=$argument"
  done
  if [ -f "$1" ]; then
    echo "opened=yes"
    echo "first=$(head -n 1 "$1")"
  else
    echo "opened=no"
  fi
} > argv.txt
echo "recorded"
"""


@unittest.skipIf(os.name == "nt", "QProcess cannot run this stand-in on Windows")
class ArgumentTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self._tmp.name, "OW Tutorial-1",
                                   "2026-12-25_163454")
        os.makedirs(self.folder)
        self.program = os.path.join(self._tmp.name, "stand_in_orca")
        with open(self.program, "w", encoding="utf-8") as handle:
            handle.write(RECORDER)
        os.chmod(self.program, os.stat(self.program).st_mode | stat.S_IEXEC)

    def tearDown(self):
        self._tmp.cleanup()

    def run_once(self, input_name: str) -> dict:
        input_path = os.path.join(self.folder, input_name)
        with open(input_path, "w", encoding="utf-8") as handle:
            handle.write("! B3LYP def2-SVP\n\n* xyz 0 1\nH 0 0 0\n*\n")
        runner = OrcaRunner()
        loop = QEventLoop()
        runner.finished.connect(lambda _result: loop.quit())
        self.assertTrue(runner.start(self.program, input_path, self.folder,
                                     os.path.join(self.folder, "benzene_sp.out")))
        QTimer.singleShot(30000, loop.quit)
        loop.exec()
        recorded = {}
        with open(os.path.join(self.folder, "argv.txt"), encoding="utf-8") as handle:
            for line in handle:
                key, _, value = line.rstrip("\n").partition("=")
                recorded[key] = value
        return recorded

    def test_a_path_with_a_space_arrives_as_one_argument(self):
        recorded = self.run_once("benzene_sp.inp")
        self.assertEqual(recorded.get("arg1"),
                         os.path.join(self.folder, "benzene_sp.inp"))
        self.assertNotIn("arg2", recorded)
        self.assertEqual(recorded.get("opened"), "yes")
        self.assertEqual(recorded.get("cwd"), self.folder)

    def test_a_file_name_with_a_space_too_arrives_whole_and_opens(self):
        recorded = self.run_once("benzene sp.inp")
        self.assertEqual(recorded.get("arg1"),
                         os.path.join(self.folder, "benzene sp.inp"))
        self.assertNotIn("arg2", recorded)
        self.assertEqual(recorded.get("opened"), "yes")
        self.assertEqual(recorded.get("first"), "! B3LYP def2-SVP")

    def test_the_whole_path_survives_both_spaces(self):
        recorded = self.run_once("benzene sp.inp")
        self.assertIn("OW Tutorial-1", recorded.get("arg1", ""))
        self.assertTrue(recorded.get("arg1", "").endswith("benzene sp.inp"))


if __name__ == "__main__":
    unittest.main()
