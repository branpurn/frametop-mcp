"""Tiers and the kill switch: observe still works while revoked."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frametop_mcp.permissions import KillSwitch, deny_reason  # noqa: E402

TIERS = ("observe", "present", "layout")


class Permissions(unittest.TestCase):
    def test_default_tiers_block_clipboard_and_input(self):
        self.assertIsNone(deny_reason("status", TIERS, False))
        self.assertIsNone(deny_reason("play_space", TIERS, False))
        self.assertIsNone(deny_reason("cursor_move", TIERS, False))
        self.assertIsNone(deny_reason("spin_to", TIERS, False))
        self.assertIn("space3d", deny_reason("space3d_spawn", TIERS, False))
        self.assertIn("clipboard", deny_reason("clipboard_get", TIERS, False))
        self.assertIn("input", deny_reason("type_text", TIERS, False))

    def test_kill_blocks_mutating_not_observe(self):
        with tempfile.TemporaryDirectory() as tmp:
            kill = KillSwitch(Path(tmp) / "mcp-kill")
            self.assertFalse(kill.revoked())
            kill.revoke()
            self.assertTrue(kill.revoked())
            self.assertTrue((Path(tmp) / "mcp-kill").is_file())
            self.assertIsNone(deny_reason("status", TIERS, True))
            self.assertEqual(deny_reason("cursor_show", TIERS, True), "revoked")
            self.assertEqual(deny_reason("window_float", TIERS, True), "revoked")
            kill.allow()
            self.assertFalse(kill.revoked())
            self.assertIsNone(deny_reason("cursor_show", TIERS, False))


if __name__ == "__main__":
    unittest.main()
