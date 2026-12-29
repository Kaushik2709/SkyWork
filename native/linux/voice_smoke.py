"""Run only against the disposable virtual sink in voice_smoke.sh."""
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

floating = "--floating" in sys.argv
if floating:
    os.environ["GDK_BACKEND"] = "x11"

from companion import Panel, LocalGuide, GLib, Gdk
from PIL import Image, ImageDraw, ImageFont
from types import SimpleNamespace
from search import Search


def check():
    if not os.environ.get("VOICE_FIXTURE") or os.environ["PULSE_SERVER"] != (
            "unix:" + os.environ["VOICE_FIXTURE"] + "/pulse/native"):
        raise SystemExit("Use voice_smoke.sh with an isolated audio server")
    errors = []
    sys.excepthook = lambda *args: errors.append(traceback.format_exception(*args))
    panel = Panel(None, LocalGuide(), floating)
    voice = panel.voice
    listener = voice.listener
    voice.device = "fixture.monitor"
    player = None

    def wait(seconds, until=lambda: False):
        deadline = time.monotonic()+seconds
        while time.monotonic() < deadline and not until():
            loop = GLib.MainLoop()
            GLib.timeout_add(25, loop.quit)
            loop.run()
            assert not errors, errors

    try:
        wait(.3)
        assert bool(panel.marker) == floating
        assert not listener.turn and not voice.enabled
        voice.press(None, SimpleNamespace(button=1))
        wait(.45)
        assert listener.turn and listener.turn.audio, voice.label.get_text()
        start = time.monotonic()
        panel.go.clicked()
        elapsed = time.monotonic()-start
        assert elapsed < .2 and not listener.turn and not listener.pipe
        print(f"Virtual input Stop {elapsed*1000:.1f} ms")
        voice.begin("key")
        wait(.4)
        voice.blur()
        assert not listener.turn
        voice.begin("key")
        wait(.4)
        voice.finish("key")
        assert listener.process
        panel.entry.set_text("typed correction")
        wait(.3)
        assert not listener.process and panel.entry.get_text() == "typed correction"
        panel.entry.set_text("")
        session = Search(panel, None)
        panel.search = session
        session.expiry = GLib.timeout_add_seconds(90, session.expire)
        event = SimpleNamespace(keyval=Gdk.KEY_F8, state=0)
        panel.key(None, event)
        wait(.45)
        assert listener.turn and listener.turn.audio, voice.label.get_text()
        pipe, worker = listener.pipe, listener._worker
        voice.key_up(None, event)
        wait(4, lambda: listener.turn is None)
        assert listener.paused_pipe is pipe and listener.unload_timer
        import json
        sources = json.loads(subprocess.check_output(["pactl", "-f", "json", "list", "source-outputs"]))
        assert len(sources) == 1 and sources[0]["corked"], sources
        start = time.monotonic()
        panel.key(None, event)
        wait(1, lambda: listener.recording)
        assert listener.recording and listener.pipe is pipe and listener._worker is worker
        assert not listener.unload_timer
        print(f"Resumed corked microphone and same worker in {(time.monotonic()-start)*1000:.1f} ms")
        wait(.4)
        player = subprocess.Popen(["paplay", "--device=fixture", str(Path(sys.argv[1]).resolve())])
        # The first three seconds contain the first complete digit phrase.
        wait(3.3)
        player.terminate()
        player.wait()
        start = time.monotonic()
        voice.key_up(None, event)
        wait(16, lambda: listener.turn is None)
        phrase = "1 0 0 0 1"
        actual = panel.entry.get_text()
        assert actual == phrase, f"{actual!r} ({voice.label.get_text()})"
        assert not session.question and not panel.playback
        print(f"Virtual input to final editable transcript, release latency {time.monotonic()-start:.2f}s")
        # Confirm the spoken transcript submits as-is, then edit spacing for Tesseract OCR.
        panel.entry.emit("activate")
        assert session.question == phrase
        label = phrase.replace(" ", "")
        panel.entry.set_text(label)
        panel.entry.emit("activate")
        assert session.question == label
        frame = Image.new("RGB", (960, 540), "white")
        ImageDraw.Draw(frame).text((480, 270), label, anchor="mm", fill="black",
                                   font=ImageFont.truetype("DejaVuSans.ttf", 36))
        deadline = time.monotonic()+6
        while session.question and time.monotonic() < deadline:
            session.frame(frame.copy(), {"source_type": 2})
            wait(.12)
        assert session.reference and panel.snapshot, panel.status.get_text()
        point = session.reference[1]
        assert .28 < point.x < .72 and .45 < point.y < .55
        print("Verified recognized speech through Enter, OCR, fresh frame and pointer")
        panel.stop()
        panel.entry.set_text("top right")
        panel.entry.emit("activate")
        assert panel.playback
        panel.stop()
        session = Search(panel, None)
        panel.search = session
        session.expiry = GLib.timeout_add_seconds(90, session.expire)
        session.conversation.confirm("Find Settings")
        session.ask("Old command")
        voice.begin("key")
        assert not session.question and not session.needs_frame()
        wait(.4)
        voice.finish("key")
        # Simulate the final recognizer reply while retaining the real GTK command path.
        listener.process.kill()
        listener.complete(listener.turn, "find it again")
        assert not session.question
        panel.entry.emit("activate")
        assert session.question == "Find Settings"
        panel.stop()
        voice.begin("key")
        wait(.4)
        subprocess.run(["pactl", "unload-module", "module-null-sink"], check=True)
        wait(2.5, lambda: listener.turn is None)
        assert not listener.turn and not listener.pipe and not panel.entry.get_text()
        print("Verified focus loss, correction, follow-up review, virtual unplug and cleanup")
    finally:
        if player and player.poll() is None:
            player.kill()
            player.wait()
        panel.destroy()
        sys.excepthook = sys.__excepthook__


if __name__ == "__main__":
    check()
