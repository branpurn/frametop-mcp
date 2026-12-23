#!/usr/bin/env bash
# Install, turn on or off, or inspect Frametop MCP 1.1: ft-aicursor (the floating
# cursor), optional ft-space3d (FrameSpace 3D bridge), and, optionally, ft-mcp as a
# loopback Streamable HTTP service (README.md). Opt-in: nothing in the desktop
# session starts these. Frametop and FrameSpace are external runtime installs.
# Usage: ./install.sh install|uninstall    # install leaves HTTP off; space3d unit installed, not enabled
#        ./install.sh on|off               # HTTP on loopback, and the cursor with it
#        ./install.sh restart|status|log [lines]
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export REPO_ROOT=$root
# shellcheck disable=SC1091
. "$root/scripts/install-lib.sh"
cursor=frametop-aicursor.service
space3d=frametop-space3d.service
mcp=frametop-mcp.service
units="$cursor $space3d $mcp"

states="for u in $units; do echo \"\$u: \$(systemctl --user is-active \$u)\"; done"

run_host() {
  bash -c "$1"
}

case ${1:-status} in
  install)
    "$root/build.sh"
    python3 -m venv "$root/.venv"
    "$root/.venv/bin/python" -m pip install -q --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes -r "$root/requirements-mcp.txt"
    install_unit "$root/systemd/ft-aicursor.service" "$cursor"
    install_unit "$root/systemd/ft-space3d.service" "$space3d"
    install_unit "$root/systemd/ft-mcp.service" "$mcp"
    run_host "systemctl --user daemon-reload; systemctl --user try-restart $cursor 2>/dev/null || true
echo \"Frametop MCP 1.1: installed, \$(systemctl --user is-enabled --quiet $mcp 2>/dev/null && echo on || echo 'off (./install.sh on)'); space3d \$(systemctl --user is-enabled --quiet $space3d 2>/dev/null && echo on || echo off)\"" ;;
  uninstall)
    exec "$root/uninstall.sh" ;;
  on) run_host "systemctl --user enable --now $mcp; $states" ;;
  off) run_host "systemctl --user disable --now $mcp; systemctl --user stop $cursor 2>/dev/null; $states" ;;
  restart) run_host "systemctl --user restart $mcp; $states" ;;
  status) run_host "$states; journalctl --user -u $mcp --no-pager -o cat -n 4" || true ;;
  log) run_host "journalctl --user $(printf -- '-u %s ' $units)--no-pager -o short -n ${2:-30}" ;;
  *) echo "usage: $0 install|uninstall|on|off|restart|status|log [lines]" >&2; exit 2 ;;
esac
