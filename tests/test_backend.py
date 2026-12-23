"""RecordingBackend records calls; protocol encode is what the live backend would send."""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp.backend import RecordingBackend  # noqa: E402
from frametop_mcp.protocol import encode_move_panel  # noqa: E402


class Backend(unittest.TestCase):
    def test_recording_backend_and_acting_glide(self):
        b = RecordingBackend()

        async def run():
            await b.show_acting("mcp", "frametop.screen.1", 0.2, 0.8, "AI")
            await b.screens_ask("front 1")

        asyncio.run(run())
        names = [c[0] for c in b.calls]
        self.assertIn("aicursor_ask", names)
        self.assertTrue(any(encode_move_panel("mcp", "frametop.screen.1", 0.2, 0.8) in str(c)
                            for c in b.calls))
        self.assertIn(("screens_ask", ("front 1",)), b.calls)

    def test_clip_set_records_length_not_text(self):
        b = RecordingBackend()

        async def run():
            await b.clip_set("secret-text")

        asyncio.run(run())
        self.assertIn(("clip_set", (len("secret-text"),)), b.calls)
        self.assertNotIn("secret-text", str(b.calls))


if __name__ == "__main__":
    unittest.main()
