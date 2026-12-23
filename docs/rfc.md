# RFC: Frametop MCP 1.1 (floating AI cursor, play space, optional FrameSpace)

Opt-in MCP so an AI client can inspect the Frametop desktop and, with permission, move windows and a **visible** cursor. This is a user-facing co-pilot, not a testbench (which fakes a wearer for development). Nothing here starts with the desktop.

This standalone repository preserves MCP 1.0 + 1.1 as a reference. It is currently **shelved** while exploring a vanilla SteamOS / SteamVR approach. Frametop and FrameSpace are external runtime dependencies ([Frametop/frametop](https://github.com/Frametop/frametop), [Frametop/framespace](https://github.com/Frametop/framespace)), not sibling fork directories.

v1.0 shipped the floating cursor and the observe/present/layout tools. v1.1 adds standing-universe play space, an optional FrameSpace 3D bridge, cursor-first spatial staging, and two `ft-aicursor` polish fixes. It does not change Frametop's screens, float, or pointer programs, and it does not vendor FrameSpace.

## Why

A model that can list panels and float a window still leaves the wearer guessing what it is touching. A small diamond, not a Together disc, that glides to the panel is the whole point of v1.0. Input that types or clicks is a separate, off-by-default tier.

v1.1 is the same idea in the room: the model reads the Chaperone play area, glides a 3D cursor to a comfortable point, then (when FrameSpace is installed) spawns a primitive there.

## Non-goals (v1.1)

- No change to `ft-screens`, the pointer helper's laser, or the input seat.
- No Together room presence, no full-body avatar, no sharing the AI cursor with a room. (Future: a Together peer that *is* the connected client, same accent colour.)
- No FrameSpace core fork. The wire format lives in `space3d/proto.h` so this tree can talk to a FrameSpace install; FrameSpace itself is a separate project.
- No testbench changes. A testbench MCP drives fake hardware; this MCP talks to live Frametop sockets.
- No bind on a public address unless `--host` is passed. No token on stdout.

## Pieces

| Program | Role |
| --- | --- |
| `ft-aicursor` | `VRApplication_Background`. Overlays `frametop.aicursor.<id>` and `.label`, sort order **31**. Socket `@ft_aicursor`. `--idle-timeout` / `FT_AICURSOR_IDLE_S` (default 30, `0` disables). Panel↔room glides interpolate in standing metres. |
| `ft-space3d` | Optional. Socket `@ft_space3d`. Connects to `@framespace_app` (`FT_PROTO_VERSION` 1), opens one `FT_IMMERSIVE` 20 m scene, draws a volumetric cursor and primitives. Starts FrameSpace from `${XDG_DATA_HOME:-~/.local/share}/framespace/bin/framespace` when that binary exists. |
| `ft-mcp` | FastMCP 1.30, stdio or Streamable HTTP. Python deps in `.venv` via `requirements-mcp.txt`. |
| `ft-mcp-ctl` | Revoke / allow. |

Socket names are in `conf/ftsock.h` as `FT_SOCK_AICURSOR` and `FT_SOCK_SPACE3D`. Geometry for a point on a panel reuses `together/points/surface.h` (flat, curved, then composed with a head-pinned overlay's device-relative transform). Pictures go through `screens/overlaytex.h`.

## Protocol (`@ft_aicursor`)

One UTF-8 datagram, a line of words or a JSON object. Replies `ok`, `ok {json}`, or `error REASON`.

```
show ID [LABEL]
hide ID
move ID panel KEY X Y [ms N]
move ID room X Y Z [ms N]
state ID idle|moving|pointing|acting|thinking|waiting
label ID TEXT
color ID R G B
idle SECONDS
kill
unkill
status
quit
```

`--probe` joins no SteamVR; `status` is what would be drawn. Offline tests cover parse, glide, idle fade (including `0` and a mixed panel↔room glide in standing metres), kill, and `--probe`.

## Protocol (`@ft_space3d`)

Same reply shape. Words or JSON:

```
status
chaperone
cursor move X Y Z [ms N]
remove ID
list
quit
{"cmd":"spawn","kind":"box","xyz":[x,y,z],...}
{"cmd":"update","id":N,...}
```

`--probe` does not connect to FrameSpace; standing→scene is identity. A local `SOCK_SEQPACKET` mock covers HELLO / WELCOME / SCENE / `FT_EV_PLACED` / reconnect. USD/glTF model paths are accepted and refused with `asset unavailable` unless asset support is linked.

## Tools and tiers

Default enabled: `observe`, `present`, `space3d`, `layout`. Opt-in: `clipboard`, `input`.

Observe reads `@ft_screens` (`screens`, `get N`), `@frametop_float` (`spotlist`), `@ft_pointer_helper` (`head`). Capture uses grim/spectacle when present, never a `vrserver` preload. `play_space` adds the Chaperone file parser (`frametop_mcp/chaperone.py`) and optional live size/corners from `ft-space3d`.

Layout talks to `@ft_screens` and `@frametop_float` (`place`, `pin`, `spin to`, `float`, `dock`, `launch`). `url_open` is `http`/`https` only; `app_launch` is a desktop-file name.

Space3d talks to `@ft_space3d` when that helper reports `available`. `space3d_spawn` always stages the cursor first (space3d glide, or `ft-aicursor` `room` as fallback). Placement is `frametop_mcp/staging.py`.

Clipboard is `ft-clip`, including KeePassXC's password hint (no share). Input types through `@frametop_relay` (`type`, `kbkey`). Clicks in v1.0 place the AI cursor and `front N`; they do not aim the 3D mouse.

## Security

- HTTP: loopback, bearer token, constant-time compare, `/healthz` only without auth.
- Kill switch hides overlays immediately and rejects mutating tools.
- Audit JSONL: metadata only.

## Future work

- Together: the AI cursor as a room peer (or a distinct mark on `ft-roompoints`' sort order), not a second body until someone asks for it.
- A click injector that does not steal `@ft_pointer_helper`.
- A Frametop Settings toggle, still off by default.
- Linking FrameSpace asset support (`libftspace_asset`) when that library is present on the Frame.
