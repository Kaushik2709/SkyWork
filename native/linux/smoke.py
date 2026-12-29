"""Exercise the real GTK surface. Run with a desktop display."""
import os
import sys
import traceback
from pathlib import Path

floating = "--floating" in sys.argv
if floating:
    os.environ["GDK_BACKEND"] = "x11"

from companion import Gtk, GLib, Gdk, LocalGuide, Panel


def check():
    css = Gtk.CssProvider()
    css.load_from_path(str(Path(__file__).with_name("panel.css")))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    errors = []
    def on_callback_error(kind, value, tb):
        errors.append("".join(traceback.format_exception(kind, value, tb)))

    sys.excepthook = on_callback_error
    panel = Panel(None, LocalGuide(), floating)
    print(Gdk.Display.get_default(), "floating", bool(panel.marker))

    def settle():
        loop = GLib.MainLoop()
        GLib.timeout_add(220, loop.quit)
        loop.run()
        assert not errors, errors

    try:
        settle()
        assert bool(panel.marker) == floating
        panel.find("")
        assert not panel.playback
        panel.entry.set_text("Click the Appearance tab")
        panel.entry.emit("activate")
        assert panel.status.get_text() == "Guide mode · desktop mouse control unavailable"
        assert not panel.search and not panel.playback
        panel.entry.set_text("")
        panel.voice.review("Hover over the info icon")
        assert panel.voice.draft and not panel.search
        panel.entry.emit("activate")
        assert panel.status.get_text() == "Guide mode · desktop mouse control unavailable"
        assert not panel.search and not panel.playback
        panel.entry.set_text("top right")
        panel.entry.emit("activate")
        settle()
        assert panel.playback
        if floating:
            assert panel.marker.window.get_window().get_pass_through()
        else:
            assert panel.preview_icon.get_visible()
        width = panel.get_size().width
        origin = panel.get_position().root_x
        print("panel", panel.get_size(), panel.get_position())
        panel.go.clicked()
        assert not panel.playback
        panel.motion.clicked()
        panel.run_guide("tour")
        panel.orb.clicked()
        settle()
        print("compact", panel.get_size(), panel.get_position())
        assert panel.get_size().width < width
        if floating:
            assert abs(origin + width/2 - panel.get_position().root_x - panel.get_size().width/2) < 3
        assert panel.compact and not panel.playback
        panel.orb.clicked()
        settle()
        assert panel.controls.get_visible()
        panel.run_guide("center")
        panel.playback.started -= 5
        settle()
        assert not panel.playback
        if floating:
            assert not panel.marker.window.get_visible()
        else:
            assert not panel.preview_icon.get_visible()
        panel.run_guide("tour")
        panel.display_changed()
        assert not panel.playback
        panel.stop()
        panel.stop()
    finally:
        panel.destroy()
        sys.excepthook = sys.__excepthook__
    assert not errors, errors
    assert panel.timer == 0

    # Compare actual cursor hotspot with independently known pixel positions.
    from guide import Point, pixel
    from PIL import Image
    placement = Panel(None, LocalGuide(), floating)
    placement.reduced = True
    try:
        settle()
        for point in (Point(0, 0), Point(.02, .02), Point(.5, .5),
                      Point(.95, .95), Point(.998, .998)):
            if floating:
                area = placement.display.get_primary_monitor().get_geometry()
                placement.marker.place(point, area)
                settle()
                x, y = placement.marker.window.get_position()
                tx, ty = pixel(point, area.width, area.height)
                error = (x + 20 - area.x - tx, y + 20 - area.y - ty)
                placement.marker.hide()
            else:
                placement.found(Image.new("RGB", (1920, 1080)), point, None)
                settle()
                # Wayland can defer a GTK allocation until its next frame
                # callback. Bound the wait and still verify actual geometry.
                for attempt in range(5):
                    if attempt:
                        settle()
                    marker = placement.preview_icon.get_allocation()
                    image = placement.preview_image.get_allocation()
                    tx, ty = pixel(point, image.width, image.height)
                    error = (marker.x + 20 - image.x - tx, marker.y + 20 - image.y - ty)
                    if max(map(abs, error)) <= 1:
                        break
                placement.clear_hint()
            assert max(map(abs, error)) <= 1, (point, error)
        print("Cursor hotspot aligned within 1 logical pixel at five positions")
    finally:
        placement.destroy()

    # Test concealment, masking, restoration and relocation of a covered target.
    from layout import intersects
    from preferences import Preferences
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as directory:
        prefs = Preferences.load(Path(directory) / "interface.json")
        panel = Panel(None, LocalGuide(), floating, preferences=prefs)
        try:
            settle()
            before = panel.reduced
            panel.motion_toggle()
            assert Preferences.load(prefs.path).reduced_motion is not before
            if floating:
                area = panel.display.get_monitor_at_window(panel.get_window()).get_geometry()
                logical = (area.x, area.y, area.width, area.height)
                x, y, w, h = panel.panel_rect()
                point = Point((x+w/2-area.x)/area.width, (y+h/2-area.y)/area.height)
                frame = Image.new("RGB", (area.width, area.height), "red")
                assert panel.needs_concealment(logical, frame.size, point)
                assert not panel.needs_concealment(logical, frame.size, Point(.5, .8))
                check = pixel(point, *frame.size)
                panel.mask_panel(frame, logical)
                assert frame.getpixel(check) == (0, 0, 0)
                assert panel.hide_for_capture()
                settle()
                assert panel.get_mapped() and panel.capture_is_clear()
                assert panel.get_window().get_pass_through()
                frame = Image.new("RGB", frame.size, "red")
                assert not panel.mask_panel(frame, logical)
                assert frame.getpixel(check) == (255, 0, 0)
                panel.restore_after_capture()
                settle()
                assert panel.get_mapped()
                assert not panel.get_window().get_pass_through()
                assert Gtk.Widget.get_opacity(panel) == 1.0
                assert tuple(panel.get_position()) == (x, y)
                # Multiple Find observations must preserve the actual mapped
                # window and its user-selected position.
                window = panel.get_window()
                for _ in range(4):
                    assert panel.hide_for_capture()
                    settle()
                    assert panel.capture_is_clear() and panel.get_window() == window
                    panel.restore_after_capture()
                    settle()
                    assert tuple(panel.get_position()) == (x, y)
                    assert Gtk.Widget.get_opacity(panel) == 1.0
                    assert not window.get_pass_through()
                panel.move_clear_of_target(point, logical)
                settle()
                target = (area.x+check[0]-36, area.y+check[1]-36, 72, 72)
                assert not intersects(panel.panel_rect(), target)
                panel.save_position()
                assert Preferences.load(prefs.path).position == tuple(panel.get_position())
                x, y, w, h = panel.panel_rect()
                blocked = Point((x+w/2-area.x)/area.width, (y+h/2-area.y)/area.height)
                workareas = panel.workareas
                panel.workareas = lambda: []
                panel.found(Image.new("RGB", (area.width,area.height)), blocked, logical)
                settle()
                assert panel.snapshot and not panel.marker.window.get_visible()
                panel.workareas = workareas
                panel.clear_hint()
            else:
                assert panel.hide_for_capture()
                settle()
                panel.restore_after_capture()
                settle()
                assert panel.get_mapped()
        finally:
            panel.destroy()
    print("Verified interface preferences, capture concealment and restoration")

    from nvidia_vision import DEFAULTS
    from unittest.mock import patch
    from groq_vision import MODEL
    from providers import GEMINI
    for provider, models in (("Gemini", GEMINI), ("Groq", (MODEL,)), ("NVIDIA", DEFAULTS)):
        cloud = Panel(None, LocalGuide(), floating, {"models": models})
        def cancel_dialog():
            for window in Gtk.Window.list_toplevels():
                if isinstance(window, Gtk.Dialog) and window.get_transient_for() == cloud:
                    assert window.get_title() == "Share with " + provider
                    window.response(Gtk.ResponseType.CANCEL)
                    return False
            return True
        try:
            with patch("credentials.credential") as secret:
                GLib.timeout_add(80, cancel_dialog)
                cloud.find("Find the cross button")
                secret.assert_not_called()
                assert not cloud.search
        finally:
            cloud.destroy()
        print(provider, "consent cancelled before key access or capture")

    panel = Panel(None, LocalGuide(), floating)
    def choose_gemini():
        for dialog in Gtk.Window.list_toplevels():
            if isinstance(dialog, Gtk.Dialog) and dialog.get_transient_for() == panel:
                assert dialog.get_title() == "Vision provider"
                choices = next(widget for widget in dialog.get_content_area().get_children()
                               if isinstance(widget, Gtk.ComboBoxText))
                choices.set_active_id("gemini")
                dialog.response(Gtk.ResponseType.OK)
                return False
        return True
    try:
        with patch("credentials.credential") as secret:
            GLib.timeout_add(80, choose_gemini)
            panel.provider_button.clicked()
            assert panel.provider == "Gemini" and panel.model == {"models": GEMINI}
            assert panel.search is None
            secret.assert_not_called()
    finally:
        panel.destroy()
    print("Verified provider selection before key access or capture")


if __name__ == "__main__":
    check()
