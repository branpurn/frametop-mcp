#!/usr/bin/env bash
# Full offline verification: ruff, pytest, C++ tests, --probe scripts, install-lib, doc links.
# No headset, no Frametop, no FrameSpace.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"

echo "== ruff =="
python3 -m ruff check frametop_mcp ft-mcp ft-mcp-ctl tests conf/ftipc.py

echo "== C++ tests and probes =="
make -C "$root" test
python3 tests/aicursor_probe.py "$root/build/ft-aicursor-probe"
python3 tests/space3d_probe.py "$root/build/ft-space3d-probe"

echo "== pytest =="
python3 -m pytest tests -q

echo "verify: ok"
