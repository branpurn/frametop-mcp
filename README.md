> **Shelved.** This standalone repository preserves the Frametop MCP 1.0 + 1.1
> implementation as a reference. It is currently shelved while exploring a
> vanilla SteamOS / SteamVR approach.

# frametop-mcp

An **opt-in** MCP server so an AI client can see and, with permission, arrange the Frametop desktop, with a floating cursor the wearer can see. It does not start with the desktop. It never starts SteamVR, never owns the 3D mouse, and never runs a shell command the client invented.

This tree is the MCP 1.0 + 1.1 code extracted from a Frametop checkout into its own repository. It does not live inside a Frametop fork. At runtime it talks to installed [Frametop](https://github.com/Frametop/frametop) and, optionally, [FrameSpace](https://github.com/Frametop/framespace) over their public sockets. Those projects are external dependencies, not sibling directories.

The design is in [docs/rfc.md](docs/rfc.md). Together / full-body avatars are future work.

## What it is

- **`ft-aicursor`** — a background OpenVR overlay process (like Frametop's `ft-roompoints`). One diamond reticle and a label pill per connected client, sort order 31 (above Together's 30, below the hands). Listens on `@ft_aicursor`. Idle fade is 30 s by default (`--idle-timeout` / `FT_AICURSOR_IDLE_S`; `0` disables it).
- **`ft-space3d`** — optional FrameSpace bridge. Listens on `@ft_space3d`. Connects to `@framespace_app` when FrameSpace is installed; otherwise it stays up and answers `available: false`. Program name is 10 characters (`pgrep -x`).
- **`ft-mcp`** — a Python MCP server (stdio by default, or Streamable HTTP on loopback). Talks to `@ft_screens`, `@frametop_float`, `@ft_pointer_helper`, `@ft_aicursor`, `@ft_space3d`, and `ft-clip`.
- **`ft-mcp-ctl`** — `revoke` / `allow` / `status`. Revoke hides every AI cursor at once and blocks mutating tools.

## Runtime dependencies

Install and run these separately. This repo does not vendor them and does not look for a sibling fork checkout.

| Project | Role |
| --- | --- |
| [Frametop/frametop](https://github.com/Frametop/frametop) | `@ft_screens`, `@frametop_float`, `@ft_pointer_helper`, `@frametop_relay`, `ft-clip`, SteamVR session |
| [Frametop/framespace](https://github.com/Frametop/framespace) | optional `@framespace_app` for `space3d_*` tools |

Small header-only helpers used to *compile* `ft-aicursor` / `ft-space3d` (socket names, JSON, panel surface math, overlay textures) are copied here under MIT. See [NOTICE.md](NOTICE.md).

## One-command deploy on a Steam Frame

From this checkout, on the Frame (or any SteamOS / SteamVR host with Frametop already installed):

```
./install.sh install   # build ft-aicursor and ft-space3d, install the units, leave HTTP off
./install.sh on        # loopback Streamable HTTP + the cursor (opt-in)
```

`install` copies `frametop-space3d.service` but leaves it off. Start it when FrameSpace is installed:

```
systemctl --user start frametop-space3d
```

Stdio (no listening port) for a local client, with the cursor already installed:

```
./install.sh install
systemctl --user start frametop-aicursor
.venv/bin/python ./ft-mcp
```

Turn it off: `./install.sh off`. Take the units out: `./install.sh uninstall` (or `./uninstall.sh`).

## Transports

**stdio** (default): the MCP client spawns `./ft-mcp`. No socket is bound.

**Streamable HTTP** (opt-in):

```
.venv/bin/python ./ft-mcp --http 127.0.0.1:8765/mcp --init-token
```

`--init-token` writes `~/.config/frametop/mcp-token` (mode 0600) if it is missing. The token is never printed. HTTP refuses to start without a token. Bind host is loopback unless `--host` is passed.

`GET /healthz` is unauthenticated and returns `{"ok": true, "version": "1.1.0"}`. Everything else, including `/mcp`, needs `Authorization: Bearer <token>`.

## Permission tiers

Default: `observe,present,space3d,layout`. `clipboard` and `input` stay off until you pass `--tiers` or set them in `~/.config/frametop/mcp.json`. Space3d tools report `available: false` when FrameSpace is not running; they do not fail the server.

| Tier | Tools |
| --- | --- |
| observe | `status`, `panels`, `windows`, `head_pose`, `capture`, `play_space` |
| present | `cursor_*`, `notice` |
| space3d | `space3d_cursor_move`, `space3d_spawn`, `space3d_update`, `space3d_remove`, `space3d_list` |
| layout | `window_*`, `panel_place`, `panel_pin`, `spin_to`, `app_launch`, `url_open` |
| clipboard | `clipboard_get`, `clipboard_set` |
| input | `panel_click`, `panel_scroll`, `type_text`, `keys` |

`url_open` accepts `http://` and `https://` only. `app_launch` takes a desktop-file name, not a shell line. Mutating a panel glides the AI cursor there in the `acting` state. `panel_click` / `panel_scroll` do **not** steal the 3D mouse: they place the AI cursor and give that panel focus.

### `play_space` (observe)

Standing-universe floor (`y = 0`), Chaperone play-area rectangle (`size_x`, `size_z`, four corners), collision-bound polygon from `~/.config/openvr/config/chaperone_info.vrchap` (or `$FT_CHAPERONE_PATH`), current head pose/facing, and active panel 3D poses from `@ft_screens`. An optional live play-area from `ft-space3d` (`chaperone`) is merged when that helper answers; otherwise the file is enough.

### Space3d spawn (cursor-first)

`space3d_spawn` always glides the 3D cursor to the target first, waits `duration_ms`, then creates the primitive (or a local usd/gltf path when FrameSpace asset support is present). If `xyz` is omitted, placement is inferred: ~0.85 m along level facing, slightly below eye height, `y >= 0.25`, inside the Chaperone polygon with a margin, and clear of active panel boxes. Without FrameSpace, the glide uses `ft-aicursor` `room` and the spawn reports `available: false`.

Kill switch: `./ft-mcp-ctl revoke`, `SIGUSR1`, or the flag file `~/.cache/frametop/mcp-kill`. Audit log: `~/.cache/frametop/mcp-audit.jsonl` (tool name and result, never typed text or clipboard contents).

## Client config (stdio)

Whatever the client, the command is this repo's venv Python running `./ft-mcp` with no extra flags. Example:

```json
{
  "mcpServers": {
    "frametop": {
      "command": "/path/to/frametop-mcp/.venv/bin/python",
      "args": ["/path/to/frametop-mcp/ft-mcp"]
    }
  }
}
```

Streamable HTTP: URL `http://127.0.0.1:8765/mcp` and the bearer token from `~/.config/frametop/mcp-token` (read the file; do not paste it into a ticket).

## Build and tests

Offline, no headset, no Frametop or FrameSpace install:

```
./build.sh                          # probes, tests, ft-space3d; overlay if OpenVR is present
python3 -m venv .venv && .venv/bin/python -m pip install --require-hashes -r requirements-mcp.txt
make test                           # C++ aicursor-test + space3d-test
python3 tests/aicursor_probe.py build/ft-aicursor-probe
python3 tests/space3d_probe.py build/ft-space3d-probe
python3 -m pytest tests             # unittest + install-lib + doc-link tests
python3 -m ruff check frametop_mcp ft-mcp ft-mcp-ctl tests conf/ftipc.py
./scripts/verify.sh                 # the full suite above
```

`space3d-test.cpp` and `test_space3d.py` run a local `SOCK_SEQPACKET` mock. FrameSpace is not required.

## Layout

```
aicursor/            ft-aicursor (protocol.h, world.h, image.h, draw.h)
space3d/             optional FrameSpace bridge (proto.h, client, primitives, world)
frametop_mcp/        the MCP server (chaperone.py, staging.py, playspace.py, space3d.py)
ft-mcp               stdio / HTTP launcher
ft-mcp-ctl           kill switch
docs/rfc.md          design notes
systemd/             user unit templates
conf/                vendored socket names + Python datagram client
together/            vendored JSON reader and panel surface math
screens/             vendored overlay texture helpers (OpenVR overlay build only)
scripts/             install-lib.sh, verify.sh
```
