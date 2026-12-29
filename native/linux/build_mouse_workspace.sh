#!/bin/sh
# Ubuntu 26.04 with wlroots 0.19. Keep generated protocols outside sources.
set -eu
cd "$(dirname "$0")/../.."
build=${PHASE5_BUILD:-target/mouse-workspace}
mkdir -p "$build"
protocol=${WAYLAND_PROTOCOLS:-/usr/share/wayland-protocols}/stable/xdg-shell/xdg-shell.xml
wayland-scanner server-header "$protocol" "$build/xdg-shell-protocol.h"
cc -std=c11 -Wall -Wextra -Werror -O2 -fPIC -shared -Wl,-z,defs \
  -I"$build" -I/usr/include/wlroots-0.19 -I/usr/include/pixman-1 \
  native/linux/mouse_workspace.c -o "$build/workspace.so" \
  -l:libwlroots-0.19.so -l:libwayland-server.so.0 -l:libpixman-1.so.0
