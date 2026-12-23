"""Which tools need which tier, and the wearer's kill switch (file + memory)."""
import os
from pathlib import Path

from .config import kill_path

OBSERVE = frozenset({
    "status", "panels", "windows", "head_pose", "capture", "play_space",
})
PRESENT = frozenset({
    "cursor_show", "cursor_hide", "cursor_move", "cursor_point", "cursor_state",
    "cursor_label", "notice",
})
SPACE3D = frozenset({
    "space3d_cursor_move", "space3d_spawn", "space3d_update", "space3d_remove", "space3d_list",
})
LAYOUT = frozenset({
    "window_float", "window_dock", "window_activate", "window_close", "window_resize",
    "panel_place", "panel_pin", "spin_to", "app_launch", "url_open",
})
CLIPBOARD = frozenset({"clipboard_get", "clipboard_set"})
INPUT = frozenset({"panel_click", "panel_scroll", "type_text", "keys"})

TOOL_TIER = {
    **{name: "observe" for name in OBSERVE},
    **{name: "present" for name in PRESENT},
    **{name: "space3d" for name in SPACE3D},
    **{name: "layout" for name in LAYOUT},
    **{name: "clipboard" for name in CLIPBOARD},
    **{name: "input" for name in INPUT},
}

# Layout mutations that should glide the AI cursor onto the panel they touch.
LAYOUT_CURSOR = frozenset({
    "window_float", "window_dock", "window_activate", "window_resize",
    "panel_place", "panel_pin", "spin_to",
})


def required_tier(tool: str) -> str | None:
    return TOOL_TIER.get(tool)


def deny_reason(tool: str, tiers, revoked: bool) -> str | None:
    """Why a call must not run, or None. Observe still works while revoked."""
    need = TOOL_TIER.get(tool)
    if need is None:
        return "unknown tool"
    if need != "observe" and revoked:
        return "revoked"
    if need not in tiers:
        return f"tier {need} not enabled"
    return None


class KillSwitch:
    """~/.cache/frametop/mcp-kill, plus an in-memory flag for SIGUSR1 / SIGUSR2."""

    def __init__(self, path: Path | None = None, on_revoke=None, on_allow=None):
        self.path = Path(path) if path is not None else kill_path()
        self._memory = False
        self.on_revoke = on_revoke
        self.on_allow = on_allow

    def revoked(self) -> bool:
        try:
            return self._memory or self.path.is_file()
        except OSError:
            return self._memory

    def revoke(self) -> None:
        self._memory = True
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        fd = os.open(self.path, flags, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        if self.on_revoke is not None:
            self.on_revoke()

    def allow(self) -> None:
        self._memory = False
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        if self.on_allow is not None:
            self.on_allow()
