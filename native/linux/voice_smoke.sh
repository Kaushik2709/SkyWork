#!/bin/bash
# Give the fixture its own session bus, Pulse socket and PipeWire graph.
set -eu
if [ "${1:-}" != "--private" ]; then
    exec dbus-run-session -- bash "$0" --private "$@"
fi
shift
test -f "$1"
dir=$(mktemp -d /tmp/assistant-voice.XXXXXXXX)
export VOICE_FIXTURE="$dir" PIPEWIRE_RUNTIME_DIR="$dir" PULSE_RUNTIME_PATH="$dir/pulse"
export PULSE_SERVER="unix:$dir/pulse/native" XDG_STATE_HOME="$dir/state" GIO_USE_VFS=local
mkdir "$dir/pulse"
pipewire >/dev/null 2>&1 & pw=$!
pipewire-pulse >/dev/null 2>&1 & pulse=$!
wireplumber >/dev/null 2>&1 & wp=$!
cleanup() {
    kill "$pw" "$wp" "$pulse" 2>/dev/null || true
    wait || true
    python3 -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$dir"
}
trap cleanup EXIT
sleep 1
pactl load-module module-null-sink sink_name=fixture >/dev/null
sleep .4
pactl list short sources | grep -q fixture.monitor
python3 "$(dirname "$0")/voice_smoke.py" "$@"
