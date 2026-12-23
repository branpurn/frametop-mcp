# shellcheck shell=bash
# Sourced by install.sh: write a user unit from its template with @REPO@ filled.
#
#   install_unit TEMPLATE [NAME]   unit in ~/.config/systemd/user (or FT_TEST_UNIT_DIR)
#   enable_units UNIT...           prints the host command that reloads systemd and enables them
#
# FT_TEST_UNIT_DIR moves the unit folder for tests only (a temp directory).
(return 0 2>/dev/null) || { echo "scripts/install-lib.sh is sourced by the installers, not run" >&2; exit 2; }

FT_UNIT_DIR=${FT_TEST_UNIT_DIR:-"$HOME/.config/systemd/user"}
REPO_ROOT=${REPO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}

fill_template() {  # fill_template <file>: print with @REPO@ replaced
  sed "s|@REPO@|$REPO_ROOT|g" "$1"
}

install_unit() {  # install_unit TEMPLATE [NAME]
  local name=${2:-${1##*/}}
  mkdir -p "$FT_UNIT_DIR"
  fill_template "$1" > "$FT_UNIT_DIR/$name"
}

enable_units() {  # enable_units UNIT...: the text of a host command, not run here
  printf '%s' "systemctl --user daemon-reload; systemctl --user enable $*"
}
