"""Exercise paired window lookup with two disposable GTK applications."""
import os
import subprocess
import sys
import time


if "--pixels" not in sys.argv:
    os.environ["GDK_BACKEND"] = "x11"
from companion import GLib, Gtk, LocalGuide, Panel
from PIL import Image
from search import Search


ORION = (19, 193, 167)
CANARY = (221, 31, 139)


def fixture(title, render=False):
    window = Gtk.OffscreenWindow() if render else Gtk.Window(title=title)
    if not render:
        window.set_decorated(False)
        window.set_resizable(False)
    window.set_default_size(640, 420)
    if not render:
        window.move(80 if title.startswith("Orion") else 1050, 160)
    box = Gtk.Fixed()
    window.add(box)
    # Distinct solid markers expose padding, scaling and accidental inclusion
    # of the other test window without storing any captured pixels or text.
    color = ORION if title.startswith("Orion") else CANARY
    from gi.repository import GdkPixbuf
    pixels = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 24, 24)
    pixels.fill(int.from_bytes(bytes((*color, 255)), "big"))
    for x, y in ((0, 0), (616, 396)):
        marker = Gtk.Image.new_from_pixbuf(pixels)
        box.put(marker, x, y)
    label = Gtk.Label()
    label.set_markup(f'<span size="18000">{title}</span>')
    box.put(label, 150, 20)
    button = Gtk.Button(label="Apply")
    button.set_size_request(160, 60)
    box.put(button, 250 if title.startswith("Orion") else 20, 180)
    window.show_all()
    if not render:
        window.present()
        def report():
            print("Test window", title, tuple(window.get_size()), flush=True)
            return False
        GLib.timeout_add(600, report)
    if render:
        loop = GLib.MainLoop()
        GLib.timeout_add(300, loop.quit)
        loop.run()
        pixbuf = window.get_pixbuf()
        mode = "RGBA" if pixbuf.get_has_alpha() else "RGB"
        frame = Image.frombytes(mode, (640, 420), pixbuf.get_pixels(), "raw", mode,
                                pixbuf.get_rowstride()).convert("RGB")
        sys.stdout.buffer.write(frame.tobytes())
        window.destroy()
        return
    GLib.timeout_add_seconds(90, Gtk.main_quit)
    Gtk.main()


class FixtureSearch(Search):
    def lookup(self, frame, *args):
        self.canvas = frame.size
        print("Nonblack bounds", frame.getbbox(), flush=True)
        raw = frame.tobytes()
        for color, name in ((ORION, "fixture"), (CANARY, "canary")):
            needle = bytes(color) * 10
            start, end = raw.find(needle), raw.rfind(needle)
            if start < 0:
                print(name, "marker absent", flush=True)
                continue
            first = divmod(start//3, frame.width)
            last = divmod(end//3+9, frame.width)
            print(name, "marker bounds (row, column)", first, last, flush=True)
            if color == CANARY:
                self.end("Unexpected canary in window stream")
                return
        super().lookup(frame, *args)


def check(render=False):
    title = "Orion Settings"
    if not render:
        print(f"Choose window {title}", flush=True)
    children = []
    panel = Panel(None, LocalGuide(), True)
    try:
        for value in ("Canary 12345", title):
            command = [sys.executable, __file__, value]
            children.append(subprocess.Popen(command))
        def settle(ms):
            loop = GLib.MainLoop()
            GLib.timeout_add(ms, loop.quit)
            loop.run()
        settle(1200)
        session = FixtureSearch(panel, None)
        panel.search = session
        if render:
            session.ask("Find Apply button")
            session.window_title = title
            render_process = subprocess.run(
                [sys.executable, __file__, title, "--pixels"], env=dict(os.environ, NO_AT_BRIDGE="1", GDK_BACKEND="wayland" if os.getenv("WAYLAND_DISPLAY") else "x11"),
                stdout=subprocess.PIPE, timeout=5, check=True)
            frame = Image.frombytes("RGB", (640, 420), render_process.stdout)
            session.frame(frame.copy(), {"source_type": 2})
            session.started -= .5
            session.frame(frame.copy(), {"source_type": 2})
        else:
            session.start("Find Apply button", title)
        deadline = time.monotonic() + 85
        while panel.search and not panel.snapshot and time.monotonic() < deadline:
            settle(100)
            if not render and session.capture.properties.get("source_type") == 1:
                raise RuntimeError("Monitor selected. Choose the Orion window under Windows.")
            if render and session.pending:
                session.frame(frame.copy(), {"source_type": 2})
        if not panel.snapshot or panel.engine != "AT-SPI":
            logical = session.capture.properties.get("size")
            raise RuntimeError(f"Window pairing incomplete · stream {session.capture.dimensions} "
                               f"· logical {logical} · expected (640, 420) · {panel.status.get_text()}")
        pixbuf = panel.preview_image.get_pixbuf()
        x = panel.preview.child_get_property(panel.preview_icon, "x") / pixbuf.get_width()
        y = panel.preview.child_get_property(panel.preview_icon, "y") / pixbuf.get_height()
        assert 250 <= x*session.canvas[0] <= 410 and 180 <= y*session.canvas[1] <= 240
        print("Verified paired AT-SPI control and canary exclusion",
              "using a GTK rendering" if render else "through the portal")
    finally:
        panel.stop()
        panel.destroy()
        for child in children:
            child.terminate()
            child.wait()


if __name__ == "__main__":
    if sys.argv[1:] in ([], ["--render"]):
        check("--render" in sys.argv)
    else:
        fixture(sys.argv[1], "--pixels" in sys.argv)
