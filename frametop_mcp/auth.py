"""Bearer token for Streamable HTTP. The token is never printed or logged."""
import hmac
import os
import secrets
from pathlib import Path


def ensure_token(path: Path) -> Path:
    """Create a 32-byte hex token at path (0600) if it is missing. Never prints it."""
    path = Path(path)
    if path.is_file() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        os.chmod(path, 0o600)
        return path
    try:
        os.write(fd, token.encode("ascii"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    return path


def read_token(path: Path) -> str:
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("empty token file")
    if any(ch.isspace() for ch in text):
        raise ValueError("token file has whitespace")
    return text


def check_bearer(header: str | None, token: str) -> bool:
    """True when Authorization is Bearer and the token matches (hmac, utf-8 bytes)."""
    if not header or not token:
        return False
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    presented = parts[1].encode("utf-8")
    expected = token.encode("utf-8")
    # Different lengths cannot match; still hash-compare equal-length views only.
    if len(presented) != len(expected):
        hmac.compare_digest(expected, expected)
        return False
    return hmac.compare_digest(presented, expected)
