"""Running ORCA as a child process and streaming its output.

QProcess does the waiting, so the window keeps responding while a job runs.
Everything ORCA prints goes into the log pane as it arrives and into an .out
file next to the input, so a finished run can be read again later.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass

from PySide6.QtCore import (
    QCoreApplication,
    QElapsedTimer,
    QObject,
    QProcess,
    QTimer,
    Signal,
)


@dataclass
class RunResult:
    """What came back from the child process."""

    executable: str
    input_path: str
    exit_code: int | None
    exit_status: str
    stopped_by_user: bool
    elapsed_seconds: float
    output_text: str
    log_path: str | None

    def describe_end(self) -> str:
        """How the process ended, in words that do not contradict each other.

        "NormalExit" is Qt's name for a process that ended on its own rather
        than being killed; it says nothing about success. Printed next to a
        negative code - ORCA's -3, which Windows holds as 0xFFFFFFFD - it read
        as "a normal exit with a bad code", which sends the reader looking in
        the wrong place.
        """
        if self.stopped_by_user:
            return "Stopped by you."
        if self.exit_code is None:
            return f"The process ended ({self.exit_status})."
        code = int(self.exit_code)
        unsigned = code & 0xFFFFFFFF
        if self.exit_status == "normal exit":
            how = "It ended by itself; this is ORCA's own exit status, not a crash."
        else:
            how = "It was killed rather than ending on its own."
        return f"ORCA ended with exit code {code} (0x{unsigned:08X}). {how}"


# How long a new job waits for the last one's processes to leave, in seconds.
TREE_WAIT_SECONDS = 8.0


def _descendants(pid: int) -> list[int]:
    """Every process this one started, depth first, on POSIX."""
    try:
        done = subprocess.run(
            ["ps", "-o", "pid=", "--ppid", str(pid)],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    children = [int(value) for value in (done.stdout or "").split()
                if value.strip().isdigit()]
    found: list[int] = []
    for child in children:
        found.extend(_descendants(child))
        found.append(child)
    return found


def kill_process_tree(pid: int) -> list[int]:
    """Kill this process and everything it started; return the pids it hit.

    ORCA's launcher starts mpiexec, and mpiexec starts one ORCA rank per
    process asked for. QProcess.terminate() and kill() reach the launcher only:
    the ranks keep the run folder's .gbw and scratch files open, and the next
    job then aborts in Startup with "error termination in Startup", which looks
    like the chemistry and is not. taskkill /T takes the whole tree on Windows;
    on POSIX the descendants are found and signalled.
    """
    if not pid:
        return []
    if sys.platform == "win32":
        try:
            done = subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                capture_output=True, text=True, timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        # taskkill names every process it ended, children included.
        return [int(value) for value in re.findall(r"PID (\d+)", done.stdout or "")]
    pids = _descendants(pid)
    pids.append(pid)
    for target in pids:
        try:
            os.kill(target, signal.SIGKILL)
        except OSError:
            pass
    return pids


def pids_alive(pids) -> list[int]:
    """Which of these processes are still running."""
    alive: list[int] = []
    for pid in pids or ():
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            continue
        if pid <= 0:
            continue
        if sys.platform == "win32":
            try:
                done = subprocess.run(
                    ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                    capture_output=True, text=True, timeout=10,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            text = (done.stdout or "").lower()
            if str(pid) in text and "no tasks" not in text:
                alive.append(pid)
        else:
            # A process that has ended but has not been reaped yet is still
            # there to kill(0), and it is gone as far as a job is concerned.
            try:
                with open(f"/proc/{pid}/stat", encoding="utf-8") as handle:
                    fields = handle.read().split()
            except OSError:
                continue
            if len(fields) > 2 and fields[2] in ("Z", "X"):
                continue
            alive.append(pid)
    return alive


class OrcaRunner(QObject):
    """One ORCA job at a time."""

    started = Signal(str)
    output_received = Signal(str)
    finished = Signal(object)  # RunResult
    failed_to_start = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._chunks: list[str] = []
        self._log_handle = None
        self._log_path: str | None = None
        self._stop_requested = False
        self._elapsed = QElapsedTimer()
        self._executable = ""
        self._input_path = ""
        # The processes the last stop asked to end: the launcher and whatever it
        # started. A new job waits for these rather than running beside them.
        self._killed_pids: list[int] = []

    # -- state ---------------------------------------------------------
    def is_running(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.NotRunning

    def output_text(self) -> str:
        return "".join(self._chunks)

    def log_path(self) -> str | None:
        return self._log_path

    # -- control -------------------------------------------------------
    def start(self, executable: str, input_path: str, workdir: str, log_path: str) -> bool:
        if self.is_running():
            return False
        self._wait_for_the_last_tree()

        if not executable:
            self.failed_to_start.emit(
                "No ORCA executable is set, so there is nothing to run. "
                "Set the path to orca.exe in Settings > ORCA executable."
            )
            return False
        if not os.path.isfile(executable):
            self.failed_to_start.emit(
                f"ORCA was not found at {executable} (that file does not exist)."
            )
            return False
        if not os.access(executable, os.X_OK):
            self.failed_to_start.emit(
                f"ORCA was found at {executable}, but it is not executable "
                "(the file is there and cannot be run)."
            )
            return False

        self._chunks = []
        self._stop_requested = False
        self._executable = executable
        self._input_path = input_path
        self._log_path = log_path
        # ORCA writes an output file of its own, named after its input, and the
        # input now carries the charge, so that file has the same name as the
        # log this window keeps. Two writers on one path is how a log comes out
        # garbled, so the captured stream goes beside it and is adopted at the
        # end: ORCA's own file wins when it wrote one, ours when it did not.
        self._stream_path = log_path + ".stream"
        try:
            os.makedirs(workdir, exist_ok=True)
            self._log_handle = open(self._stream_path, "w", encoding="utf-8",
                                    errors="replace")
        except OSError as error:
            self._log_handle = None
            self._stream_path = None
            self._log_path = None
            self.failed_to_start.emit(f"The log file could not be opened: {error}")
            return False

        process = QProcess(self)
        process.setProgram(executable)
        process.setArguments([input_path])
        process.setWorkingDirectory(workdir)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_available)
        process.errorOccurred.connect(self._on_error)
        process.finished.connect(self._on_finished)
        self._process = process

        self._elapsed.start()
        self.started.emit(f"{executable} {input_path}")
        process.start()
        return True

    def stop(self) -> None:
        if not self.is_running():
            return
        self._stop_requested = True
        assert self._process is not None
        self._process.terminate()
        QTimer.singleShot(3000, self._kill_if_running)

    def _kill_if_running(self) -> None:
        """End the launcher and every process it started.

        A stopped job used to leave ORCA's ranks running: the window said it was
        finished, the next job started beside them, and that one aborted in
        Startup. The tree goes, and the pids are remembered so the next start
        can wait for them to be gone.
        """
        if self._process is None:
            return
        pid = int(self._process.processId() or 0)
        if pid:
            self._killed_pids = kill_process_tree(pid) or self._killed_pids
        if self.is_running():
            self._process.kill()

    def leftover_pids(self) -> list[int]:
        """The last stopped run's processes that are still running."""
        self._killed_pids = pids_alive(self._killed_pids)
        return list(self._killed_pids)

    def _wait_for_the_last_tree(self) -> None:
        """Give the previous job's processes a moment to leave before starting.

        The window keeps answering while this waits, and a wait that runs out is
        reported rather than ignored: starting a job beside the last one's ranks
        is what makes the new job abort in Startup.
        """
        if not self._killed_pids:
            return
        deadline = time.monotonic() + TREE_WAIT_SECONDS
        while pids_alive(self._killed_pids) and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(0.1)
        still = pids_alive(self._killed_pids)
        if still:
            self.output_received.emit(
                "--- the previous run's ORCA processes are still running "
                f"(pids {', '.join(str(pid) for pid in still)}); the new job "
                "starts anyway and may abort in Startup.\n"
            )
        else:
            self._killed_pids = []

    # -- signals -------------------------------------------------------
    def _read_available(self) -> None:
        if self._process is None:
            return
        data = bytes(self._process.readAllStandardOutput())
        if not data:
            return
        text = data.decode("utf-8", errors="replace")
        self._chunks.append(text)
        if self._log_handle is not None:
            self._log_handle.write(text)
            self._log_handle.flush()
        self.output_received.emit(text)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.FailedToStart:
            if self._log_handle is not None:
                self._log_handle.close()
                self._log_handle = None
            stream = getattr(self, "_stream_path", None)
            if stream and os.path.exists(stream):
                try:
                    os.remove(stream)
                except OSError:
                    pass
                self._stream_path = None
            self._process = None
            self.failed_to_start.emit(
                f"ORCA could not be started from {self._executable}. "
                "The file is there but the system refused to run it."
            )

    def _adopt_log(self) -> None:
        """Keep one file: ORCA's own output if it wrote one, else the stream."""
        stream = getattr(self, "_stream_path", None)
        if not stream or not os.path.exists(stream):
            return
        try:
            if (self._log_path and os.path.exists(self._log_path)
                    and os.path.getsize(self._log_path) > 0):
                # ORCA wrote the output itself: that file is the run, and the
                # captured copy is only a duplicate of it.
                os.remove(stream)
            else:
                os.replace(stream, self._log_path)
        except OSError:
            pass
        self._stream_path = None

    def _on_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._read_available()
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None
        self._adopt_log()
        status_text = "normal exit" if exit_status == QProcess.NormalExit else "crashed"
        result = RunResult(
            executable=self._executable,
            input_path=self._input_path,
            exit_code=exit_code,
            exit_status=status_text,
            stopped_by_user=self._stop_requested,
            elapsed_seconds=self._elapsed.elapsed() / 1000.0,
            output_text=self.output_text(),
            log_path=self._log_path,
        )
        self._process = None
        self.finished.emit(result)
