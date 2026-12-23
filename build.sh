#!/usr/bin/env bash
# Build the floating AI cursor and the optional FrameSpace bridge (README.md)
# in this standalone checkout. No Frametop sibling directory, no container.
#
#   build/ft-aicursor-probe   protocol only (no SteamVR)
#   build/ft-space3d-probe    protocol only (no FrameSpace)
#   build/ft-space3d          @framespace_app bridge (no OpenVR)
#   build/ft-aicursor         SteamVR overlays, when OpenVR + GBM are present
#   build/aicursor-test       offline C++ tests
#   build/space3d-test        offline C++ tests
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$root"
make -C "$root" all

flags="-std=c++17 -O2 -Wall -Wextra -Wno-missing-field-initializers"
overlay=0
if [ -n "${OPENVR_CFLAGS:-}" ] && [ -n "${OPENVR_LIBS:-}" ]; then
  overlay=1
elif pkg-config --exists gbm libdrm 2>/dev/null && [ -n "${OPENVR_ROOT:-}" ]; then
  OPENVR_CFLAGS="-I${OPENVR_ROOT}/headers -I${OPENVR_ROOT}/include"
  OPENVR_LIBS="-L${OPENVR_ROOT}/lib -lopenvr_api"
  overlay=1
fi
if [ "$overlay" = 1 ]; then
  gpu="gbm libdrm"
  # shellcheck disable=SC2086
  g++ $flags ${OPENVR_CFLAGS} $(pkg-config --cflags $gpu) -I"$root/screens" \
    -o "$root/build/ft-aicursor" \
    aicursor/ft-aicursor.cpp screens/overlaytex.cpp screens/rendernode.cpp \
    ${OPENVR_LIBS} $(pkg-config --libs $gpu)
  strip --strip-unneeded "$root/build/ft-aicursor" 2>/dev/null || true
  echo "built build/ft-aicursor (OpenVR overlay)"
else
  echo "skipping build/ft-aicursor (set OPENVR_CFLAGS/OPENVR_LIBS, or OPENVR_ROOT, plus gbm/libdrm)"
fi
strip --strip-unneeded \
  "$root/build/ft-aicursor-probe" "$root/build/ft-space3d" "$root/build/ft-space3d-probe" \
  2>/dev/null || true
echo "built build/ft-aicursor-probe build/ft-space3d-probe build/ft-space3d build/aicursor-test build/space3d-test"
