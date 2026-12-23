"""mcp.json tiers, --http parse, token file 0600, bearer compare."""
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp.auth import check_bearer, ensure_token, read_token  # noqa: E402
from frametop_mcp.config import parse_http, parse_tiers  # noqa: E402


class Config(unittest.TestCase):
    def test_parse_tiers_drops_unknown(self):
        self.assertEqual(parse_tiers("observe,input,nope"), ("observe", "input"))
        self.assertEqual(parse_tiers("observe,space3d"), ("observe", "space3d"))
        self.assertEqual(parse_tiers(""), ())

    def test_parse_http_defaults_path_and_omitted_host(self):
        host, port, path = parse_http("8765")
        self.assertEqual((host, port, path), (None, 8765, "/mcp"))
        host, port, path = parse_http("127.0.0.1:9000/mcp")
        self.assertEqual((host, port, path), ("127.0.0.1", 9000, "/mcp"))
        host, port, path = parse_http(":8123/v1")
        self.assertEqual((host, port, path), (None, 8123, "/v1"))

    def test_init_token_is_0600(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".config" / "frametop" / "mcp-token"
            ensure_token(path)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            token = read_token(path)
            self.assertEqual(len(token), 64)
            self.assertNotIn("\n", token)

    def test_check_bearer(self):
        token = "a" * 64
        self.assertTrue(check_bearer("Bearer " + token, token))
        self.assertTrue(check_bearer("bearer " + token, token))
        self.assertFalse(check_bearer(None, token))
        self.assertFalse(check_bearer("Bearer " + "b" * 64, token))
        self.assertFalse(check_bearer("Bearer " + token[:8], token))
        self.assertFalse(check_bearer("Basic " + token, token))
        self.assertFalse(check_bearer("Bearer " + token, ""))


if __name__ == "__main__":
    unittest.main()
