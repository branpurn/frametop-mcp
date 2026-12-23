# Notice

This repository is a standalone extraction of Frametop MCP 1.0 + 1.1. It is not a fork of [Frametop/frametop](https://github.com/Frametop/frametop).

## License

The MCP server, native helpers, tests, and documentation in this tree are MIT licensed. Upstream Frametop copyright is retained in [LICENSE](LICENSE).

## Vendored compile-time helpers

These files are copied from Frametop (MIT) so this repo can compile without a sibling Frametop checkout. They are not a substitute for running Frametop.

| Path | From |
| --- | --- |
| `conf/ftsock.h` | Frametop abstract datagram socket names and helpers |
| `conf/ftipc.py` | Python client for those sockets |
| `together/net/json.h` | Header-only JSON reader used by the C++ protocols |
| `together/points/surface.h` | Panel surface math (flat / curved / head-pinned) |
| `screens/overlaytex.h` | SteamVR overlay textures without SetOverlayRaw leak |
| `screens/overlaytex.cpp` | same |
| `screens/rendernode.h` | Shared GBM render node |
| `screens/rendernode.cpp` | same |

## External runtime dependencies

Not copied here. Install them from their own repositories:

- [Frametop/frametop](https://github.com/Frametop/frametop) — desktop compositor, 3D mouse, `ft-clip`
- [Frametop/framespace](https://github.com/Frametop/framespace) — optional immersive scene (`@framespace_app`)

Wire formats for `@framespace_app` live in `space3d/proto.h` so this tree can talk to an installed FrameSpace. FrameSpace itself is not vendored.
