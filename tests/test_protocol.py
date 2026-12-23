"""@ft_aicursor line/JSON encoding, matching aicursor/protocol.h."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frametop_mcp import protocol as P  # noqa: E402


class Protocol(unittest.TestCase):
    def test_encode_move_panel_and_room(self):
        self.assertEqual(P.encode_move_panel("c1", "frametop.screen.0", 0.25, 0.75),
                         "move c1 panel frametop.screen.0 0.25 0.75")
        self.assertTrue(P.encode_move_panel("c1", "frametop.screen.0", 0, 1, 400).endswith(" ms 400"))
        self.assertEqual(P.encode_move_room("c1", 0.1, 1.5, -0.8, 0), "move c1 room 0.1 1.5 -0.8 ms 0")

    def test_encode_rest(self):
        self.assertEqual(P.encode_show("c1"), "show c1")
        self.assertEqual(P.encode_hide("c1"), "hide c1")
        self.assertEqual(P.encode_state("c1", "pointing"), "state c1 pointing")
        self.assertEqual(P.encode_label("c1", "AI helper"), "label c1 AI helper")
        self.assertEqual(P.encode_kill(), "kill")
        self.assertEqual(P.encode_idle(0), "idle 0")
        self.assertEqual(P.encode_idle(30), "idle 30")
        self.assertTrue(P.encode_json("move", id="c1", panel="frametop.screen.0",
                                      x=0.5, y=0.25, ms=200).startswith("{"))

    def test_id_and_state_rejected(self):
        with self.assertRaises(P.ProtocolError):
            P.check_id("1bad")
        with self.assertRaises(P.ProtocolError):
            P.check_state("dancing")
        with self.assertRaises(P.ProtocolError):
            P.check_panel_xy(1.5, 0)

    def test_parse_reply(self):
        self.assertEqual(P.parse_reply("ok"), (True, None))
        ok, payload = P.parse_reply('ok {"killed":false}')
        self.assertTrue(ok)
        self.assertIs(payload["killed"], False)
        self.assertEqual(P.parse_reply("error killed"), (False, "killed"))
        self.assertEqual(P.parse_reply(None), (False, "nobody"))


if __name__ == "__main__":
    unittest.main()
