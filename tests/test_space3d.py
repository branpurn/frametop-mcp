"""@ft_space3d command encoding and a local SOCK_SEQPACKET FrameSpace mock."""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp import space3d as S  # noqa: E402
from frametop_mcp.protocol import parse_reply  # noqa: E402

# Packed like FrameSpace FT_PROTO_VERSION 1 (space3d/proto.h).
FT_HELLO, FT_SCENE, FT_COMMIT = 1, 2, 15
FT_EV_WELCOME, FT_EV_PLACED, FT_EV_ERROR = 101, 102, 105
FT_IMMERSIVE = 3
HEAD_FMT = "<HHI"


def _head(type_, size):
    return struct.pack(HEAD_FMT, type_, 0, size)


class Space3dProtocol(unittest.TestCase):
    def test_encode_cursor_and_spawn(self):
        self.assertEqual(S.encode_cursor_move(0.1, 1.5, -0.8, 0), "cursor move 0.1 1.5 -0.8 ms 0")
        body = json.loads(S.encode_spawn(kind="box", xyz=[0, 1, -1], color=[0.2, 0.8, 0.4]))
        self.assertEqual(body["cmd"], "spawn")
        self.assertEqual(body["kind"], "box")
        self.assertEqual(body["xyz"], [0.0, 1.0, -1.0])
        self.assertEqual(S.encode_remove(3), "remove 3")
        self.assertEqual(S.encode_list(), "list")

    def test_rejects_bad_kind_and_remote_model(self):
        with self.assertRaises(S.Space3dError):
            S.check_kind("torus")
        with self.assertRaises(S.Space3dError):
            S.check_model_path("https://example.com/a.glb")
        S.check_model_path("/tmp/model.glb")
        S.check_model_path("/tmp/room.usd")

    def test_unavailable_payload(self):
        u = S.unavailable()
        self.assertIs(u["ok"], False)
        self.assertIs(u["available"], False)

    def test_parse_reply(self):
        ok, payload = parse_reply('ok {"id":3}')
        self.assertTrue(ok)
        self.assertEqual(payload["id"], 3)


class FrameSpaceMock(unittest.TestCase):
    """A tiny @abstract SOCK_SEQPACKET server: HELLO/WELCOME, SCENE/PLACED, hangup."""

    def test_hello_scene_placed_and_hangup(self):
        name = "ft_test_%d_fs" % os.getpid()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
        server.bind("\0" + name)
        server.listen(1)
        server.settimeout(2)
        got = {}

        def serve():
            conn, _ = server.accept()
            pkt = conn.recv(4096)
            got["hello"] = pkt[:8] if pkt else b""
            conn.sendall(_head(FT_EV_WELCOME, 4) + struct.pack("<I", 1))
            pkt = conn.recv(4096)
            got["scene"] = pkt
            # identity 3x4, size 20,20,20
            pose = struct.pack("<12f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
            size = struct.pack("<3f", 20, 20, 20)
            conn.sendall(_head(FT_EV_PLACED, 4 + 48 + 12) + struct.pack("<I", 1) + pose + size)
            conn.close()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
        client.settimeout(2)
        client.connect("\0" + name)
        hello = _head(FT_HELLO, 4 + 64) + struct.pack("<I", 1) + (b"mcp\0" + b"\0" * 60)
        client.sendall(hello)
        welcome = client.recv(4096)
        self.assertGreaterEqual(len(welcome), 12)
        wtype, _, wsize = struct.unpack_from(HEAD_FMT, welcome, 0)
        self.assertEqual(wtype, FT_EV_WELCOME)
        self.assertEqual(wsize, 4)
        scene = _head(FT_SCENE, 4 + 4 + 12 + 64) + struct.pack("<II", 1, FT_IMMERSIVE)
        scene += struct.pack("<3f", 20, 20, 20) + (b"mcp\0" + b"\0" * 60)
        client.sendall(scene)
        placed = client.recv(4096)
        ptype, _, _ = struct.unpack_from(HEAD_FMT, placed, 0)
        self.assertEqual(ptype, FT_EV_PLACED)
        scene_id = struct.unpack_from("<I", placed, 8)[0]
        self.assertEqual(scene_id, 1)
        t.join(2)
        client.close()
        server.close()
        self.assertTrue(got.get("hello"))
        self.assertTrue(got.get("scene"))


if __name__ == "__main__":
    unittest.main()
