"""SteamVR chaperone_info.vrchap: play area, collision bounds, standing transform.

Pure JSON. No OpenVR, no headset. The live IVRChaperone path (when a helper answers)
is merged in playspace.py; this file only reads the saved universes.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

DUMMY_UNIVERSE = 424242
GUESSED_FLOOR_Y = 1.6
PLAY_AREA_DEFAULT = (2.0, 2.0)
FLOOR_Y = 0.0
MARGIN_DEFAULT = 0.15
Y_MIN_DEFAULT = 0.25


def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    x = float(v)
    return x if math.isfinite(x) else None


def _vec3(v) -> list[float] | None:
    if not isinstance(v, (list, tuple)) or len(v) < 3:
        return None
    out = [_num(v[0]), _num(v[1]), _num(v[2])]
    if any(p is None for p in out):
        return None
    return [float(out[0]), float(out[1]), float(out[2])]


def _universe_id(raw) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int) and raw >= 0:
        return raw
    if isinstance(raw, str) and raw.isdigit():
        try:
            return int(raw)
        except ValueError:
            return None
    return None


def is_guessed_floor(standing: dict | None) -> bool:
    """SteamVR's lost-room standing: translation (0, 1.6, 0), yaw 0."""
    if not isinstance(standing, dict):
        return False
    t = standing.get("translation")
    yaw = _num(standing.get("yaw"))
    if not isinstance(t, (list, tuple)) or len(t) < 3 or yaw is None:
        return False
    x, y, z = _num(t[0]), _num(t[1]), _num(t[2])
    if x is None or y is None or z is None:
        return False
    return abs(x) < 1e-3 and abs(y - GUESSED_FLOOR_Y) < 1e-3 and abs(z) < 1e-3 and abs(yaw) < 1e-4


def is_temporary(universe: dict) -> bool:
    uid = _universe_id(universe.get("universeID"))
    if uid == DUMMY_UNIVERSE:
        return True
    return is_guessed_floor(universe.get("standing") if isinstance(universe.get("standing"), dict) else None)


def play_area_corners(size_x: float, size_z: float, y: float = FLOOR_Y) -> list[list[float]]:
    """Axis-aligned standing-space rectangle, y on the floor. Order: -x-z, +x-z, +x+z, -x+z."""
    hx, hz = abs(size_x) / 2.0, abs(size_z) / 2.0
    return [
        [-hx, y, -hz],
        [hx, y, -hz],
        [hx, y, hz],
        [-hx, y, hz],
    ]


def _quads(raw) -> list[list[list[float]]]:
    """collision_bounds / collision_bounds_raw: a list of quads, each 2..4 xyz points."""
    if not isinstance(raw, list):
        return []
    out = []
    for quad in raw:
        if not isinstance(quad, list):
            continue
        pts = []
        for p in quad:
            v = _vec3(p)
            if v is None:
                pts = []
                break
            pts.append(v)
        if len(pts) >= 2:
            out.append(pts)
    return out


def _xz_ring(quads: list[list[list[float]]]) -> list[list[float]]:
    """Floor ring from collision quads: unique xz, wound around their centroid."""
    pts = []
    seen = set()
    for quad in quads:
        for p in quad:
            if abs(p[1]) > 0.35:
                continue
            key = (round(p[0], 3), round(p[2], 3))
            if key in seen:
                continue
            seen.add(key)
            pts.append([p[0], FLOOR_Y, p[2]])
    if len(pts) < 3:
        return []
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[2] for p in pts) / len(pts)
    pts.sort(key=lambda p: math.atan2(p[2] - cz, p[0] - cx))
    return pts


def parse_standing(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    t = _vec3(raw.get("translation"))
    yaw = _num(raw.get("yaw"))
    if t is None or yaw is None:
        return None
    return {"translation": t, "yaw": yaw}


def parse_universe(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    uid = _universe_id(raw.get("universeID"))
    standing = parse_standing(raw.get("standing"))
    area = raw.get("play_area")
    size_x = size_z = None
    if isinstance(area, (list, tuple)) and len(area) >= 2:
        size_x, size_z = _num(area[0]), _num(area[1])
    if size_x is None or size_z is None or size_x <= 0 or size_z <= 0:
        size_x = size_z = None
    quads = _quads(raw.get("collision_bounds_raw")) or _quads(raw.get("collision_bounds"))
    polygon = _xz_ring(quads)
    corners = play_area_corners(size_x, size_z) if size_x is not None else []
    if not polygon and corners:
        polygon = [c[:] for c in corners]
    return {
        "universe_id": uid,
        "temporary": is_temporary(raw),
        "time": raw.get("time") if isinstance(raw.get("time"), str) else None,
        "play_area": {"size_x": size_x, "size_z": size_z} if size_x is not None else None,
        "corners": corners,
        "collision_bounds_raw": quads,
        "polygon": polygon,
        "standing": standing,
        "seated": parse_standing(raw.get("seated")),
    }


def parse_vrchap(text: str | bytes | dict) -> dict:
    """Parse chaperone_info JSON. universes may be empty; never raises on bad files."""
    if isinstance(text, dict):
        data = text
    else:
        if isinstance(text, bytes):
            try:
                text = text.decode("utf-8")
            except UnicodeError:
                return {"ok": False, "error": "encoding", "universes": []}
        try:
            data = json.loads(text)
        except (TypeError, json.JSONDecodeError, ValueError):
            return {"ok": False, "error": "json", "universes": []}
    if not isinstance(data, dict):
        return {"ok": False, "error": "json", "universes": []}
    raw_list = data.get("universes")
    universes = []
    if isinstance(raw_list, list):
        for item in raw_list:
            parsed = parse_universe(item)
            if parsed is not None:
                universes.append(parsed)
    jsonid = data.get("jsonid")
    version = data.get("version")
    ok = jsonid == "chaperone_info" or bool(universes)
    return {
        "ok": bool(ok),
        "jsonid": jsonid if isinstance(jsonid, str) else None,
        "version": version if isinstance(version, int) else None,
        "universes": universes,
        "error": None if ok else "format",
    }


def load_vrchap(path: Path | str) -> dict:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"ok": False, "error": "missing", "universes": [], "path": str(path)}
    except OSError:
        return {"ok": False, "error": "unreadable", "universes": [], "path": str(path)}
    out = parse_vrchap(text)
    out["path"] = str(path)
    return out


def select_universe(universes: list[dict], live_id: int | None = None) -> dict | None:
    """The live universe if listed, else the newest non-temporary room, else the last one."""
    if not universes:
        return None
    if live_id is not None:
        for u in universes:
            if u.get("universe_id") == live_id:
                return u
    rooms = [u for u in universes if not u.get("temporary")]
    pool = rooms or universes
    timed = [u for u in pool if u.get("time")]
    if timed:
        return timed[-1]
    return pool[-1]


def point_in_polygon_xz(x: float, z: float, polygon: list[list[float]]) -> bool:
    """Even-odd ray cast on the standing-space floor (y ignored)."""
    if len(polygon) < 3:
        return False
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, z1 = polygon[i][0], polygon[i][2]
        x2, z2 = polygon[(i + 1) % n][0], polygon[(i + 1) % n][2]
        if (z1 > z) == (z2 > z):
            continue
        denom = z2 - z1
        if abs(denom) < 1e-12:
            continue
        at = (x2 - x1) * (z - z1) / denom + x1
        if x < at:
            inside = not inside
    return inside


def _closest_on_segment(x: float, z: float, ax: float, az: float, bx: float, bz: float) -> tuple[float, float, float]:
    abx, abz = bx - ax, bz - az
    apx, apz = x - ax, z - az
    den = abx * abx + abz * abz
    t = 0.0 if den < 1e-18 else max(0.0, min(1.0, (apx * abx + apz * abz) / den))
    qx, qz = ax + t * abx, az + t * abz
    dx, dz = x - qx, z - qz
    return qx, qz, dx * dx + dz * dz


def clamp_to_polygon(x: float, z: float, polygon: list[list[float]],
                     margin: float = MARGIN_DEFAULT) -> tuple[float, float, bool]:
    """Keep (x, z) inside the polygon, inset by margin. Returns (x, z, was_clamped)."""
    if len(polygon) < 3:
        return x, z, False
    cx = sum(p[0] for p in polygon) / len(polygon)
    cz = sum(p[2] for p in polygon) / len(polygon)
    inset = []
    n = len(polygon)
    for i in range(n):
        px, pz = polygon[i][0], polygon[i][2]
        dx, dz = cx - px, cz - pz
        length = math.hypot(dx, dz)
        if length < 1e-9:
            inset.append([px, FLOOR_Y, pz])
            continue
        m = min(margin, length * 0.45)
        inset.append([px + dx / length * m, FLOOR_Y, pz + dz / length * m])
    ring = inset if len(inset) >= 3 else polygon
    if point_in_polygon_xz(x, z, ring):
        return x, z, False
    best = None
    for i in range(len(ring)):
        ax, az = ring[i][0], ring[i][2]
        bx, bz = ring[(i + 1) % len(ring)][0], ring[(i + 1) % len(ring)][2]
        qx, qz, d2 = _closest_on_segment(x, z, ax, az, bx, bz)
        if best is None or d2 < best[2]:
            best = (qx, qz, d2)
    if best is None:
        return cx, cz, True
    return best[0], best[1], True


def clamp_y(y: float, lo: float = Y_MIN_DEFAULT, hi: float | None = 3.5) -> tuple[float, bool]:
    """Standing-space height: on or above the floor clearance, optional ceiling."""
    if not math.isfinite(y):
        return lo, True
    out = y
    moved = False
    if out < lo:
        out, moved = lo, True
    if hi is not None and out > hi:
        out, moved = hi, True
    return out, moved


def default_vrchap_path(home: Path | None = None) -> Path:
    from .config import home_dir
    return home_dir(home) / ".config" / "openvr" / "config" / "chaperone_info.vrchap"
