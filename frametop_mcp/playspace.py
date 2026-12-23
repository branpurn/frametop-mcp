"""Assemble the play_space tool payload: chaperone file, optional live query, head, panels."""
from __future__ import annotations

import os
from pathlib import Path

from . import chaperone as chap
from .config import home_dir


def chaperone_path(home=None) -> Path:
    env = os.environ.get("FT_CHAPERONE_PATH")
    if env:
        return Path(env)
    return chap.default_vrchap_path(home)


def from_file(home=None, live_id: int | None = None) -> dict:
    parsed = chap.load_vrchap(chaperone_path(home))
    universes = parsed.get("universes") or []
    chosen = chap.select_universe(universes, live_id)
    out = {
        "ok": bool(parsed.get("ok") and chosen),
        "source": "vrchap",
        "floor_y": chap.FLOOR_Y,
        "live_universe_id": live_id,
        "universe": chosen,
        "universes": len(universes),
        "error": parsed.get("error") if not chosen else None,
        "path": parsed.get("path"),
    }
    if chosen and chosen.get("play_area"):
        out["size_x"] = chosen["play_area"]["size_x"]
        out["size_z"] = chosen["play_area"]["size_z"]
        out["corners"] = chosen.get("corners") or []
        out["polygon"] = chosen.get("polygon") or []
        out["collision_bounds_raw"] = chosen.get("collision_bounds_raw") or []
        out["standing"] = chosen.get("standing")
    elif not chosen:
        out["size_x"] = out["size_z"] = None
        out["corners"] = []
        out["polygon"] = []
        out["collision_bounds_raw"] = []
        out["standing"] = None
        if parsed.get("error") == "missing":
            out["error"] = "no chaperone file"
        elif not out.get("error"):
            out["error"] = "no universe"
    return out


def merge_live(file_data: dict, live: dict | None) -> dict:
    """Prefer IVRChaperone play-area size/corners when a helper answered."""
    if not isinstance(live, dict) or not live.get("ok"):
        return file_data
    out = dict(file_data)
    out["source"] = "openvr"
    out["ok"] = True
    out["error"] = None
    if isinstance(live.get("size_x"), (int, float)) and isinstance(live.get("size_z"), (int, float)):
        out["size_x"] = float(live["size_x"])
        out["size_z"] = float(live["size_z"])
        if not live.get("corners"):
            out["corners"] = chap.play_area_corners(out["size_x"], out["size_z"])
    if isinstance(live.get("corners"), list) and live["corners"]:
        out["corners"] = live["corners"]
    if isinstance(live.get("polygon"), list) and len(live["polygon"]) >= 3:
        out["polygon"] = live["polygon"]
    elif out.get("corners") and len(out["corners"]) >= 3:
        out["polygon"] = [c[:] for c in out["corners"]]
    if isinstance(live.get("collision_bounds_raw"), list) and live["collision_bounds_raw"]:
        out["collision_bounds_raw"] = live["collision_bounds_raw"]
    if isinstance(live.get("universe_id"), int):
        out["live_universe_id"] = live["universe_id"]
    return out


def facing_from_head(head: dict | None) -> dict | None:
    if not isinstance(head, dict):
        return None
    from .staging import facing_xz
    fx, fz = facing_xz(head)
    out = dict(head)
    out["fx"], out["fz"] = fx, fz
    return out


def default_home():
    return home_dir()
