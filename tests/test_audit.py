"""Audit lines never contain typed text or clipboard contents."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp.audit import AuditLog, extra_for  # noqa: E402


class Audit(unittest.TestCase):
    def test_type_text_and_clipboard_are_lengths(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "mcp-audit.jsonl")
            secret = "hunter2-not-a-real-password"
            log.write("type_text", True, extra=extra_for("type_text", {"text": secret}))
            log.write("clipboard_set", True, extra=extra_for("clipboard_set", {"text": secret}))
            log.write("clipboard_get", True, extra={"n": 7})
            blob = (Path(tmp) / "mcp-audit.jsonl").read_text(encoding="utf-8")
            self.assertNotIn(secret, blob)
            rows = [json.loads(line) for line in blob.splitlines()]
            self.assertEqual(rows[0]["n"], len(secret))
            self.assertEqual(rows[1]["n"], len(secret))
            self.assertNotIn("text", rows[0])
            self.assertNotIn("text", rows[1])


if __name__ == "__main__":
    unittest.main()
