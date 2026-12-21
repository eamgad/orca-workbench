"""Talking to Avogadro 2 over its local JSON-RPC socket.

Avogadro 2 listens on a local socket named ``avogadro`` by default (or the name
given with ``--rpc-name``). On Linux, macOS and BSD that is a Unix domain socket
in the system temporary directory; on Windows it is the named pipe
``\\\\.\\pipe\\<name>``. Each packet is a 4-byte big-endian length followed by
that many bytes of UTF-8 JSON, in both directions.

This module speaks that protocol directly, with the standard library only, so
the application does not need the ``avogadro`` PyPI package. The protocol is
documented at https://avogadro.cc/develop/rpc.html (Avogadro 2.1).

No Qt here, so it can be tested on its own.
"""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import tempfile
import threading

DEFAULT_SOCKET_NAME = "avogadro"

# Error codes Avogadro uses, from the RPC documentation.
METHOD_NOT_FOUND = -32601
REQUEST_FAILED = -1
COMMAND_FAILED = -2
PLUGIN_BUSY = -3


class AvogadroError(Exception):
    """Something went wrong talking to Avogadro."""


class NotRunning(AvogadroError):
    """Nothing is listening on that socket name."""


class NoAnswer(AvogadroError):
    """The socket exists but Avogadro did not answer in time."""


class RpcError(AvogadroError):
    """Avogadro answered with an error."""

    def __init__(self, code: int, message: str, method: str, data=None) -> None:
        super().__init__(f"{method}: {message} (code {code})")
        self.code = code
        self.message = message
        self.method = method
        self.data = data

    @property
    def method_missing(self) -> bool:
        return self.code == METHOD_NOT_FOUND


def socket_path(name: str, directory: str | None = None) -> str:
    """Where Avogadro listens for a given socket name."""
    if sys.platform.startswith("win"):
        return "\\\\.\\pipe\\" + name
    base = directory or tempfile.gettempdir()
    return os.path.join(base, name)


class _UnixTransport:
    """A Unix domain socket."""

    def __init__(self, path: str, timeout: float) -> None:
        self.path = path
        self.timeout = timeout
        self._sock: socket.socket | None = None

    def open(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.path)
        except (FileNotFoundError, ConnectionRefusedError, NotADirectoryError) as error:
            sock.close()
            raise NotRunning(f"Nothing is listening at {self.path}") from error
        except socket.timeout as error:
            sock.close()
            raise NoAnswer(f"{self.path} did not accept a connection") from error
        self._sock = sock

    def send(self, data: bytes) -> None:
        assert self._sock is not None
        try:
            self._sock.sendall(data)
        except socket.timeout as error:
            raise NoAnswer("Avogadro did not accept the request in time") from error
        except OSError as error:
            raise AvogadroError(f"The connection to Avogadro failed: {error}") from error

    def recv_exact(self, count: int) -> bytes:
        assert self._sock is not None
        chunks = []
        remaining = count
        while remaining > 0:
            try:
                chunk = self._sock.recv(remaining)
            except socket.timeout as error:
                raise NoAnswer("Avogadro did not answer in time") from error
            except OSError as error:
                raise AvogadroError(f"The connection to Avogadro failed: {error}") from error
            if not chunk:
                raise AvogadroError("Avogadro closed the connection without answering")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None


class _PipeTransport:
    """A Windows named pipe, read and written as a plain file object.

    A blocked read cannot be given a deadline, so a watchdog closes the handle
    when the time runs out; the blocked call then fails and is reported as a
    timeout.
    """

    def __init__(self, path: str, timeout: float) -> None:
        self.path = path
        self.timeout = timeout
        self._handle = None

    def open(self) -> None:
        try:
            self._handle = open(self.path, "r+b", buffering=0)
        except FileNotFoundError as error:
            raise NotRunning(f"Nothing is listening at {self.path}") from error
        except OSError as error:
            raise NotRunning(f"{self.path} could not be opened: {error}") from error

    def _guard(self, function):
        result: dict = {}

        def run() -> None:
            try:
                result["value"] = function()
            except BaseException as error:  # noqa: BLE001 - re-raised below
                result["error"] = error

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(self.timeout)
        if worker.is_alive():
            self.close()
            raise NoAnswer("Avogadro did not answer in time")
        if "error" in result:
            error = result["error"]
            if isinstance(error, AvogadroError):
                raise error
            raise AvogadroError(f"The connection to Avogadro failed: {error}")
        return result.get("value")

    def send(self, data: bytes) -> None:
        assert self._handle is not None
        self._guard(lambda: self._handle.write(data))

    def recv_exact(self, count: int) -> bytes:
        def read() -> bytes:
            chunks = []
            remaining = count
            while remaining > 0:
                chunk = self._handle.read(remaining)
                if not chunk:
                    raise AvogadroError("Avogadro closed the connection without answering")
                chunks.append(chunk)
                remaining -= len(chunk)
            return b"".join(chunks)

        return self._guard(read)

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.close()
            except OSError:
                pass
            finally:
                self._handle = None


class AvogadroClient:
    """One JSON-RPC call at a time against a running Avogadro."""

    def __init__(
        self,
        name: str = DEFAULT_SOCKET_NAME,
        directory: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.name = name
        self.directory = directory
        self.timeout = timeout
        self.path = socket_path(name, directory)
        self._next_id = 0

    # -- one request ---------------------------------------------------
    def call(self, method: str, params: dict | None = None, timeout: float | None = None):
        """Send one request and return its result, or raise."""
        self._next_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": method,
            "params": params or {},
        }
        payload = json.dumps(request).encode("utf-8")
        packet = struct.pack(">I", len(payload)) + payload

        transport = (
            _PipeTransport(self.path, timeout or self.timeout)
            if sys.platform.startswith("win")
            else _UnixTransport(self.path, timeout or self.timeout)
        )
        transport.open()
        try:
            transport.send(packet)
            header = transport.recv_exact(4)
            (length,) = struct.unpack(">I", header)
            if length > 64 * 1024 * 1024:
                raise AvogadroError(
                    f"Avogadro announced a {length}-byte reply, which is not plausible"
                )
            body = transport.recv_exact(length)
        finally:
            transport.close()

        try:
            reply = json.loads(body.decode("utf-8", errors="replace"))
        except ValueError as error:
            raise AvogadroError(f"Avogadro's reply was not JSON: {error}") from error

        error = reply.get("error")
        if error:
            raise RpcError(
                int(error.get("code", 0)),
                str(error.get("message", "")),
                method,
                error.get("data"),
            )
        if "result" not in reply:
            raise AvogadroError(f"Avogadro's reply to {method} held no result")
        return reply["result"]

    # -- helpers -------------------------------------------------------
    def version(self) -> dict:
        return self.call("version")

    def ping(self) -> bool:
        return self.call("internalPing") == "pong"

    def molecule_info(self) -> dict:
        return self.call("moleculeInfo")

    def load_molecule(self, content: str, fmt: str = "xyz") -> bool:
        return self.call("loadMolecule", {"content": content, "format": fmt}) is True

    def get_molecule(self, fmt: str = "xyz") -> str:
        result = self.call("getMolecule", {"format": fmt})
        if not isinstance(result, dict) or "content" not in result:
            raise AvogadroError("Avogadro returned no molecule content")
        return str(result["content"])

    def render_image(self, path: str, width: int | None = None,
                     height: int | None = None) -> dict:
        """Render the view to a PNG.

        With no width or height the picture comes at the view's own resolution,
        which is the only way to avoid the padded bars Avogadro adds when the
        requested shape differs from its window.
        """
        params: dict = {"fileName": path}
        if width and height:
            params["width"] = int(width)
            params["height"] = int(height)
        return self.call("renderImage", params, timeout=max(self.timeout, 60.0))

    def open_file(self, path: str) -> bool:
        """Open a file by name, letting Avogadro pick the reader from it."""
        return self.call(
            "openFile", {"fileName": path}, timeout=max(self.timeout, 60.0)
        ) is True

    def render_cube(self, index: int = 1, isovalue: float = 0.03,
                    resolution: float | None = None) -> dict:
        """Draw an isosurface of a cube already loaded, counting from 1.

        From the Avogadro 2.1 RPC reference: renderCube takes index, isovalue
        and resolution, and is the command for "a cube already in the file".
        """
        params: dict = {"index": int(index), "isovalue": float(isovalue)}
        if resolution:
            params["resolution"] = float(resolution)
        return self.run_command("renderCube", **params)

    def run_command(self, name: str, timeout: float | None = None, **params) -> dict:
        """A plugin command, waited for, so its data comes back."""
        params["wait"] = True
        return self.call(name, params, timeout=timeout or max(self.timeout, 120.0))
