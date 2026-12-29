#!/bin/bash
# Install the observer only in a disposable, headless GNOME Shell profile.
set -eu
ulimit -c 0
sandbox=$(mktemp -d)
cleanup() {
    for attempt in {1..20}; do
        if mountpoint -q "$sandbox/doc"; then
            sleep .1
        else
            rm -rf "$sandbox"
            return
        fi
    done
}
trap cleanup EXIT
export XDG_RUNTIME_DIR="$sandbox" XDG_DATA_HOME="$sandbox/data"
export XDG_CONFIG_HOME="$sandbox/config" XDG_CACHE_HOME="$sandbox/cache"
export XDG_STATE_HOME="$sandbox/state" GIO_USE_VFS=local GSETTINGS_BACKEND=keyfile
export GDK_BACKEND=wayland LIBGL_ALWAYS_SOFTWARE=1 GNOME_SHELL_SESSION_MODE=user
unset WAYLAND_DISPLAY DISPLAY DBUS_SESSION_BUS_ADDRESS AT_SPI_BUS_ADDRESS
mkdir -p "$XDG_DATA_HOME/gnome-shell/extensions"
cp -r "$(dirname "$0")/observer@desktop-assistant.local" "$XDG_DATA_HOME/gnome-shell/extensions"
gsettings set org.gnome.shell start-in-overview false
gsettings set org.gnome.shell welcome-dialog-last-shown-version "'99.0'"
gsettings set org.gnome.shell enabled-extensions "['observer@desktop-assistant.local']"
gsettings set org.gnome.desktop.interface enable-animations false
if ! dbus-run-session -- bash -eu -c '
    gnome-shell --headless --wayland --no-x11 --wayland-display=observer-test \
        --virtual-monitor 1024x768 &
    shell_pid=$!
    trap "kill $shell_pid 2>/dev/null || true; wait $shell_pid || true" EXIT
    export WAYLAND_DISPLAY=observer-test
    gdbus wait --session --timeout 10 org.gnome.Shell
    sleep 3
    timeout 15s python3 "$1/mouse_gnome_smoke.py"
' _ "$(dirname "$0")/.." 2>"$sandbox/log"; then
    grep -E "DBG|OBSERR" "$sandbox/log" | tail -5
    grep -E 'gnome-shell\[|[gG][jJ][sS]|JS |Extension|gnome-shell-|GNOME Shell-|CRITICAL' "$sandbox/log" | tail -50
    grep -Ei 'observer@|DesktopAssistant|Traceback|Error:|File ".*mouse_gnome|assert |AssertionError|WARNING.*[Ee]xtension' "$sandbox/log" >&2 || true
    exit 1
fi
