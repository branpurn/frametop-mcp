"""@ft_aicursor datagrams: one UTF-8 command, replies ok / ok {json} / error REASON."""
import json
import re

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]{0,31}$")
KEY_RE = re.compile(r"^[!-~]{1,127}$")
STATES = ("idle", "moving", "pointing", "acting", "thinking", "waiting")
LABEL_MAX = 24
MS_MAX = 10000
MS_DEFAULT = 200
SOCK = "ft_aicursor"


class ProtocolError(ValueError):
    pass


def check_id(client_id: str) -> str:
    if not isinstance(client_id, str) or not ID_RE.fullmatch(client_id):
        raise ProtocolError("bad client id")
    return client_id


def check_key(key: str) -> str:
    if not isinstance(key, str) or not KEY_RE.fullmatch(key) or " " in key:
        raise ProtocolError("bad overlay key")
    return key


def check_state(state: str) -> str:
    if state not in STATES:
        raise ProtocolError("bad state")
    return state


def check_panel_xy(x, y) -> tuple[float, float]:
    try:
        xf, yf = float(x), float(y)
    except (TypeError, ValueError):
        raise ProtocolError("bad panel x y") from None
    if not (0.0 <= xf <= 1.0 and 0.0 <= yf <= 1.0):
        raise ProtocolError("panel x y must be 0..1")
    return xf, yf


def check_ms(ms) -> int | None:
    if ms is None:
        return None
    try:
        n = int(ms)
    except (TypeError, ValueError):
        raise ProtocolError("bad ms") from None
    if not 0 <= n <= MS_MAX:
        raise ProtocolError("ms must be 0..10000")
    return n


def check_color(r, g, b) -> tuple[float, float, float]:
    try:
        rgb = (float(r), float(g), float(b))
    except (TypeError, ValueError):
        raise ProtocolError("bad color") from None
    if not all(0.0 <= v <= 1.0 for v in rgb):
        raise ProtocolError("color must be 0..1")
    return rgb


def check_label(text: str) -> str:
    if not isinstance(text, str):
        raise ProtocolError("bad label")
    if "\n" in text or "\r" in text:
        raise ProtocolError("label has a newline")
    text = text.strip()
    if len(text) > LABEL_MAX:
        text = text[:LABEL_MAX]
    return text


def screen_key(panel: int) -> str:
    """ft-screens numbers panels from 1; the overlay is frametop.screen.N."""
    n = int(panel)
    if n < 1:
        raise ProtocolError("bad panel")
    return f"frametop.screen.{n}"


def _fmt(v: float) -> str:
    return format(float(v), ".6g")


def _ms_suffix(ms) -> str:
    n = check_ms(ms)
    return f" ms {n}" if n is not None else ""


def encode_show(client_id: str) -> str:
    return f"show {check_id(client_id)}"


def encode_hide(client_id: str) -> str:
    return f"hide {check_id(client_id)}"


def encode_move_panel(client_id: str, key: str, x, y, ms=None) -> str:
    xf, yf = check_panel_xy(x, y)
    return f"move {check_id(client_id)} panel {check_key(key)} {_fmt(xf)} {_fmt(yf)}{_ms_suffix(ms)}"


def encode_move_room(client_id: str, x, y, z, ms=None) -> str:
    try:
        xyz = (float(x), float(y), float(z))
    except (TypeError, ValueError):
        raise ProtocolError("bad room x y z") from None
    return (f"move {check_id(client_id)} room {_fmt(xyz[0])} {_fmt(xyz[1])} {_fmt(xyz[2])}"
            f"{_ms_suffix(ms)}")


def encode_state(client_id: str, state: str) -> str:
    return f"state {check_id(client_id)} {check_state(state)}"


def encode_label(client_id: str, text: str) -> str:
    return f"label {check_id(client_id)} {check_label(text)}"


def encode_color(client_id: str, r, g, b) -> str:
    rgb = check_color(r, g, b)
    return f"color {check_id(client_id)} {_fmt(rgb[0])} {_fmt(rgb[1])} {_fmt(rgb[2])}"


def encode_kill() -> str:
    return "kill"


def encode_unkill() -> str:
    return "unkill"


def encode_status() -> str:
    return "status"


def encode_quit() -> str:
    return "quit"


def encode_idle(seconds) -> str:
    try:
        s = float(seconds)
    except (TypeError, ValueError):
        raise ProtocolError("bad idle") from None
    if not 0 <= s <= 86400:
        raise ProtocolError("idle must be 0..86400")
    if s == int(s):
        return f"idle {int(s)}"
    return f"idle {_fmt(s)}"


def encode_json(cmd: str, **fields) -> str:
    """JSON alternative: a datagram that starts with {."""
    body = {"cmd": cmd}
    for key, value in fields.items():
        if value is not None:
            body[key] = value
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False)


def parse_reply(text: str | None) -> tuple[bool, object]:
    """(ok, payload). payload is None, parsed JSON, leftover text, or an error reason."""
    if text is None:
        return False, "nobody"
    s = text.strip()
    if s == "ok":
        return True, None
    if s.startswith("ok "):
        rest = s[3:].lstrip()
        if rest[:1] in "{[":
            try:
                return True, json.loads(rest)
            except json.JSONDecodeError:
                return True, rest
        return True, rest
    if s.startswith("error"):
        return False, s[5:].lstrip() or "error"
    return False, s
