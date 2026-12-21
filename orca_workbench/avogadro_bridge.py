"""The link between the window and Avogadro 2.

Avogadro runs as its own process with its own socket name, so this window never
disturbs an Avogadro session the user already has open. Every call into
Avogadro happens on a worker thread: the window keeps responding while Avogadro
starts, while the geometry is pushed and while the picture is rendered.

Results and problems come back as Qt signals, so the window only ever updates
its widgets from its own thread.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time

from PySide6.QtCore import QObject, Signal

from .avogadro_rpc import (
    AvogadroClient,
    AvogadroError,
    NoAnswer,
    NotRunning,
    RpcError,
)
from .geometry import Atom, format_xyz, parse_geometry
from .settings import DEFAULT_AVOGADRO_SOCKET, Settings, find_avogadro, is_runnable

AVOGADRO_DOWNLOAD = "https://two.avogadro.cc/"


class AvogadroBridge(QObject):
    """Start, talk to, and read back from Avogadro 2."""

    state = Signal(str, str)      # status line text, tone: ok / idle / warn
    problem = Signal(str)         # a plain-language problem, shown in red
    sent = Signal(str)            # confirmation after a push
    pulled = Signal(object)       # list[Atom] taken back from Avogadro
    picture = Signal(str)         # path of the PNG Avogadro rendered
    cube_rendered = Signal(str, str)  # cube path, PNG path of its isosurface
    diag = Signal(str)            # one line about what the app did to Avogadro
    busy = Signal(bool)
    inserted = Signal(object, str, str)  # atoms, what came back, short name

    def __init__(self, settings: Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._busy = False
        self._protocol = 0
        self._version_text = ""
        self._picture_count = 0
        self._picture_width = 900
        self._picture_height = 560
        self._picture_dir = os.path.join(tempfile.gettempdir(), "orca-workbench")
        self._avogadro_log = os.path.join(self._picture_dir, "avogadro.log")
        self._watch: threading.Thread | None = None
        self.start_timeout = 45.0
        self.request_timeout = 10.0

    # ------------------------------------------------------------------
    # what the window asks for
    # ------------------------------------------------------------------
    def socket_name(self) -> str:
        return self._settings.avogadro_socket() or DEFAULT_AVOGADRO_SOCKET

    def is_connected(self) -> bool:
        return self._protocol > 0

    def is_busy(self) -> bool:
        return self._busy

    def start(self) -> None:
        self._run(self._op_start)

    def push(self, atoms: list[Atom], comment: str = "", width: int = 900,
             height: int = 560) -> None:
        self._picture_width, self._picture_height = width, height
        self._run(lambda: self._op_push(atoms, comment))

    def pull(self) -> None:
        self._run(self._op_pull)

    def refresh_picture(self, width: int = 900, height: int = 560) -> None:
        self._picture_width, self._picture_height = width, height
        self._run(self._op_picture)

    def render_cube(self, cube_path: str, isovalue: float, width: int = 520,
                    height: int = 420) -> None:
        """Load one cube file and draw its isosurface."""
        self._picture_width, self._picture_height = width, height
        self._run(lambda: self._op_cube(cube_path, isovalue))

    def stop_instance(self) -> None:
        """End the Avogadro this window started, if it is still running."""
        process = self._process
        self._process = None
        self._protocol = 0
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()

    # ------------------------------------------------------------------
    # threading
    # ------------------------------------------------------------------
    def _run(self, operation) -> None:
        if self._busy:
            self.problem.emit("Avogadro is still working on the last request.")
            return
        self._busy = True
        self.busy.emit(True)

        def runner() -> None:
            try:
                operation()
            except Exception as error:  # noqa: BLE001 - every failure is reported
                self.problem.emit(self._plain_error(error))
            finally:
                self._busy = False
                self.busy.emit(False)

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()

    def _client(self, timeout: float | None = None) -> AvogadroClient:
        return AvogadroClient(self.socket_name(), timeout=timeout or self.request_timeout)

    # ------------------------------------------------------------------
    # operations (worker thread)
    # ------------------------------------------------------------------
    def _op_start(self) -> None:
        client = self._ensure_connected()
        if client is not None:
            self.state.emit(self._connected_text(), "ok")

    def _op_push(self, atoms: list[Atom], comment: str) -> None:
        if not atoms:
            self.problem.emit("There is no geometry to send yet.")
            return
        client = self._ensure_connected()
        if client is None:
            return
        content = format_xyz(atoms, comment or "sent from ORCA Workbench")
        try:
            client.load_molecule(content, "xyz")
        except RpcError as error:
            self.problem.emit(self._explain(error, "send the geometry"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return

        # Frame the molecule the way Avogadro's own "reset view" does, so the
        # picture shows the structure and not a dot in the middle.
        try:
            client.run_command("unfocus")
        except AvogadroError:
            pass  # a build without that command still shows the geometry

        note = ""
        if self._protocol >= 2:
            try:
                info = client.molecule_info()
                count = info.get("atomCount")
                if count is not None and int(count) != len(atoms):
                    self.problem.emit(
                        f"Avogadro reports {count} atoms after loading, but "
                        f"{len(atoms)} were sent. Nothing was changed here."
                    )
                    return
            except AvogadroError:
                pass  # the load itself succeeded; the count check is a bonus
            note = self._render(client) or ""
        else:
            note = (
                "This copy is older than 2.1, so it cannot confirm the atom "
                "count or draw the geometry."
            )

        message = f"Sent {len(atoms)} atoms to Avogadro."
        if note:
            message = f"{message} {note}"
        self.state.emit(message, "warn" if note else "ok")
        self.sent.emit(f"Sent {len(atoms)} atoms to Avogadro.")

    def _op_pull(self) -> None:
        client = self._client(max(20.0, self.request_timeout))
        try:
            content = client.get_molecule("xyz")
        except NotRunning:
            self.problem.emit(
                "Avogadro is not running, so there is nothing to bring back. "
                "Press Open Avogadro to start it, or send the geometry first."
            )
            return
        except RpcError as error:
            self.problem.emit(self._explain(error, "read the geometry back"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return

        try:
            atoms = parse_geometry(content)
        except ValueError as error:
            self.problem.emit(
                f"Avogadro sent a geometry this window could not read: {error}"
            )
            return

        self.state.emit(f"Took {len(atoms)} atoms back from Avogadro.", "ok")
        self.pulled.emit(atoms)

    def insert_string(self, content: str, fmt: str, typed: str) -> None:
        """Let Avogadro turn a SMILES or InChI string into a molecule."""
        self._run(lambda: self._op_insert_string(content, fmt, typed))

    def _op_insert_string(self, content: str, fmt: str, typed: str) -> None:
        client = self._client(max(30.0, self.request_timeout))
        try:
            client.load_molecule(content, fmt)
        except NotRunning:
            self.problem.emit(
                "Avogadro is not running, so it cannot turn that into a molecule. "
                "Press Open Avogadro to start it."
            )
            return
        except RpcError as error:
            # Open Babel's own words, kept as they came: a reader that refuses
            # says why better than any summary of ours.
            self.problem.emit(
                f"Avogadro could not read that {fmt.upper()}. Its own words: "
                f"{error.message}"
            )
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return

        try:
            info = client.molecule_info()
            atoms = parse_geometry(client.get_molecule("xyz"))
        except (NotRunning, RpcError, AvogadroError) as error:
            self.problem.emit(
                f"Avogadro took the {fmt.upper()} but the molecule could not be read "
                f"back: {error}"
            )
            return

        formula = str(info.get("formula") or "a molecule").strip()
        self.inserted.emit(
            atoms,
            f"Avogadro read the {fmt.upper()} \"{typed}\" as {formula}, "
            f"{len(atoms)} atoms",
            f"{typed} (Avogadro, {formula})",
        )

    def _op_picture(self) -> None:
        client = self._client(max(20.0, self.request_timeout))
        try:
            client.version()
        except NotRunning:
            self.problem.emit(
                "Avogadro is not running, so there is no picture to take. "
                "Press Open Avogadro to start it."
            )
            return
        except RpcError as error:
            if error.method_missing:
                self.problem.emit(
                    "This Avogadro is older than 2.1 and cannot render a picture "
                    "of the view (the renderImage call arrived in 2.1)."
                )
                return
            self.problem.emit(self._explain(error, "render a picture"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return
        note = self._render(client)
        if note:
            self.state.emit(note, "warn")

    def _op_cube(self, cube_path: str, isovalue: float) -> None:
        client = self._ensure_connected()
        if client is None:
            return
        try:
            client.open_file(cube_path)
        except RpcError as error:
            self.problem.emit(self._explain(error, "open the cube file"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return
        try:
            client.render_cube(1, isovalue)
        except RpcError as error:
            if error.method_missing:
                self.problem.emit(
                    "This Avogadro has no renderCube command, so it cannot draw "
                    "an isosurface of a cube file. That command arrived in "
                    f"Avogadro 2.1; install 2.1 or newer from {AVOGADRO_DOWNLOAD}."
                )
                return
            self.problem.emit(self._explain(error, "draw the orbital"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return
        os.makedirs(self._picture_dir, exist_ok=True)
        self._picture_count += 1
        image = os.path.join(
            self._picture_dir, f"avogadro-orbital-{self._picture_count}.png"
        )
        try:
            client.render_image(image)
        except RpcError as error:
            if error.method_missing:
                self.problem.emit(
                    "It cannot render a picture of the view: that needs "
                    "Avogadro 2.1 or newer."
                )
                return
            self.problem.emit(self._explain(error, "render a picture"))
            return
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return
        if not os.path.isfile(image):
            self.problem.emit(
                f"Avogadro answered the picture request but no file appeared at {image}."
            )
            return
        self.picture.emit(image)
        self.cube_rendered.emit(cube_path, image)

    # ------------------------------------------------------------------
    # helpers (worker thread)
    # ------------------------------------------------------------------
    def _ensure_connected(self) -> AvogadroClient | None:
        client = self._client()
        try:
            version = client.version()
        except NotRunning:
            return self._launch_and_wait(client)
        except NoAnswer:
            self.problem.emit(
                f"Something is listening on the socket '{self.socket_name()}' but "
                f"Avogadro did not answer within {client.timeout:.0f} s. Its window "
                "may be blocked by a dialog, or it may still be starting; close it "
                "and try again."
            )
            return None
        except RpcError as error:
            if error.method_missing:
                self._protocol = 1
                self._version_text = "an Avogadro older than 2.1"
                self.state.emit(
                    "Connected to Avogadro, which is older than 2.1. Sending and "
                    "reading the geometry work; the atom count check and the "
                    "picture need 2.1.",
                    "warn",
                )
                return client
            self.problem.emit(self._explain(error, "talk to Avogadro"))
            return None
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return None
        self._read_version(version)
        return client

    def _read_version(self, version: dict) -> None:
        app = version.get("avogadroApp", "unknown")
        libs = version.get("avogadroLibs", "unknown")
        protocol = version.get("rpcProtocol", 0)
        self._version_text = f"Avogadro {app} (libraries {libs})"
        self._protocol = 2 if int(protocol or 0) >= 2 else 1
        if self._protocol < 2:
            self.state.emit(
                f"Connected to {self._version_text}, but its RPC protocol is "
                f"{protocol}, not 2. Sending works; the picture does not.",
                "warn",
            )

    def _connected_text(self) -> str:
        if self._protocol >= 2:
            return f"Connected to {self._version_text}."
        return f"Connected to {self._version_text} (older than 2.1)."

    def _launch_and_wait(self, client: AvogadroClient) -> AvogadroClient | None:
        executable, tried = self._resolve_executable()
        if executable is None:
            self.diag.emit(f"avogadro: not found; tried {tried}")
            self.problem.emit(self._missing_message(tried))
            return None

        command = [
            executable,
            "--rpc-name", self.socket_name(),
            "--disable-settings",
            "--skip-autosave",
        ]
        os.makedirs(self._picture_dir, exist_ok=True)
        # Avogadro's own output used to go to /dev/null, so a window that
        # flashed and closed left nothing behind. It goes to a file now, and
        # every line about the launch is reported for the per-press log.
        self.diag.emit(f"avogadro: starting {subprocess.list2cmdline(command)}")
        self.diag.emit(f"avogadro: working directory {self._picture_dir}")
        self.diag.emit(f"avogadro: its output goes to {self._avogadro_log}")
        try:
            handle = open(self._avogadro_log, "w", encoding="utf-8", errors="replace")
        except OSError:
            handle = subprocess.DEVNULL
        try:
            self._process = subprocess.Popen(
                command,
                cwd=self._picture_dir,
                stdin=subprocess.DEVNULL,
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
        except OSError as error:
            self.diag.emit(f"avogadro: could not be started: {error}")
            self.problem.emit(
                f"Avogadro could not be started from {executable}: {error}"
            )
            return None
        finally:
            if handle is not subprocess.DEVNULL:
                handle.close()

        self.state.emit(f"Starting {executable} …", "idle")
        deadline = time.monotonic() + self.start_timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                code = self._process.returncode
                self.diag.emit(f"avogadro: exited while starting, code {code}")
                self.problem.emit(
                    f"Avogadro started from {executable} and then exited while it "
                    f"was starting (exit code {code}), so there is no window to "
                    "talk to. "
                    + self._avogadro_tail()
                )
                return None
            try:
                version = client.version()
            except (NotRunning, NoAnswer):
                time.sleep(0.3)
                continue
            except RpcError as error:
                if error.method_missing:
                    self._protocol = 1
                    self._version_text = "an Avogadro older than 2.1"
                    self._watch_process(executable)
                    return client
                self.problem.emit(self._explain(error, "talk to Avogadro"))
                return None
            self._read_version(version)
            self._watch_process(executable)
            return client

        # Nothing answered under our name. An Avogadro older than 2.1 ignores
        # --rpc-name and listens under the default name instead.
        try:
            older = AvogadroClient(DEFAULT_AVOGADRO_SOCKET, timeout=3.0)
            older.ping()
        except AvogadroError:
            self.diag.emit("avogadro: nothing answered on our socket")
            self.problem.emit(
                f"Avogadro was started from {executable} but did not answer on "
                f"the socket '{self.socket_name()}' within "
                f"{int(self.start_timeout)} s. If its window is open, close it and "
                "try again; if it never opened, run it by hand once. "
                + self._avogadro_tail()
            )
            return None
        self.problem.emit(
            "An Avogadro is answering on the default socket but not on "
            f"'{self.socket_name()}'. That means it ignored --rpc-name, which "
            "only arrived in Avogadro 2.1: this copy is older. Install 2.1 or "
            f"newer from {AVOGADRO_DOWNLOAD}."
        )
        return None

    def _avogadro_tail(self, lines: int = 8) -> str:
        """The last lines Avogadro printed, for the message and the log."""
        try:
            with open(self._avogadro_log, encoding="utf-8", errors="replace") as handle:
                text = handle.read().strip()
        except OSError:
            return f"Its output file {self._avogadro_log} could not be read."
        if not text:
            return f"It printed nothing; its output file is {self._avogadro_log}."
        tail = "\n".join(text.splitlines()[-lines:])
        return f"It printed, ending with:\n{tail}\n(full output in {self._avogadro_log})"

    def _watch_process(self, executable: str) -> None:
        """Notice an Avogadro that dies after it answered, and say so."""
        process = self._process
        if process is None:
            return

        def watcher() -> None:
            while True:
                code = process.poll()
                if code is not None:
                    self.diag.emit(f"avogadro: exited after starting, code {code}")
                    self.problem.emit(
                        f"Avogadro ({executable}) exited with code {code}. A window "
                        "that flashes and closes is usually a graphics problem in "
                        "Avogadro itself. " + self._avogadro_tail()
                    )
                    return
                if self._process is not process:
                    return  # a newer launch took over
                time.sleep(1.0)

        self._watch = threading.Thread(target=watcher, daemon=True)
        self._watch.start()

    def _render(self, client: AvogadroClient) -> str | None:
        """Ask Avogadro for a picture. Returns a note to show, or None."""
        os.makedirs(self._picture_dir, exist_ok=True)
        self._picture_count += 1
        path = os.path.join(self._picture_dir, f"avogadro-view-{self._picture_count}.png")
        try:
            client.render_image(path)
        except RpcError as error:
            if error.method_missing:
                return (
                    "It cannot render a picture of the view: that needs "
                    "Avogadro 2.1 or newer."
                )
            self.problem.emit(self._explain(error, "render a picture"))
            return None
        except AvogadroError as error:
            self.problem.emit(self._plain_error(error))
            return None
        if not os.path.isfile(path):
            self.problem.emit(
                f"Avogadro answered the picture request but no file appeared at {path}."
            )
            return None
        self.picture.emit(path)
        return None

    def _resolve_executable(self) -> tuple[str | None, list[str]]:
        configured = self._settings.avogadro_path().strip()
        if configured:
            if is_runnable(configured):
                return configured, [configured]
            return None, [configured]
        return find_avogadro()

    def _missing_message(self, tried: list[str]) -> str:
        configured = self._settings.avogadro_path().strip()
        if configured:
            return (
                f"Avogadro was not found at {configured}. That file is not there, "
                "or it is there and cannot be run. Install Avogadro 2.1 or newer "
                f"from {AVOGADRO_DOWNLOAD}, or set the right path in "
                "Settings > Avogadro executable."
            )
        places = ", ".join([path for path in tried if path][:6]) or "PATH"
        return (
            "Avogadro 2 was not found. I looked at "
            f"{places}. Install Avogadro 2.1 or newer from {AVOGADRO_DOWNLOAD} "
            "(the Windows installer is Avogadro2-2.1.0-win64.exe), or set the path "
            "in Settings > Avogadro executable."
        )

    def _explain(self, error: RpcError, action: str) -> str:
        if error.method_missing:
            version = self._version_text or "an unknown version"
            return (
                f"This Avogadro does not offer the '{error.method}' call, so it "
                f"cannot {action}. That call needs Avogadro 2.1 or newer; the one "
                f"answering here is {version}."
            )
        return f"Avogadro refused to {action}: {error.message}"

    def _plain_error(self, error: Exception) -> str:
        if isinstance(error, NoAnswer):
            return (
                f"Avogadro did not answer in time ({error}). It may still be "
                "starting, or its window may be blocked by a dialog."
            )
        if isinstance(error, RpcError):
            return self._explain(error, "complete the request")
        return str(error)
