"""A stand-in for a running Avogadro 2, for the tests.

It listens on the same local socket and speaks the same JSON-RPC 2.0 framing
(4-byte big-endian length, then UTF-8 JSON), so the client and the window are
tested against the real wire protocol without needing Avogadro installed.

Modes, so each failure the window has to explain can be produced on demand:

    ok         a normal Avogadro 2.1
    old        version answers "method not found", like a pre-2.1 build
    no_render  everything works except renderImage (a build without it)
    no_get     everything works except getMolecule
    silent     accepts the connection and never answers
    garbage    answers with bytes that are not JSON
"""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from orca_workbench.avogadro_rpc import socket_path  # noqa: E402
from orca_workbench.geometry import parse_geometry  # noqa: E402

WATER = (
    "3\nwater\n"
    "O      0.0000000000    0.0000000000    0.1173000000\n"
    "H      0.0000000000    0.7572000000   -0.4692000000\n"
    "H      0.0000000000   -0.7572000000   -0.4692000000\n"
)

# What "Take back" returns: the same water with one hydrogen moved, so a test
# can tell the table was refilled from Avogadro and not from the file.
EDITED = (
    "3\nwater (edited in Avogadro)\n"
    "O      0.0000000000    0.0000000000    0.1173000000\n"
    "H      0.0000000000    0.9600000000   -0.4300000000\n"
    "H      0.0000000000   -0.7572000000   -0.4692000000\n"
)


def _tiny_png(width: int = 160, height: int = 100) -> bytes:
    """A plain dark PNG, standing in for Avogadro's rendered view."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    row = b"\x00" + bytes([18, 18, 22] * width)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(row * height))
        + chunk(b"IEND", b"")
    )


class FakeAvogadro:
    """A threaded fake peer on a Unix domain socket."""

    def __init__(self, name: str, directory: str | None = None, mode: str = "ok") -> None:
        self.name = name
        self.path = socket_path(name, directory)
        self.mode = mode
        self.molecule = WATER
        # What getMolecule hands back. Tests that want a plain round trip set
        # this to None so the peer returns exactly what it was given.
        self.pull_content: str | None = EDITED
        self.requests: list[dict] = []
        self._stop = False
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None

    # -- lifecycle -----------------------------------------------------
    def start(self) -> "FakeAvogadro":
        if os.path.exists(self.path):
            os.unlink(self.path)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(self.path)
        server.listen(8)
        server.settimeout(0.2)
        self._server = server
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop = True
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._server is not None:
            self._server.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def __enter__(self) -> "FakeAvogadro":
        return self.start()

    def __exit__(self, *_exc) -> None:
        self.stop()

    # -- serving -------------------------------------------------------
    def _serve(self) -> None:
        while not self._stop:
            try:
                connection, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(
                target=self._handle, args=(connection,), daemon=True
            ).start()

    def _handle(self, connection: socket.socket) -> None:
        try:
            while not self._stop:
                header = self._recv(connection, 4)
                if header is None:
                    break
                (length,) = struct.unpack(">I", header)
                body = self._recv(connection, length)
                if body is None:
                    break
                request = json.loads(body.decode("utf-8"))
                self.requests.append(request)
                if self.mode == "silent":
                    continue
                if self.mode == "garbage":
                    connection.sendall(struct.pack(">I", 11) + b"not json!!!")
                    continue
                reply = self._answer(request)
                payload = json.dumps(reply).encode("utf-8")
                connection.sendall(struct.pack(">I", len(payload)) + payload)
        except OSError:
            pass
        finally:
            connection.close()

    @staticmethod
    def _recv(connection: socket.socket, count: int) -> bytes | None:
        chunks = []
        remaining = count
        while remaining > 0:
            chunk = connection.recv(remaining)
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    # -- the protocol --------------------------------------------------
    def _answer(self, request: dict) -> dict:
        method = request.get("method", "")
        identifier = request.get("id")
        params = request.get("params") or {}

        def ok(result) -> dict:
            return {"jsonrpc": "2.0", "id": identifier, "result": result}

        def error(code: int, message: str) -> dict:
            return {
                "jsonrpc": "2.0",
                "id": identifier,
                "error": {"code": code, "message": message},
            }

        if method == "version":
            if self.mode == "old":
                return error(-32601, "Method not found")
            return ok(
                {
                    "avogadroApp": "2.1.0",
                    "avogadroLibs": "2.1.0",
                    "qt": "6.8.3",
                    "platform": "linux",
                    "rpcProtocol": 2,
                }
            )
        if method == "internalPing":
            return ok("pong")
        if method == "loadMolecule":
            if str(params.get("format", "")).lower() != "xyz":
                return error(-1, f"cannot read format {params.get('format')!r}")
            self.molecule = str(params.get("content", ""))
            return ok(True)
        if method == "getMolecule":
            if self.mode == "no_get":
                return error(-32601, "Method not found")
            content = self.molecule if self.pull_content is None else self.pull_content
            return ok({"format": params.get("format", "xyz"), "content": content})
        if method == "moleculeInfo":
            atoms = parse_geometry(self.molecule)
            return ok({"atomCount": len(atoms), "formula": "H2O", "modified": False})
        if method == "renderImage":
            if self.mode == "no_render":
                return error(-32601, "Method not found")
            path = str(params.get("fileName", ""))
            with open(path, "wb") as handle:
                handle.write(_tiny_png())
            return ok(
                {
                    "fileName": path,
                    "width": params.get("width", 160),
                    "height": params.get("height", 100),
                    "nativeWidth": 160,
                    "nativeHeight": 100,
                }
            )
        return error(-32601, "Method not found")
