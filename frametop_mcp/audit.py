"""One JSON line per tool call. Never typed text, clipboard, tokens, or URL queries."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .config import audit_path
from .permissions import TOOL_TIER
from .urls import log_host

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def extra_for(tool: str, arguments: dict | None) -> dict:
    """Safe fields only. arguments may be None for tools with none."""
    args = arguments or {}
    if tool in ("type_text", "clipboard_set"):
        text = args.get("text")
        return {"n": len(text) if isinstance(text, str) else 0}
    if tool == "keys":
        keys = args.get("keys")
        return {"n": len(keys) if isinstance(keys, list) else 0}
    if tool == "clipboard_get":
        n = args.get("n")
        return {"n": int(n)} if isinstance(n, int) else {}
    if tool == "url_open" and isinstance(args.get("url"), str):
        try:
            return log_host(args["url"])
        except Exception:
            return {"scheme": "", "host": ""}
    return {}


class AuditLog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else audit_path()

    def write(self, tool: str, ok: bool, error: str | None = None, extra: dict | None = None) -> None:
        row = {
            "ts": _now(),
            "tool": tool,
            "tier": TOOL_TIER.get(tool, ""),
            "ok": bool(ok),
        }
        if error:
            row["error"] = str(error)[:120]
        if extra:
            row.update(extra)
        line = json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n"
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        fd = os.open(self.path, flags, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
