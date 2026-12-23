"""url_open accepts only http(s) with a host and no userinfo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp.urls import log_host, validate  # noqa: E402

GOOD = (
    "https://example.com/a",
    "http://127.0.0.1:8080/",
    "https://localhost/path",
)
BAD = (
    "javascript:alert(1)",
    "file:///etc/passwd",
    "data:text/html,x",
    "https://user:pass@example.com/",
    "https://",
    "http://",
    "ftp://example.com/",
    "https://example.com/\n",
)


class Urls(unittest.TestCase):
    def test_accepts_http_https(self):
        for url in GOOD:
            with self.subTest(url=url):
                self.assertEqual(validate(url), url)

    def test_rejects_other_schemes_and_userinfo(self):
        for url in BAD:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate(url)

    def test_log_host_drops_query(self):
        self.assertEqual(log_host("https://example.com/x?token=secret"),
                         {"scheme": "https", "host": "example.com"})


if __name__ == "__main__":
    unittest.main()
