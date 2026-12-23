"""FastMCP tools. additionalProperties is forced off; unknown keys never reach I/O."""
from __future__ import annotations

import asyncio
import base64
import json
from typing import Annotated, Literal

import jsonschema
from pydantic import Field

from . import __version__, protocol
from . import playspace as playspace_mod
from . import space3d as space3d_proto
from . import staging
from .audit import AuditLog, extra_for
from .backend import FrametopBackend
from .config import DEFAULT_TIERS
from .permissions import LAYOUT_CURSOR, TOOL_TIER, KillSwitch, deny_reason
from .sdk import load as load_mcp
from .urls import validate as validate_url

load_mcp()
from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.server.fastmcp.exceptions import ToolError  # noqa: E402
from mcp.types import CallToolResult, ImageContent, TextContent  # noqa: E402

Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
PanelN = Annotated[int, Field(strict=True, ge=1, le=1024)]
Ms = Annotated[int, Field(strict=True, ge=0, le=protocol.MS_MAX)]
ClientId = Annotated[str, Field(strict=True, pattern=protocol.ID_RE.pattern)]
OverlayKey = Annotated[str, Field(strict=True, pattern=r"^[!-~]{1,127}$")]
LabelText = Annotated[str, Field(strict=True, min_length=1, max_length=protocol.LABEL_MAX)]
TypedText = Annotated[str, Field(strict=True, min_length=1, max_length=2000)]
ClipText = Annotated[str, Field(strict=True, min_length=1, max_length=1_048_576)]
KeyCombo = Annotated[str, Field(strict=True, max_length=64,
                                pattern=r"^[A-Za-z0-9_]+(\+[A-Za-z0-9_]+){0,5}$")]
AppName = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9._-]+(\.desktop)?$")]
UrlText = Annotated[str, Field(strict=True, min_length=1, max_length=2048)]
NoticeTitle = Annotated[str, Field(strict=True, min_length=1, max_length=80)]
NoticeDetail = Annotated[str, Field(strict=True, max_length=160)]
StateName = Literal["idle", "moving", "pointing", "acting", "thinking", "waiting"]
PinWhere = Literal["left", "right", "head", "dashboard", "none"]
MouseButton = Literal["left", "right", "middle"]
Room = tuple[Number, Number, Number]
Primitive = Literal["box", "sphere", "cylinder", "cone", "plane"]
Rgb = tuple[Number, Number, Number]
EntityId = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
Opacity = Annotated[float, Field(strict=True, ge=0, le=1)]
ModelPath = Annotated[str, Field(strict=True, min_length=1, max_length=512)]

# linux/input-event-codes.h names the keys tool sends as kbkey, never a shell.
EVDEV = {
    "esc": 1, "escape": 1,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "minus": 12, "equal": 13, "backspace": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "enter": 28, "return": 28,
    "ctrl": 29, "control": 29, "controlleft": 29,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    "shift": 42, "shiftleft": 42,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    "comma": 51, "period": 52, "slash": 53, "shiftright": 54,
    "alt": 56, "altleft": 56, "space": 57,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64, "f7": 65, "f8": 66, "f9": 67, "f10": 68,
    "f11": 87, "f12": 88,
    "controlright": 97, "altgr": 100, "altright": 100,
    "home": 102, "up": 103, "pageup": 104, "left": 105, "right": 106,
    "end": 107, "down": 108, "pagedown": 109, "insert": 110, "delete": 111,
    "meta": 125, "super": 125, "win": 125, "metaleft": 125, "metaright": 126,
}


class FrametopMCP(FastMCP):
    async def list_tools(self):
        tools = await super().list_tools()
        for tool in tools:
            tool.inputSchema = dict(tool.inputSchema, additionalProperties=False)
        return tools

    async def call_tool(self, name, arguments):
        try:
            tools = {tool.name: tool for tool in await self.list_tools()}
            if name not in tools:
                raise ValueError(f"unknown tool: {name}")
            jsonschema.validate(arguments, tools[name].inputSchema)
            return await super().call_tool(name, arguments)
        except (ValueError, jsonschema.ValidationError, ToolError, protocol.ProtocolError) as error:
            return CallToolResult(content=[TextContent(type="text", text=str(error))], isError=True)


def result(data: dict) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(data, allow_nan=False))],
                          structuredContent=data, isError=False)


def _notice_text(text: str, limit: int) -> str:
    cleaned = text.replace("|", " ").replace("\n", " ").replace("\r", " ").strip()
    return cleaned[:limit]


def _parse_screens(reply: str | None) -> dict | None:
    if not reply:
        return None
    words = reply.split()
    if len(words) < 2 or words[0] != "ok":
        return None
    try:
        count = int(words[1])
    except ValueError:
        return None
    panels = []
    for token in words[2:]:
        try:
            idx_s, rest = token.split(":", 1)
            size_s, metres_s = rest.rsplit(":", 1)
            w_s, h_s = size_s.split("x", 1)
            panels.append({"index": int(idx_s), "width_px": int(w_s), "height_px": int(h_s),
                           "metres": float(metres_s)})
        except ValueError:
            continue
    return {"count": count, "panels": panels}


def _parse_get(reply: str | None, index: int) -> dict | None:
    if not reply:
        return None
    words = reply.split()
    if len(words) < 17 or words[0] != "ok":
        return None
    try:
        nums = [float(w) for w in words[1:16]]
    except ValueError:
        return None
    pin = words[16]
    matrix = []
    if len(words) > 17:
        try:
            matrix = [float(w) for w in words[17:]]
        except ValueError:
            matrix = []
    return {
        "index": index, "x": nums[0], "y": nums[1], "z": nums[2],
        "xx": nums[3], "xy": nums[4], "xz": nums[5],
        "yx": nums[6], "yy": nums[7], "yz": nums[8],
        "zx": nums[9], "zy": nums[10], "zz": nums[11],
        "width": nums[12], "height": nums[13], "curve": nums[14],
        "pin": pin, "matrix": matrix, "key": protocol.screen_key(index),
    }


def _parse_head(reply: str | None) -> dict | None:
    ok, payload = protocol.parse_reply(reply)
    if not ok or not isinstance(payload, str):
        return None
    parts = payload.split()
    try:
        nums = [float(p) for p in parts]
    except (TypeError, ValueError):
        return None
    if len(nums) < 4:
        return None
    out = {"x": nums[0], "y": nums[1], "z": nums[2], "yaw": nums[3]}
    if len(nums) >= 5:
        out["pitch"] = nums[4]
    return out


def _parse_worn(reply: str | None) -> dict | None:
    if not reply or not reply.startswith("ok"):
        return None
    words = reply.split()[1:]
    return {"gaze_on": "on" in words, "worn": "worn" in words, "away": "away" in words}


def _key_code(name: str) -> int:
    code = EVDEV.get(name.lower())
    if code is None:
        raise ToolError("unknown key")
    return code


def create_server(backend: FrametopBackend, *,
                  tiers: tuple[str, ...] = DEFAULT_TIERS,
                  client_id: str = "mcp",
                  client_label: str = "AI",
                  kill: KillSwitch | None = None,
                  audit: AuditLog | None = None,
                  host: str = "127.0.0.1",
                  port: int = 8000,
                  streamable_http_path: str = "/mcp",
                  idle_timeout_s: float = 30.0) -> FrametopMCP:
    kill = kill or KillSwitch()
    audit = audit or AuditLog()
    enabled = frozenset(tiers)
    # FastMCP 1.30 takes host/port on the constructor in some builds, settings in others.
    try:
        server = FrametopMCP("frametop", host=host, port=port,
                             streamable_http_path=streamable_http_path)
    except TypeError:
        server = FrametopMCP("frametop")
        if hasattr(server, "settings"):
            server.settings.host = host
            server.settings.port = port
            if hasattr(server.settings, "streamable_http_path"):
                server.settings.streamable_http_path = streamable_http_path
    idle_sent = False

    async def gate(name: str) -> None:
        nonlocal idle_sent
        if not idle_sent:
            idle_sent = True
            await backend.aicursor_ask(protocol.encode_idle(idle_timeout_s))
        reason = deny_reason(name, enabled, kill.revoked())
        if reason == "revoked":
            await backend.cursor_kill()
            audit.write(name, False, error="revoked")
            raise ToolError("revoked")
        if reason:
            audit.write(name, False, error=reason)
            raise ToolError(reason)

    async def finish(name: str, data: dict, arguments: dict | None = None) -> CallToolResult:
        extra = extra_for(name, arguments)
        if name == "clipboard_get" and data.get("ok") and isinstance(data.get("text"), str):
            extra = {"n": len(data["text"])}
        audit.write(name, True, extra=extra)
        return result(data)

    async def fail(name: str, error: str, arguments: dict | None = None) -> None:
        audit.write(name, False, error=error, extra=extra_for(name, arguments))
        raise ToolError(error)

    async def glide(panel: int | None, x: float = 0.5, y: float = 0.5) -> None:
        key = protocol.screen_key(panel) if panel else None
        await backend.show_acting(client_id, key, x, y, client_label)

    async def window_panel(window_id: str) -> int | None:
        reply = await backend.float_ask("spotlist")
        ok, payload = protocol.parse_reply(reply)
        entries = payload if isinstance(payload, list) else None
        if not isinstance(entries, list):
            return None
        for entry in entries:
            if isinstance(entry, dict) and str(entry.get("id")) == window_id:
                panel = entry.get("panel")
                return int(panel) if isinstance(panel, int) and panel >= 1 else None
        return None

    def register(name: str, func):
        if TOOL_TIER[name] in enabled:
            server.tool(name=name)(func)

    async def status_tool() -> CallToolResult:
        """Worn/head, screens, AI cursor, kill flag and enabled tiers. No secrets."""
        await gate("status")
        extra = await backend.status()
        gaze = await backend.pointer_ask("gaze ? headset")
        head = _parse_head(await backend.pointer_ask("head"))
        if head is None:
            head = _parse_head(await backend.screens_ask("head"))
        screens = await backend.screens_ask("state")
        aic = await backend.aicursor_ask(protocol.encode_status())
        aic_ok, aic_payload = protocol.parse_reply(aic)
        data = {
            "ok": True, "version": __version__, "tiers": list(tiers), "revoked": kill.revoked(),
            "worn": _parse_worn(gaze), "head": head,
            "screens": screens, "aicursor": {"ok": aic_ok, "payload": aic_payload},
        }
        if isinstance(extra, dict):
            for key, value in extra.items():
                data.setdefault(key, value)
        return await finish("status", data)

    async def panels_tool() -> CallToolResult:
        """ft-screens `screens` and `get N`, plus pointer overlay keys if it answers."""
        await gate("panels")
        listing = _parse_screens(await backend.screens_ask("screens"))
        if listing is None:
            await fail("panels", "nobody")
        panels = []
        for item in listing["panels"]:
            got = _parse_get(await backend.screens_ask(f"get {item['index']}"), item["index"])
            row = dict(item)
            if got:
                row.update(got)
            panels.append(row)
        overlays = await backend.pointer_ask("overlays")
        extra_keys = []
        ok, payload = protocol.parse_reply(overlays)
        blob = payload if ok else None
        if isinstance(blob, str) and blob.lstrip().startswith("{"):
            try:
                blob = json.loads(blob)
            except json.JSONDecodeError:
                blob = None
        if isinstance(blob, dict):
            for entry in blob.get("list") or []:
                if isinstance(entry, dict) and isinstance(entry.get("key"), str):
                    extra_keys.append(entry)
        return await finish("panels", {"ok": True, "count": listing["count"], "panels": panels,
                                       "overlays": extra_keys})

    async def windows_tool() -> CallToolResult:
        """ft-floatd spotlist: every app window, its title and panel."""
        await gate("windows")
        reply = await backend.float_ask("spotlist")
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("windows", str(payload))
        if not isinstance(payload, list):
            await fail("windows", "bad spotlist")
        return await finish("windows", {"ok": True, "windows": payload})

    async def head_pose_tool() -> CallToolResult:
        """Head in the standing universe: pointer `head`, else screens `head`."""
        await gate("head_pose")
        head = _parse_head(await backend.pointer_ask("head"))
        source = "pointer"
        if head is None:
            head = _parse_head(await backend.screens_ask("head"))
            source = "screens"
        if head is None:
            await fail("head_pose", "no head pose")
        head.update({"ok": True, "source": source})
        return await finish("head_pose", head)

    async def capture_tool(panel: OverlayKey | None = None) -> CallToolResult:
        """Desktop PNG via grim/spectacle. Not SteamVR's compositor."""
        await gate("capture")
        image, error = await backend.capture_panel(panel)
        if image is None:
            await fail("capture", error)
        data = {"ok": True, "bytes": len(image), "mime": "image/png"}
        reply = await finish("capture", data)
        reply.content.append(ImageContent(type="image", mimeType="image/png",
                                          data=base64.b64encode(image).decode("ascii")))
        return reply

    async def cursor_show_tool(client_id: ClientId = "mcp",
                               label: LabelText = "AI") -> CallToolResult:
        """Show this client's AI cursor and set its label."""
        await gate("cursor_show")
        show = await backend.aicursor_ask(protocol.encode_show(client_id))
        await backend.aicursor_ask(protocol.encode_label(client_id, label))
        ok, payload = protocol.parse_reply(show)
        if not ok and payload != "nobody":
            await fail("cursor_show", str(payload))
        return await finish("cursor_show", {"ok": True, "id": client_id, "nobody": show is None})

    async def cursor_hide_tool(client_id: ClientId = "mcp") -> CallToolResult:
        """Hide this client's AI cursor."""
        await gate("cursor_hide")
        reply = await backend.aicursor_ask(protocol.encode_hide(client_id))
        ok, payload = protocol.parse_reply(reply)
        if not ok and payload != "nobody":
            await fail("cursor_hide", str(payload))
        return await finish("cursor_hide", {"ok": True, "id": client_id, "nobody": reply is None})

    async def cursor_move_tool(client_id: ClientId = "mcp", panel: OverlayKey | None = None,
                               x: Number | None = None, y: Number | None = None,
                               room: Room | None = None,
                               duration_ms: Ms = protocol.MS_DEFAULT) -> CallToolResult:
        """Move on a panel (x,y in 0..1) or in the room. Exactly one of those."""
        await gate("cursor_move")
        panel_move = panel is not None and x is not None and y is not None
        room_move = room is not None
        if panel_move == room_move:
            await fail("cursor_move", "exactly one of panel+x+y or room")
        if panel_move:
            cmd = protocol.encode_move_panel(client_id, panel, x, y, duration_ms)
        else:
            cmd = protocol.encode_move_room(client_id, room[0], room[1], room[2], duration_ms)
        reply = await backend.aicursor_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok and payload != "nobody":
            await fail("cursor_move", str(payload))
        return await finish("cursor_move", {"ok": True, "id": client_id, "nobody": reply is None})

    async def cursor_point_tool(client_id: ClientId, panel: OverlayKey, x: Number, y: Number,
                                duration_ms: Ms = protocol.MS_DEFAULT) -> CallToolResult:
        """Glide to panel x,y and set state pointing."""
        await gate("cursor_point")
        move = protocol.encode_move_panel(client_id, panel, x, y, duration_ms)
        reply = await backend.aicursor_ask(move)
        await backend.aicursor_ask(protocol.encode_state(client_id, "pointing"))
        ok, payload = protocol.parse_reply(reply)
        if not ok and payload != "nobody":
            await fail("cursor_point", str(payload))
        return await finish("cursor_point", {"ok": True, "id": client_id, "nobody": reply is None})

    async def cursor_state_tool(client_id: ClientId = "mcp",
                                state: StateName = "idle") -> CallToolResult:
        """idle | moving | pointing | acting | thinking | waiting."""
        await gate("cursor_state")
        reply = await backend.aicursor_ask(protocol.encode_state(client_id, state))
        ok, payload = protocol.parse_reply(reply)
        if not ok and payload != "nobody":
            await fail("cursor_state", str(payload))
        return await finish("cursor_state", {"ok": True, "id": client_id, "state": state})

    async def cursor_label_tool(client_id: ClientId = "mcp",
                                label: LabelText = "AI") -> CallToolResult:
        """Set the AI cursor's label (max 24, no newlines)."""
        await gate("cursor_label")
        reply = await backend.aicursor_ask(protocol.encode_label(client_id, label))
        ok, payload = protocol.parse_reply(reply)
        if not ok and payload != "nobody":
            await fail("cursor_label", str(payload))
        return await finish("cursor_label", {"ok": True, "id": client_id})

    async def notice_tool(seconds: Number, title: NoticeTitle,
                          detail: NoticeDetail | None = None) -> CallToolResult:
        """A pill in the wearer's view. seconds=0 turns it off. 0.5..120 otherwise."""
        await gate("notice")
        if seconds == 0:
            cmd = "notice off"
        elif not 0.5 <= float(seconds) <= 120:
            await fail("notice", "seconds 0.5..120 (or 0 to clear)")
        else:
            title_s = _notice_text(title, 80)
            if not title_s:
                await fail("notice", "empty title")
            if detail:
                cmd = f"notice {float(seconds):g} {title_s}|{_notice_text(detail, 160)}"
            else:
                cmd = f"notice {float(seconds):g} {title_s}"
        reply = await backend.screens_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("notice", str(payload))
        return await finish("notice", {"ok": True})

    async def mutate_window(name: str, cmd: str, window_id: str) -> CallToolResult:
        await gate(name)
        if name in LAYOUT_CURSOR:
            panel = await window_panel(window_id)
            await glide(panel)
        reply = await backend.float_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail(name, str(payload))
        return await finish(name, {"ok": True, "id": window_id})

    async def window_float_tool(window_id: str) -> CallToolResult:
        """Float this window off the desktop screens."""
        return await mutate_window("window_float", f"float {window_id}", window_id)

    async def window_dock_tool(window_id: str) -> CallToolResult:
        """Dock this floating window back onto a screen."""
        return await mutate_window("window_dock", f"dock {window_id}", window_id)

    async def window_activate_tool(window_id: str) -> CallToolResult:
        """Make this window KWin's active one."""
        return await mutate_window("window_activate", f"activate {window_id}", window_id)

    async def window_close_tool(window_id: str) -> CallToolResult:
        """Close this window."""
        await gate("window_close")
        reply = await backend.float_ask(f"close {window_id}")
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("window_close", str(payload))
        return await finish("window_close", {"ok": True, "id": window_id})

    async def window_resize_tool(panel: PanelN, width: Annotated[int, Field(strict=True, ge=320, le=8192)],
                                 height: Annotated[int, Field(strict=True, ge=200, le=8192)]) -> CallToolResult:
        """Resize the floating window on panel N: float `resize N W H`."""
        await gate("window_resize")
        await glide(panel)
        reply = await backend.float_ask(f"resize {panel} {width} {height}")
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("window_resize", str(payload))
        return await finish("window_resize", {"ok": True, "panel": panel})

    async def panel_place_tool(panel: PanelN, x: Number, y: Number, z: Number,
                               yaw: Number, pitch: Number, roll: Number) -> CallToolResult:
        """Place panel N in the standing universe."""
        await gate("panel_place")
        await glide(panel)
        cmd = (f"place {panel} {x:g} {y:g} {z:g} {yaw:g} {pitch:g} {roll:g}")
        reply = await backend.screens_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("panel_place", str(payload))
        return await finish("panel_place", {"ok": True, "panel": panel})

    async def panel_pin_tool(panel: PanelN, where: PinWhere) -> CallToolResult:
        """Pin panel N to left|right|head|dashboard, or unpin (none)."""
        await gate("panel_pin")
        await glide(panel)
        cmd = f"unpin {panel}" if where == "none" else f"pin {panel} {where}"
        reply = await backend.screens_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("panel_pin", str(payload))
        return await finish("panel_pin", {"ok": True, "panel": panel, "where": where})

    async def spin_to_tool(panel: PanelN) -> CallToolResult:
        """Turn the ring so panel N comes straight ahead."""
        await gate("spin_to")
        await glide(panel)
        reply = await backend.screens_ask(f"spin to {panel}")
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("spin_to", str(payload))
        return await finish("spin_to", {"ok": True, "panel": panel, "turned": payload})

    async def app_launch_tool(app: AppName) -> CallToolResult:
        """Start a .desktop file through ft-floatd. No shell."""
        await gate("app_launch")
        desktop = app if app.endswith(".desktop") else app + ".desktop"
        reply = await backend.launch_app(desktop)
        if not isinstance(reply, str) or not (reply == "ok" or reply.startswith("ok")):
            await fail("app_launch", reply or "error")
        return await finish("app_launch", {"ok": True, "app": desktop})

    async def url_open_tool(url: UrlText) -> CallToolResult:
        """Open an http(s) URL with xdg-open. No userinfo, no other schemes."""
        await gate("url_open")
        try:
            url = validate_url(url)
        except ValueError as error:
            await fail("url_open", str(error), {"url": url})
        reply = await backend.open_url(url)
        if reply != "ok":
            await fail("url_open", reply, {"url": url})
        return await finish("url_open", {"ok": True}, {"url": url})

    async def clipboard_get_tool() -> CallToolResult:
        """Desktop clipboard text. Audit log records length only."""
        await gate("clipboard_get")
        text, error = await backend.clip_get()
        if error != "ok":
            await fail("clipboard_get", error)
        return await finish("clipboard_get", {"ok": True, "text": text or ""})

    async def clipboard_set_tool(text: ClipText) -> CallToolResult:
        """Set the desktop clipboard. Audit log records length only."""
        await gate("clipboard_set")
        error = await backend.clip_set(text)
        if error != "ok":
            await fail("clipboard_set", error, {"text": text})
        return await finish("clipboard_set", {"ok": True, "n": len(text)}, {"text": text})

    async def type_text_tool(text: TypedText) -> CallToolResult:
        """Type printable text where typing goes (the relay). Audit logs length only."""
        await gate("type_text")
        if not text.isprintable():
            await fail("type_text", "not printable", {"text": text})
        reply = await backend.relay_ask("type " + text)
        if reply is None:
            await fail("type_text", "nobody", {"text": text})
        return await finish("type_text", {"ok": True, "n": len(text)}, {"text": text})

    async def keys_tool(keys: Annotated[list[KeyCombo], Field(min_length=1, max_length=20)]) -> CallToolResult:
        """Press each combo (ctrl+l, enter). Mapped to evdev; never a shell. Audit logs count only."""
        await gate("keys")
        for combo in keys:
            parts = combo.split("+")
            codes = [_key_code(part) for part in parts]
            if len(codes) == 1:
                await backend.relay_ask(f"kbkey {codes[0]} 1")
                await backend.relay_ask(f"kbkey {codes[0]} 0")
            else:
                *mods, key = codes
                for mod in mods:
                    await backend.relay_ask(f"kbkey {mod} 1")
                await backend.relay_ask(f"kbkey {key} 1")
                await backend.relay_ask(f"kbkey {key} 0")
                for mod in reversed(mods):
                    await backend.relay_ask(f"kbkey {mod} 0")
        return await finish("keys", {"ok": True, "n": len(keys)}, {"keys": keys})

    click_reason = "cursor placed; click injector deferred (does not steal the 3D mouse)"

    async def panel_click_tool(panel: PanelN, x: Number, y: Number,
                               button: MouseButton = "left") -> CallToolResult:
        """Glide the AI cursor and front the panel. Does not steal the 3D mouse (no aimat/btn)."""
        await gate("panel_click")
        protocol.check_panel_xy(x, y)
        await glide(panel, x, y)
        await backend.screens_ask(f"front {panel}")
        data = {"ok": True, "clicked": False, "reason": click_reason, "panel": panel,
                "button": button}
        return await finish("panel_click", data)

    async def panel_scroll_tool(panel: PanelN, x: Number, y: Number,
                                notches: Annotated[int, Field(strict=True, ge=-50, le=50)],
                                horizontal: bool = False) -> CallToolResult:
        """Glide the AI cursor and front the panel. Does not steal the 3D mouse."""
        await gate("panel_scroll")
        protocol.check_panel_xy(x, y)
        await glide(panel, x, y)
        await backend.screens_ask(f"front {panel}")
        data = {"ok": True, "scrolled": False, "reason": click_reason, "panel": panel,
                "notches": notches, "horizontal": horizontal}
        return await finish("panel_scroll", data)

    async def collect_play() -> dict:
        head = _parse_head(await backend.pointer_ask("head"))
        if head is None:
            head = _parse_head(await backend.screens_ask("head"))
        listing = _parse_screens(await backend.screens_ask("screens"))
        panels = []
        if listing:
            for item in listing["panels"]:
                got = _parse_get(await backend.screens_ask(f"get {item['index']}"), item["index"])
                row = dict(item)
                if got:
                    row.update(got)
                panels.append(row)
        live_ok, live_payload = protocol.parse_reply(await backend.space3d_ask("chaperone"))
        live = live_payload if live_ok and isinstance(live_payload, dict) else None
        data = playspace_mod.merge_live(playspace_mod.from_file(), live)
        data["head"] = playspace_mod.facing_from_head(head)
        data["panels"] = panels
        return data

    async def space3d_status() -> tuple[bool, dict | None]:
        ok, payload = protocol.parse_reply(await backend.space3d_ask(space3d_proto.encode_status()))
        body = payload if isinstance(payload, dict) else None
        up = bool(ok and body and body.get("available"))
        return up, body

    async def stage_cursor(xyz, duration_ms: int, who: str) -> tuple[dict, bool]:
        play = await collect_play()
        placed = staging.resolve_placement(xyz, play.get("head"), play.get("polygon"), play.get("panels"))
        pos = placed["xyz"]
        up, _ = await space3d_status()
        if up:
            await backend.space3d_ask(space3d_proto.encode_cursor_move(pos[0], pos[1], pos[2], duration_ms))
        else:
            await backend.show_acting(who, None, 0.5, 0.5, client_label, duration_ms)
            await backend.aicursor_ask(protocol.encode_move_room(who, pos[0], pos[1], pos[2], duration_ms))
        if duration_ms:
            await asyncio.sleep(duration_ms / 1000.0)
        placed["cursor"] = "space3d" if up else "aicursor"
        return placed, up

    async def play_space_tool() -> CallToolResult:
        """Standing-universe play space: floor, chaperone rectangle, head, panel poses."""
        await gate("play_space")
        data = await collect_play()
        data.setdefault("ok", True)
        data["version"] = __version__
        return await finish("play_space", data)

    async def space3d_cursor_move_tool(x: Number, y: Number, z: Number,
                                       duration_ms: Ms = protocol.MS_DEFAULT,
                                       client_id: ClientId = "mcp") -> CallToolResult:
        """Glide the 3D cursor in standing-space metres. Falls back to ft-aicursor room."""
        await gate("space3d_cursor_move")
        up, _ = await space3d_status()
        if up:
            reply = await backend.space3d_ask(space3d_proto.encode_cursor_move(x, y, z, duration_ms))
            ok, payload = protocol.parse_reply(reply)
            if not ok:
                await fail("space3d_cursor_move", str(payload))
            body = payload if isinstance(payload, dict) else {"ok": True, "xyz": [x, y, z]}
            body["available"] = True
            return await finish("space3d_cursor_move", body)
        await backend.aicursor_ask(protocol.encode_move_room(client_id, x, y, z, duration_ms))
        return await finish("space3d_cursor_move",
                            {"ok": True, "available": False, "fallback": "aicursor", "xyz": [x, y, z]})

    async def space3d_spawn_tool(kind: Primitive | None = None, model: ModelPath | None = None,
                                 xyz: Room | None = None, scale: Room | None = None,
                                 rotation: Room | None = None, color: Rgb | None = None,
                                 opacity: Opacity | None = None, label: LabelText | None = None,
                                 duration_ms: Ms = protocol.MS_DEFAULT,
                                 client_id: ClientId = "mcp") -> CallToolResult:
        """Glide the 3D cursor to the spot, then spawn a primitive or a local usd/gltf model."""
        await gate("space3d_spawn")
        if (kind is None) == (model is None):
            await fail("space3d_spawn", "exactly one of kind or model")
        placed, up = await stage_cursor(xyz, duration_ms, client_id)
        pos = placed["xyz"]
        if not up:
            data = {"ok": True, "available": False, "spawned": False,
                    "xyz": pos, "staging": placed, "reason": "framespace not installed"}
            return await finish("space3d_spawn", data)
        cmd = space3d_proto.encode_spawn(kind=kind, model=model, xyz=pos, scale=scale,
                                         rotation=rotation, color=color, opacity=opacity, label=label)
        reply = await backend.space3d_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("space3d_spawn", str(payload))
        body = payload if isinstance(payload, dict) else {"ok": True}
        body["available"] = True
        body["spawned"] = True
        body["xyz"] = pos
        body["staging"] = placed
        return await finish("space3d_spawn", body)

    async def space3d_update_tool(id: EntityId, xyz: Room | None = None, scale: Room | None = None,
                                  rotation: Room | None = None, color: Rgb | None = None,
                                  opacity: Opacity | None = None,
                                  label: LabelText | None = None) -> CallToolResult:
        """Move, rotate, scale, recolor or fade a spawned 3D entity."""
        await gate("space3d_update")
        up, _ = await space3d_status()
        if not up:
            return await finish("space3d_update", space3d_proto.unavailable())
        cmd = space3d_proto.encode_update(id, xyz=xyz, scale=scale, rotation=rotation,
                                          color=color, opacity=opacity, label=label)
        reply = await backend.space3d_ask(cmd)
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("space3d_update", str(payload))
        body = payload if isinstance(payload, dict) else {"ok": True, "id": id}
        body["available"] = True
        return await finish("space3d_update", body)

    async def space3d_remove_tool(id: EntityId) -> CallToolResult:
        """Remove a spawned 3D entity."""
        await gate("space3d_remove")
        up, _ = await space3d_status()
        if not up:
            return await finish("space3d_remove", space3d_proto.unavailable())
        reply = await backend.space3d_ask(space3d_proto.encode_remove(id))
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("space3d_remove", str(payload))
        return await finish("space3d_remove", {"ok": True, "id": id, "available": True})

    async def space3d_list_tool() -> CallToolResult:
        """List spawned 3D entities. Empty and available=false when FrameSpace is down."""
        await gate("space3d_list")
        up, _ = await space3d_status()
        if not up:
            return await finish("space3d_list", {**space3d_proto.unavailable(), "entities": []})
        reply = await backend.space3d_ask(space3d_proto.encode_list())
        ok, payload = protocol.parse_reply(reply)
        if not ok:
            await fail("space3d_list", str(payload))
        body = payload if isinstance(payload, dict) else {"ok": True, "entities": []}
        body["available"] = True
        return await finish("space3d_list", body)

    register("status", status_tool)
    register("panels", panels_tool)
    register("windows", windows_tool)
    register("head_pose", head_pose_tool)
    register("capture", capture_tool)
    register("cursor_show", cursor_show_tool)
    register("cursor_hide", cursor_hide_tool)
    register("cursor_move", cursor_move_tool)
    register("cursor_point", cursor_point_tool)
    register("cursor_state", cursor_state_tool)
    register("cursor_label", cursor_label_tool)
    register("notice", notice_tool)
    register("window_float", window_float_tool)
    register("window_dock", window_dock_tool)
    register("window_activate", window_activate_tool)
    register("window_close", window_close_tool)
    register("window_resize", window_resize_tool)
    register("panel_place", panel_place_tool)
    register("panel_pin", panel_pin_tool)
    register("spin_to", spin_to_tool)
    register("app_launch", app_launch_tool)
    register("url_open", url_open_tool)
    register("clipboard_get", clipboard_get_tool)
    register("clipboard_set", clipboard_set_tool)
    register("type_text", type_text_tool)
    register("keys", keys_tool)
    register("panel_click", panel_click_tool)
    register("panel_scroll", panel_scroll_tool)
    register("play_space", play_space_tool)
    register("space3d_cursor_move", space3d_cursor_move_tool)
    register("space3d_spawn", space3d_spawn_tool)
    register("space3d_update", space3d_update_tool)
    register("space3d_remove", space3d_remove_tool)
    register("space3d_list", space3d_list_tool)
    return server
