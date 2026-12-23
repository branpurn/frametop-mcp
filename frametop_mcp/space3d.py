"""@ft_space3d datagrams: cursor, spawn, update, remove, list. Replies ok / ok {json} / error."""
from __future__ import annotations

import json
import math
import re

from . import protocol

SOCK = "ft_space3d"
KINDS = ("box", "sphere", "cylinder", "cone", "plane")
KIND_RE = re.compile(r"^(box|sphere|cylinder|cone|plane)$")
ID_MAX = 1_000_000
LABEL_MAX = 48
PATH_MAX = 512
MS_DEFAULT = protocol.MS_DEFAULT


class Space3dError(protocol.ProtocolError):
    pass


def check_kind(kind: str) -> str:
    if not isinstance(kind, str) or not KIND_RE.fullmatch(kind):
        raise Space3dError("bad kind")
    return kind


def check_xyz(xyz) -> tuple[float, float, float]:
    if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
        raise Space3dError("bad xyz")
    try:
        x, y, z = float(xyz[0]), float(xyz[1]), float(xyz[2])
    except (TypeError, ValueError):
        raise Space3dError("bad xyz") from None
    if not all(math.isfinite(v) for v in (x, y, z)):
        raise Space3dError("bad xyz")
    if any(abs(v) > 100 for v in (x, y, z)):
        raise Space3dError("xyz")
    return x, y, z


def check_entity_id(eid) -> int:
    try:
        n = int(eid)
    except (TypeError, ValueError):
        raise Space3dError("bad id") from None
    if not 1 <= n <= ID_MAX:
        raise Space3dError("bad id")
    return n


def check_color(rgb) -> tuple[float, float, float]:
    if not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
        raise Space3dError("bad color")
    return protocol.check_color(rgb[0], rgb[1], rgb[2])


def check_opacity(v) -> float:
    try:
        o = float(v)
    except (TypeError, ValueError):
        raise Space3dError("bad opacity") from None
    if not 0.0 <= o <= 1.0:
        raise Space3dError("opacity must be 0..1")
    return o


def check_label(text: str) -> str:
    if not isinstance(text, str):
        raise Space3dError("bad label")
    if "\n" in text or "\r" in text:
        raise Space3dError("label has a newline")
    text = text.strip()
    if len(text) > LABEL_MAX:
        text = text[:LABEL_MAX]
    return text


def check_model_path(path: str) -> str:
    if not isinstance(path, str) or not path.strip():
        raise Space3dError("bad model path")
    path = path.strip()
    if len(path) > PATH_MAX or "\n" in path or "\0" in path:
        raise Space3dError("bad model path")
    if "://" in path:
        raise Space3dError("model path must be local")
    lower = path.lower()
    if not lower.endswith((".usd", ".usda", ".usdc", ".usdz", ".gltf", ".glb")):
        raise Space3dError("model must be usd or gltf")
    return path


def _fmt(v: float) -> str:
    return format(float(v), ".6g")


def encode_status() -> str:
    return "status"


def encode_cursor_move(x, y, z, ms=None) -> str:
    xyz = check_xyz((x, y, z))
    n = protocol.check_ms(ms)
    cmd = f"cursor move {_fmt(xyz[0])} {_fmt(xyz[1])} {_fmt(xyz[2])}"
    return cmd if n is None else f"{cmd} ms {n}"


def encode_spawn(*, kind: str | None = None, model: str | None = None,
                 xyz=None, scale=None, rotation=None, color=None,
                 opacity=None, label: str | None = None) -> str:
    body = {"cmd": "spawn"}
    if kind is not None:
        body["kind"] = check_kind(kind)
    elif model is not None:
        body["model"] = check_model_path(model)
    else:
        raise Space3dError("kind or model")
    if xyz is not None:
        body["xyz"] = list(check_xyz(xyz))
    if scale is not None:
        body["scale"] = list(check_xyz(scale))
    if rotation is not None:
        body["rotation"] = list(check_xyz(rotation))
    if color is not None:
        body["color"] = list(check_color(color))
    if opacity is not None:
        body["opacity"] = check_opacity(opacity)
    if label is not None:
        body["label"] = check_label(label)
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False)


def encode_update(eid, *, xyz=None, scale=None, rotation=None, color=None,
                  opacity=None, label: str | None = None) -> str:
    body = {"cmd": "update", "id": check_entity_id(eid)}
    if xyz is not None:
        body["xyz"] = list(check_xyz(xyz))
    if scale is not None:
        body["scale"] = list(check_xyz(scale))
    if rotation is not None:
        body["rotation"] = list(check_xyz(rotation))
    if color is not None:
        body["color"] = list(check_color(color))
    if opacity is not None:
        body["opacity"] = check_opacity(opacity)
    if label is not None:
        body["label"] = check_label(label)
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False)


def encode_remove(eid) -> str:
    return f"remove {check_entity_id(eid)}"


def encode_list() -> str:
    return "list"


def encode_quit() -> str:
    return "quit"


def unavailable(reason: str = "framespace not installed") -> dict:
    return {"ok": False, "available": False, "reason": reason}


def parse_payload(reply: str | None) -> tuple[bool, object]:
    return protocol.parse_reply(reply)
