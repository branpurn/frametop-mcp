"""http(s) only, no userinfo, no secrets in what we keep of a URL."""
from urllib.parse import urlsplit

MAX_URL = 2048
ALLOWED = frozenset({"http", "https"})


def validate(url: str) -> str:
    if not isinstance(url, str):
        raise ValueError("not a URL")
    if len(url) > MAX_URL:
        raise ValueError("URL too long")
    if any(ord(ch) < 32 or ch.isspace() for ch in url):
        raise ValueError("URL has control or whitespace")
    parts = urlsplit(url, allow_fragments=True)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED:
        raise ValueError("only http and https")
    if parts.username is not None or parts.password is not None:
        raise ValueError("URL has userinfo")
    host = parts.hostname
    if not host:
        raise ValueError("URL has no host")
    return url


def log_host(url: str) -> dict:
    """scheme + host only: query strings can hold tokens."""
    parts = urlsplit(url)
    return {"scheme": parts.scheme.lower(), "host": parts.hostname or ""}
