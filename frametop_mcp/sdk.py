"""The PyPI `mcp` package (FastMCP)."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent


def _this_tree(path: str) -> bool:
    try:
        resolved = Path(path or ".").resolve()
    except OSError:
        return False
    return resolved == _REPO


def load():
    """Import the FastMCP distribution, even when the repo root is on sys.path."""
    existing = sys.modules.get("mcp")
    if existing is not None and getattr(existing, "server", None) is not None:
        return existing
    if existing is not None:
        sys.modules.pop("mcp", None)
        for name in list(sys.modules):
            if name == "mcp" or name.startswith("mcp."):
                sys.modules.pop(name, None)
    saved = sys.path[:]
    sys.path[:] = [p for p in sys.path if not _this_tree(p)]
    try:
        return importlib.import_module("mcp")
    finally:
        sys.path[:] = saved
