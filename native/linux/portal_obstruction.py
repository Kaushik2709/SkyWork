"""Interactive monitor check. Choose the test monitor. No uploads or saved images."""
import os
import time
from uuid import uuid4

os.environ["GDK_BACKEND"] = "x11"

from companion import GLib, Gtk, LocalGuide, Panel
from layout import intersects
from search import Search


def settle(milliseconds):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def check():
    # Use a disposable, opaque window and a unique synthetic label so unrelated
    # applications on this monitor cannot supply the intended match.
    label = "Orion " + str(int(uuid4().hex[:6], 16) % 9000 + 1000)
    fixture = Gtk.Window(title="Offline monitor test")
    fixture.set_decorated(False)
    fixture.set_default_size(720, 360)
    fixture.set_position(Gtk.WindowPosition.CENTER_ALWAYS)
    target = Gtk.Label()
    target.set_markup(f'<span size="20000" foreground="black" background="white">{label}</span>')
    target.set_halign(Gtk.Align.CENTER)
    target.set_valign(Gtk.Align.CENTER)
    fixture.add(target)
    fixture.show_all()
    panel = Panel(None, LocalGuide(), True)
    try:
        settle(400)
        bounds = target.get_allocation()
        wx, wy = fixture.get_position()
        box = (wx + bounds.x, wy + bounds.y, bounds.width, bounds.height)
        x, y, w, h = box
        _, _, pw, ph = panel.panel_rect()
        panel.move(x + (w-pw)//2, y + (h-ph)//2)
        panel.present()
        settle(350)
        if not panel.marker or not intersects(panel.panel_rect(), box):
            raise RuntimeError("Cannot establish floating test placement")
        panel.reduced = True
        panel.search = Search(panel, None)
        panel.search.start(label)
        deadline = time.monotonic() + 95
        while panel.search and not panel.playback and not panel.snapshot and time.monotonic() < deadline:
            settle(100)
        if not panel.playback:
            raise RuntimeError("Monitor check incomplete · " + panel.status.get_text())
        point = panel.playback.guide.points[0]
        area = panel.area
        px, py = area.x + point.x * area.width, area.y + point.y * area.height
        settle(350)
        if not (x <= px < x+w and y <= py < y+h):
            raise RuntimeError("Marker missed the synthetic label")
        if not panel.get_mapped() or intersects(panel.panel_rect(), box):
            raise RuntimeError("Panel did not return clear of the label")
        print("Verified portal capture, covered label, marker and panel relocation")
    finally:
        panel.stop()
        panel.destroy()
        fixture.destroy()


if __name__ == "__main__":
    check()
