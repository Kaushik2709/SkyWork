"""Offline recognition benchmark with GTK-rendered synthetic forms."""
from pathlib import Path
import statistics
import sys
import time
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, GLib
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from vision import TextLocator, VisionError

LABELS = """Archive Save Preview Reconcile Sync
Downloads Projects Reports Library Settings
Calendar Contacts History Privacy Search
Export Import Refresh Update Preferences
Network Storage Appearance Security Format""".split()


def render(theme, font_px):
    css = Gtk.CssProvider()
    css.load_from_data(f"* {{ font-size: {font_px}px; }}".encode())
    screen = Gdk.Screen.get_default()
    Gtk.StyleContext.add_provider_for_screen(screen, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", theme == "dark")
    window = Gtk.OffscreenWindow()
    window.set_default_size(1000, 600)
    grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=10, row_spacing=10)
    grid.set_border_width(12)
    window.add(grid)
    controls = []
    for i, label in enumerate(LABELS):
        if i % 3 == 0:
            widget = Gtk.Button(label=label)
            role = "button"
        elif i % 3 == 1:
            widget = Gtk.CheckButton(label=label)
            role = "check box"
        else:
            widget = Gtk.Label(label=label)
            role = "text"
        grid.attach(widget, i % 5, i // 5, 1, 1)
        controls.append((widget, label, role))
    try:
        window.show_all()
        loop = GLib.MainLoop()
        GLib.timeout_add(160, loop.quit)
        loop.run()
        pixbuf = window.get_pixbuf()
        mode = "RGBA" if pixbuf.get_has_alpha() else "RGB"
        frame = Image.frombytes(mode, (pixbuf.get_width(), pixbuf.get_height()), pixbuf.get_pixels(),
                                "raw", mode, pixbuf.get_rowstride()).convert("RGB")
        targets = []
        for widget, label, role in controls:
            x, y = widget.translate_coordinates(window, 0, 0)
            targets.append((f"Find the {label} {role}", (x, y, x + widget.get_allocated_width(),
                                                            y + widget.get_allocated_height())))
        return frame, targets
    finally:
        window.destroy()
        Gtk.StyleContext.remove_provider_for_screen(screen, css)


def main():
    results = {"correct": 0, "miss": 0, "wrong": 0}
    durations = []
    for theme in ("light", "dark"):
        for font in (12, 16):
            frame, targets = render(theme, font)
            for query, (left, top, right, bottom) in targets:
                start = time.monotonic()
                try:
                    point = TextLocator().locate(frame, query)
                    x, y = point.x * frame.width, point.y * frame.height
                    outcome = "correct" if left <= x < right and top <= y < bottom else "wrong"
                except VisionError:
                    outcome = "miss"
                durations.append(time.monotonic() - start)
                results[outcome] += 1
                if outcome != "correct":
                    print(theme, font, query, outcome, flush=True)
    print(results, "median seconds", round(statistics.median(durations), 3),
          "p95 seconds", round(statistics.quantiles(durations, n=20)[18], 3))
    return int(results["correct"] < 95 or results["wrong"] > 0 or statistics.median(durations) >= .2)


if __name__ == "__main__":
    raise SystemExit(main())
