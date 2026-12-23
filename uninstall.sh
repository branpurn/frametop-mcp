#!/usr/bin/env bash
# Remove Frametop MCP user units and stop the helpers. Does not touch Frametop or FrameSpace.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cursor=frametop-aicursor.service
space3d=frametop-space3d.service
mcp=frametop-mcp.service
units="$cursor $space3d $mcp"
unit_dir=${FT_TEST_UNIT_DIR:-"$HOME/.config/systemd/user"}

systemctl --user disable --now "$mcp" 2>/dev/null || true
systemctl --user stop "$cursor" 2>/dev/null || true
systemctl --user disable --now "$space3d" 2>/dev/null || true
for u in $units; do rm -f "$unit_dir/$u"; done
systemctl --user daemon-reload 2>/dev/null || true
pkill -x ft-aicursor 2>/dev/null || true
pkill -x ft-space3d 2>/dev/null || true
pkill -f "$root/.venv/bin/python $root/ft-mcp" 2>/dev/null || true
echo removed
