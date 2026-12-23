"""Cursor-first spatial placement in SteamVR standing space.

Pure: head pose, facing, chaperone polygon, panel boxes in, [x,y,z] out.
No sockets. space3d_spawn (and any 3D draw) glides the cursor here first.
"""
from __future__ import annotations

import math

from . import chaperone as chap

AHEAD_MIN = 0.60
AHEAD_MAX = 1.10
AHEAD_DEFAULT = 0.85
BELOW_EYE = 0.18
Y_FLOOR = chap.Y_MIN_DEFAULT
PANEL_THICK = 0.06
PANEL_PAD = 0.12
SIDE_STEP = 0.35
MAX_SHIFTS = 8


def _finite3(xyz) -> tuple[float, float, float] | None:
    if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
        return None
    try:
        x, y, z = float(xyz[0]), float(xyz[1]), float(xyz[2])
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, z)):
        return None
    return x, y, z


def facing_xz(head: dict | None) -> tuple[float, float]:
    """Level unit facing in standing space. Head yaw: 0 looks along -z (OpenVR)."""
    if isinstance(head, dict):
        yaw = head.get("yaw")
        fx, fz = head.get("fx"), head.get("fz")
        if isinstance(fx, (int, float)) and isinstance(fz, (int, float)):
            length = math.hypot(float(fx), float(fz))
            if length > 1e-6:
                return float(fx) / length, float(fz) / length
        if isinstance(yaw, (int, float)) and math.isfinite(float(yaw)):
            # yaw 0 = -z, positive yaw turns left (toward +x).
            y = float(yaw)
            return math.sin(y), -math.cos(y)
    return 0.0, -1.0


def panel_aabb(panel: dict) -> dict | None:
    """Axis-aligned box around a panel's quad (centre + width/height, optional 3x4)."""
    if not isinstance(panel, dict):
        return None
    x = panel.get("x")
    y = panel.get("y")
    z = panel.get("z")
    if not all(isinstance(v, (int, float)) for v in (x, y, z)):
        return None
    width = abs(float(panel.get("width") or panel.get("metres") or 1.0))
    height = abs(float(panel.get("height") or (width * 9 / 16)))
    hx, hy, hz = width / 2 + PANEL_PAD, height / 2 + PANEL_PAD, PANEL_THICK + PANEL_PAD
    matrix = panel.get("matrix")
    xx = xy = xz = 0.0
    yx = yy = yz = 0.0
    zx = zy = zz = 0.0
    if isinstance(matrix, (list, tuple)) and len(matrix) >= 12:
        try:
            xx, xy, xz = float(matrix[0]), float(matrix[1]), float(matrix[2])
            yx, yy, yz = float(matrix[4]), float(matrix[5]), float(matrix[6])
            zx, zy, zz = float(matrix[8]), float(matrix[9]), float(matrix[10])
        except (TypeError, ValueError):
            xx = yy = zz = 0.0
    else:
        xx, yy, zz = float(panel.get("xx") or 1), float(panel.get("yy") or 1), float(panel.get("zz") or 1)
        xy, xz = float(panel.get("xy") or 0), float(panel.get("xz") or 0)
        yx, yz = float(panel.get("yx") or 0), float(panel.get("yz") or 0)
        zx, zy = float(panel.get("zx") or 0), float(panel.get("zy") or 0)
    # Corners of the panel quad in standing space: ±half-width along X, ±half-height along Y.
    corners = []
    for sx in (-hx, hx):
        for sy in (-hy, hy):
            for sz in (-hz, hz):
                corners.append((
                    float(x) + xx * sx + yx * sy + zx * sz,
                    float(y) + xy * sx + yy * sy + zy * sz,
                    float(z) + xz * sx + yz * sy + zz * sz,
                ))
    xs, ys, zs = zip(*corners)
    return {
        "lo": [min(xs), min(ys), min(zs)],
        "hi": [max(xs), max(ys), max(zs)],
        "center": [float(x), float(y), float(z)],
    }


def _inside_aabb(p: tuple[float, float, float], box: dict) -> bool:
    lo, hi = box["lo"], box["hi"]
    return lo[0] <= p[0] <= hi[0] and lo[1] <= p[1] <= hi[1] and lo[2] <= p[2] <= hi[2]


def _shift_off_panels(p: tuple[float, float, float], boxes: list[dict],
                      fx: float, fz: float) -> tuple[tuple[float, float, float], list[int]]:
    """Nudge sideways (then a little back) until the point is clear of panel boxes."""
    rx, rz = -fz, fx
    hits = []
    x, y, z = p
    for _ in range(MAX_SHIFTS):
        hit = None
        for i, box in enumerate(boxes):
            if _inside_aabb((x, y, z), box):
                hit = i
                break
        if hit is None:
            return (x, y, z), hits
        hits.append(hit)
        # Prefer the side away from the panel centre.
        cx, cz = boxes[hit]["center"][0], boxes[hit]["center"][2]
        side = (x - cx) * rx + (z - cz) * rz
        sign = 1.0 if side >= 0 else -1.0
        x += rx * SIDE_STEP * sign
        z += rz * SIDE_STEP * sign
        if _inside_aabb((x, y, z), boxes[hit]):
            x -= fx * SIDE_STEP * 0.5
            z -= fz * SIDE_STEP * 0.5
    return (x, y, z), hits


def infer_placement(head: dict | None, polygon: list[list[float]] | None,
                    panels: list[dict] | None = None, *,
                    ahead: float = AHEAD_DEFAULT,
                    margin: float = chap.MARGIN_DEFAULT) -> dict:
    """Comfortable point: along facing, ~0.85 m ahead, slightly below the eyes, in bounds."""
    ahead = min(AHEAD_MAX, max(AHEAD_MIN, float(ahead)))
    hx = hy = hz = 0.0
    if isinstance(head, dict):
        hx = float(head.get("x") or 0)
        hy = float(head.get("y") or 1.6)
        hz = float(head.get("z") or 0)
        if not math.isfinite(hy):
            hy = 1.6
    fx, fz = facing_xz(head)
    y, y_clamped = chap.clamp_y(hy - BELOW_EYE, Y_FLOOR)
    x, z = hx + fx * ahead, hz + fz * ahead
    poly = polygon if isinstance(polygon, list) and len(polygon) >= 3 else []
    clamped = False
    if poly:
        x, z, clamped = chap.clamp_to_polygon(x, z, poly, margin=margin)
    boxes = []
    for panel in panels or []:
        box = panel_aabb(panel)
        if box:
            boxes.append(box)
    shifted, hits = _shift_off_panels((x, y, z), boxes, fx, fz)
    x, y, z = shifted
    if poly:
        x2, z2, c2 = chap.clamp_to_polygon(x, z, poly, margin=margin)
        x, z = x2, z2
        clamped = clamped or c2
        y, y2 = chap.clamp_y(y, Y_FLOOR)
        y_clamped = y_clamped or y2
    return {
        "xyz": [x, y, z],
        "inferred": True,
        "ahead_m": ahead,
        "facing": [fx, fz],
        "clamped_to_play_area": clamped,
        "clamped_to_floor": y_clamped,
        "cleared_panels": hits,
        "clear": not hits,
    }


def resolve_placement(xyz=None, head: dict | None = None,
                      polygon: list[list[float]] | None = None,
                      panels: list[dict] | None = None, *,
                      ahead: float = AHEAD_DEFAULT,
                      margin: float = chap.MARGIN_DEFAULT) -> dict:
    """Explicit [x,y,z] still gets floor/chaperone clamps; omitted xyz is inferred."""
    explicit = _finite3(xyz)
    if explicit is None:
        return infer_placement(head, polygon, panels, ahead=ahead, margin=margin)
    x, y, z = explicit
    y, y_clamped = chap.clamp_y(y, Y_FLOOR)
    poly = polygon if isinstance(polygon, list) and len(polygon) >= 3 else []
    clamped = False
    if poly:
        x, z, clamped = chap.clamp_to_polygon(x, z, poly, margin=margin)
    boxes = [b for b in (panel_aabb(p) for p in (panels or [])) if b]
    fx, fz = facing_xz(head)
    (x, y, z), hits = _shift_off_panels((x, y, z), boxes, fx, fz)
    if poly:
        x, z, c2 = chap.clamp_to_polygon(x, z, poly, margin=margin)
        clamped = clamped or c2
        y, y2 = chap.clamp_y(y, Y_FLOOR)
        y_clamped = y_clamped or y2
    return {
        "xyz": [x, y, z],
        "inferred": False,
        "ahead_m": None,
        "facing": [fx, fz],
        "clamped_to_play_area": clamped,
        "clamped_to_floor": y_clamped,
        "cleared_panels": hits,
        "clear": not hits,
        "requested": list(explicit),
    }
