"""Paths and mcp.json. FT_MCP_HOME stands in for Path.home() so tests never touch ~/.config."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

ALL_TIERS = ("observe", "present", "space3d", "layout", "clipboard", "input")
DEFAULT_TIERS = ("observe", "present", "space3d", "layout")
DEFAULT_IDLE_S = 30.0
DEFAULT_CLIENT_ID = "mcp"
DEFAULT_CLIENT_LABEL = "AI"
TOKEN_NAME = "mcp-token"
CONFIG_NAME = "mcp.json"
KILL_NAME = "mcp-kill"
AUDIT_NAME = "mcp-audit.jsonl"


def home_dir(home=None) -> Path:
    if home is not None:
        return Path(home)
    env = os.environ.get("FT_MCP_HOME")
    if env:
        return Path(env)
    return Path.home()


def xdg_config(home=None) -> Path:
    return home_dir(home) / ".config" / "frametop"


def xdg_cache(home=None) -> Path:
    return home_dir(home) / ".cache" / "frametop"


def default_token_path(home=None) -> Path:
    return xdg_config(home) / TOKEN_NAME


def default_config_path(home=None) -> Path:
    return xdg_config(home) / CONFIG_NAME


def kill_path(home=None) -> Path:
    return xdg_cache(home) / KILL_NAME


def audit_path(home=None) -> Path:
    return xdg_cache(home) / AUDIT_NAME


def parse_tiers(text: str) -> tuple[str, ...]:
    """Comma-separated tier names; unknown names are dropped."""
    want = {t.strip().lower() for t in text.split(",") if t.strip()}
    return tuple(t for t in ALL_TIERS if t in want)


def load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


@dataclass(frozen=True)
class Settings:
    tiers: tuple[str, ...] = DEFAULT_TIERS
    idle_timeout_s: float = DEFAULT_IDLE_S
    client_id: str = DEFAULT_CLIENT_ID
    client_label: str = DEFAULT_CLIENT_LABEL
    token_file: Path = Path("~/.config/frametop/mcp-token")
    config_path: Path = Path("~/.config/frametop/mcp.json")
    http_host: str | None = None
    http_port: int | None = None
    http_path: str = "/mcp"
    init_token: bool = False


def settings_from_file(path: Path) -> dict:
    data = load_json(path)
    out = {}
    if isinstance(data.get("tiers"), list):
        want = {str(t).strip().lower() for t in data["tiers"]}
        out["tiers"] = tuple(t for t in ALL_TIERS if t in want) or DEFAULT_TIERS
    idle = data.get("idle_timeout_s")
    if isinstance(idle, (int, float)) and idle >= 0:
        out["idle_timeout_s"] = float(idle)
    label = data.get("client_label")
    if isinstance(label, str) and label.strip():
        out["client_label"] = label.strip()
    return out


def parse_http(spec: str) -> tuple[str | None, int, str]:
    """[HOST:]PORT[/PATH] -> (host or None, port, path). Host omitted means loopback later."""
    path = "/mcp"
    body = spec.strip()
    if not body:
        raise ValueError("empty --http")
    # Path is the first slash not inside an IPv6 literal.
    cut, depth = None, 0
    for i, ch in enumerate(body):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth = max(0, depth - 1)
        elif ch == "/" and depth == 0:
            cut = i
            break
    if cut is not None:
        body, path = body[:cut], body[cut:]
        if not path.startswith("/"):
            path = "/" + path
    host = None
    if body.startswith("["):
        end = body.find("]")
        if end < 0 or end + 1 >= len(body) or body[end + 1] != ":":
            raise ValueError("bad --http IPv6 host")
        host = body[1:end]
        port_s = body[end + 2:]
    elif body.startswith(":"):
        port_s = body[1:]
    elif ":" in body:
        host, port_s = body.rsplit(":", 1)
        if not host:
            host = None
    else:
        port_s = body
    try:
        port = int(port_s)
    except ValueError:
        raise ValueError("bad --http port") from None
    if not 1 <= port <= 65535:
        raise ValueError("bad --http port")
    return host, port, path or "/mcp"
