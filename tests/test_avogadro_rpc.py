"""Tests for the Avogadro JSON-RPC client, against a fake peer on a real socket.

The fake speaks the same framing and the same method names, so these tests
exercise the wire protocol without needing Avogadro installed.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from fake_avogadro import EDITED, FakeAvogadro  # noqa: E402
from orca_workbench.avogadro_rpc import (  # noqa: E402
    AvogadroClient,
    AvogadroError,
    NoAnswer,
    NotRunning,
    RpcError,
    socket_path,
)

WATER = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"


class SocketTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.directory = self._tmp.name
        self.name = f"avo-test-{os.getpid()}-{id(self)}"

    def tearDown(self):
        self._tmp.cleanup()

    def fake(self, mode: str = "ok") -> FakeAvogadro:
        peer = FakeAvogadro(self.name, self.directory, mode=mode).start()
        self.addCleanup(peer.stop)
        return peer

    def client(self, timeout: float = 5.0) -> AvogadroClient:
        return AvogadroClient(self.name, directory=self.directory, timeout=timeout)


class SocketPathTests(unittest.TestCase):
    def test_posix_path_is_inside_the_given_directory(self):
        if sys.platform.startswith("win"):
            self.skipTest("Windows uses a named pipe")
        path = socket_path("avogadro", "/tmp/example")
        self.assertEqual(path, "/tmp/example/avogadro")


class ConnectionTests(SocketTestCase):
    def test_not_running_when_nothing_listens(self):
        with self.assertRaises(NotRunning):
            self.client().version()

    def test_silent_peer_times_out(self):
        self.fake(mode="silent")
        with self.assertRaises(NoAnswer):
            self.client(timeout=1.0).version()

    def test_garbage_reply_is_reported(self):
        self.fake(mode="garbage")
        with self.assertRaises(AvogadroError):
            self.client().version()


class CallTests(SocketTestCase):
    def test_version(self):
        self.fake()
        version = self.client().version()
        self.assertEqual(version["avogadroApp"], "2.1.0")
        self.assertEqual(version["rpcProtocol"], 2)

    def test_ping(self):
        self.fake()
        self.assertTrue(self.client().ping())

    def test_request_shape_on_the_wire(self):
        peer = self.fake()
        self.client().molecule_info()
        request = peer.requests[-1]
        self.assertEqual(request["jsonrpc"], "2.0")
        self.assertEqual(request["method"], "moleculeInfo")
        self.assertIsInstance(request["id"], int)
        self.assertEqual(request["params"], {})

    def test_ids_increase(self):
        peer = self.fake()
        client = self.client()
        client.version()
        client.version()
        self.assertEqual(peer.requests[1]["id"], peer.requests[0]["id"] + 1)

    def test_load_then_get_round_trip(self):
        peer = self.fake()
        peer.pull_content = None  # hand back exactly what was given
        client = self.client()
        self.assertTrue(client.load_molecule(WATER, "xyz"))
        self.assertEqual(client.get_molecule("xyz"), WATER)

    def test_load_sends_content_and_format(self):
        peer = self.fake()
        self.client().load_molecule(WATER, "xyz")
        params = peer.requests[-1]["params"]
        self.assertEqual(params["format"], "xyz")
        self.assertEqual(params["content"], WATER)

    def test_get_molecule_returns_what_avogadro_sent(self):
        self.fake()
        self.assertEqual(self.client().get_molecule("xyz"), EDITED)

    def test_molecule_info(self):
        self.fake()
        info = self.client().molecule_info()
        self.assertEqual(info["atomCount"], 3)

    def test_unknown_method_raises_method_not_found(self):
        self.fake()
        with self.assertRaises(RpcError) as caught:
            self.client().call("noSuchMethod")
        self.assertTrue(caught.exception.method_missing)
        self.assertEqual(caught.exception.code, -32601)

    def test_old_build_has_no_version(self):
        self.fake(mode="old")
        with self.assertRaises(RpcError) as caught:
            self.client().version()
        self.assertTrue(caught.exception.method_missing)

    def test_render_image_writes_the_file(self):
        self.fake()
        target = os.path.join(self.directory, "view.png")
        result = self.client().render_image(target, 160, 100)
        self.assertEqual(result["fileName"], target)
        self.assertTrue(os.path.isfile(target))
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(8), b"\x89PNG\r\n\x1a\n")

    def test_render_image_missing_method(self):
        self.fake(mode="no_render")
        target = os.path.join(self.directory, "view.png")
        with self.assertRaises(RpcError) as caught:
            self.client().render_image(target)
        self.assertTrue(caught.exception.method_missing)


if __name__ == "__main__":
    unittest.main(verbosity=2)
