"""Drive Follow through GTK and a generated GStreamer source. Offline only."""
import argparse
import os
import sys
import time
from unittest.mock import patch

if "--floating" in sys.argv:
    os.environ["GDK_BACKEND"] = "x11"

from PIL import Image, ImageDraw, ImageFont

from companion import GLib, Gtk, LocalGuide, Panel
from screencast import Gst, ScreenCast


def check(floating, seconds=0):
    Gst.init(None)
    errors = []
    previous_hook = sys.excepthook
    sys.excepthook = lambda kind, value, tb: errors.append(value)
    panel = Panel(None, LocalGuide(), floating, masks=[(0, .8, .25, 1)])
    panel.reduced = True
    width, height = 960, 540
    props = {"source_type": 2}
    if floating:
        assert panel.marker
        area = panel.display.get_primary_monitor().get_geometry()
        width, height = area.width, area.height
        props = dict(source_type=1, position=(area.x, area.y), size=(width, height))
    font = ImageFont.truetype("DejaVuSans.ttf", 27)

    def render(x, private=""):
        frame = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(frame)
        draw.text((width//2, height//3), "Workspace", anchor="mm", font=font, fill="black")
        if x is not None:
            draw.text((int(width*x), height//2), "Orion", anchor="mm", font=font, fill="black")
        draw.text((60, height-48), private, font=font, fill="black")
        return frame.tobytes()

    def start(capture, window_only=False):
        capture.properties = props
        capture.stream("appsrc name=fixture is-live=true format=time do-timestamp=true "
                       f"caps=video/x-raw,format=RGB,width={width},height={height},framerate=10/1")

    def feed(raw, condition, timeout=6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            assert not session.closed, panel.status.get_text()
            source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
            loop = GLib.MainLoop()
            GLib.timeout_add(90, loop.quit)
            loop.run()
            assert not errors, errors
            if condition():
                return
        raise AssertionError(panel.status.get_text())

    def at(x):
        point = session.observation.point
        return point and abs(point.x-x) < .02 and abs(point.y-.5) < .02

    def wait_frames(raw, duration):
        until = time.monotonic() + duration
        feed(raw, lambda: time.monotonic() >= until, duration + 2)

    left, right = render(.3), render(.7)
    began = time.monotonic()
    cycles = 0
    try:
        while True:
            panel.entry.set_text("Find Orion")
            with patch.object(ScreenCast, "start", start):
                panel.follow_button.clicked()
            session = panel.search
            assert session.follow
            source = session.capture.pipeline.get_by_name("fixture")
            feed(left, lambda: at(.3))
            if floating:
                assert panel.brackets.window.get_visible()
                assert panel.brackets.window.get_window().get_pass_through()
            else:
                assert panel.snapshot
            wait_frames(render(.3, "Private"), .8)
            assert session.request == 1 and at(.3)
            changed = time.monotonic()
            feed(right, lambda: session.observation.point is None)
            delay = time.monotonic() - changed
            assert delay < .5, delay
            assert not panel.snapshot and (not floating or not panel.brackets.window.get_visible())
            feed(right, lambda: at(.7))
            assert session.request == 2
            panel.follow_button.clicked()
            assert session.paused and not session.needs_frame() and not panel.snapshot
            wait_frames(left, .7)
            assert session.request == 2
            panel.follow_button.clicked()
            feed(left, lambda: at(.3))
            feed(render(None), lambda: session.request == 4 and session.worker is None)
            assert session.observation.point is None
            wait_frames(render(None), .7)
            assert session.request == 4
            feed(right, lambda: at(.7))
            panel.go.clicked()
            assert session.closed and session.observation is None and not panel.search
            assert not session.capture.pipeline and not panel.snapshot
            session.coordinator.thread.join(4)
            assert not session.coordinator.thread.is_alive()
            cycles += 1
            print(f"{cycles} cycles, stale hint cleared in {delay*1000:.0f} ms", flush=True)
            if time.monotonic() - began >= seconds:
                break
    finally:
        panel.stop()
        panel.destroy()
        sys.excepthook = previous_hook
    assert not errors, errors


def portal_check():
    """Choose the disposable window. The fixture moves only after a verified hint."""
    panel = Panel(None, LocalGuide(), False)
    fixture = Gtk.Window(title="Orion Follow")
    fixture.set_default_size(760, 480)
    fixture.set_decorated(False)
    fixture.set_resizable(False)
    box = Gtk.Fixed()
    fixture.add(box)
    heading = Gtk.Label()
    heading.set_markup('<span size="20000">Orion Follow</span>')
    box.put(heading, 250, 40)
    label = Gtk.Label()
    label.set_markup('<span size="22000">Mercury</span>')
    box.put(label, 80, 200)
    fixture.show_all()
    fixture.present()

    def wait_until(predicate, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not panel.search:
                raise RuntimeError(panel.status.get_text())
            if predicate():
                return
            loop = GLib.MainLoop()
            GLib.timeout_add(25, loop.quit)
            loop.run()
        raise RuntimeError("Follow fixture timed out · " + panel.status.get_text())

    def placed(x):
        point = session.observation.point
        if not point or not panel.snapshot:
            return False
        w, h = session.capture.dimensions
        return x <= point.x*w < x+label.get_allocated_width() and 200 <= point.y*h < 250

    try:
        print("Select Orion Follow in the picker", flush=True)
        panel.entry.set_text("Find Mercury")
        panel.follow_button.clicked()
        session = panel.search
        wait_until(lambda: placed(80), 70)
        began = time.monotonic()
        box.move(label, 510, 200)
        wait_until(lambda: not session.observation.point, 5)
        delay = time.monotonic() - began
        wait_until(lambda: placed(510), 10)
        print(f"Portal reacquired moved target in {session.request} searches, "
              f"stale hint cleared in {delay*1000:.0f} ms", flush=True)
        assert delay < .5 and session.request == 2
    finally:
        panel.stop()
        fixture.destroy()
        panel.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--floating", action="store_true")
    parser.add_argument("--portal", action="store_true")
    parser.add_argument("--seconds", type=int, default=0)
    args = parser.parse_args()
    if args.portal:
        portal_check()
    else:
        check(args.floating, args.seconds)
