"""Exercise the observer from a disposable GTK app on a private test display."""
import os
import subprocess
import sys
from time import monotonic

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from mouse_gnome import Observer


def wait_for(predicate, seconds=4):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        if predicate():
            return
        loop = GLib.MainLoop()
        GLib.timeout_add(50, loop.quit)
        loop.run()
    raise AssertionError("Timed out waiting for observer transition")


def smoke():
    target, canary = Gtk.Window(title="Observer test"), Gtk.Window(title="Observer test")
    target.set_default_size(380, 300)
    target.add(Gtk.Button(label="Synthetic control"))
    reasons = []
    observer = Observer(reasons.append)
    target.show_all()
    try:
        wait_for(observer.begin)
        frame = observer.window
        assert observer.check(frame.width // 2, frame.height // 2)
        print("Verified own focused surface and frame-local hit test")
        observer.close()
        subprocess.run([sys.executable, __file__, "--other-pid"], check=True, timeout=3)
        assert observer.begin()
        target.resize(460, 340)
        wait_for(lambda: "geometry" in reasons)
        assert not observer.check(20, 20)
        wait_for(lambda: target.get_size().width == 460)
        assert observer.begin()
        canary.show_all()
        wait_for(lambda: "focus" in reasons)
        assert not observer.check(20, 20)
        wait_for(observer.begin)
        assert observer.window.sequence != frame.sequence
        print("Verified wrong PID rejection, resize and same-title focus revocation")
    finally:
        observer.close()
        observer.close()
        canary.destroy()
        target.destroy()


if __name__ == "__main__":
    if os.environ.get("WAYLAND_DISPLAY") != "observer-test":
        raise SystemExit("Run bash native/linux/gnome/smoke.sh")
    if "--other-pid" in sys.argv:
        assert Observer(lambda *_: None).begin() is None
    else:
        smoke()
