"""Linux presentation layer for local, visual-only desktop guidance."""
import argparse
from functools import lru_cache
import math
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "companion"))
from guide import Guide, GuideSource, LocalGuide, Playback, pixel
from layout import avoid_target, restore_position, intersects
from mouse_control import parse as parse_mouse_request
from preferences import Preferences

_FLOATING_BACKEND = __name__ == "__main__" and "--floating" in sys.argv
_DESKTOP_GDK_BACKEND = os.environ.get("GDK_BACKEND")
if _FLOATING_BACKEND:
    os.environ["GDK_BACKEND"] = "x11"

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk
    from art import cursor, orb, focus_brackets
except (ImportError, ValueError) as exc:
    raise SystemExit(f"Install python3-gi, python3-cairo and gir1.2-gtk-3.0. {exc}")


def image(data):
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(data)
    loader.close()
    return loader.get_pixbuf()


@lru_cache(maxsize=240)
def orb_frame(index, active):
    # The artwork repeats after two full phase cycles. Bound the decoded cache.
    return image(orb(index * math.tau / 60, active))


def describe(widget, label):
    widget.set_tooltip_text(label)
    widget.get_accessible().set_name(label)


def button(icon, description, callback):
    item = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
    describe(item, description)
    item.connect("clicked", lambda _: callback())
    return item


def window_style(window, style):
    window.set_decorated(False)
    window.set_resizable(False)
    window.get_style_context().add_class(style)
    visual = window.get_screen().get_rgba_visual()
    if visual and window.get_screen().is_composited():
        window.set_visual(visual)
        return True
    return False


class DesktopMarker:
    def __init__(self, artwork, hotspot=(20, 20)):
        self.hotspot = hotspot
        self.artwork = artwork
        self.scale = 1
        self.window = Gtk.Window(type=Gtk.WindowType.POPUP)
        window_style(self.window, "marker")
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_keep_above(True)
        self.window.add(Gtk.Image.new_from_pixbuf(artwork))
        self.window.realize()
        self.window.get_window().set_pass_through(True)

    def fit_patch(self, area, size):
        # Downsampled monitor streams need a larger clear center in logical pixels.
        scale = max(1, area.width / size[0], area.height / size[1])
        if scale != self.scale:
            self.scale = scale
            width = math.ceil(self.artwork.get_width()*scale)
            height = math.ceil(self.artwork.get_height()*scale)
            self.hotspot = (width//2, height//2)
            self.window.get_child().set_from_pixbuf(
                self.artwork.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR))

    def place(self, point, area):
        x, y = pixel(point, area.width, area.height)
        if not self.window.get_visible():
            self.window.show_all()
        # GTK may choose a default position when first mapped.
        self.window.move(area.x + x - self.hotspot[0], area.y + y - self.hotspot[1])

    def hide(self):
        self.window.hide()


def cloud_name(model):
    from providers import provider_name
    return provider_name(model["models"])


class Panel(Gtk.ApplicationWindow):
    def __init__(self, app, source: GuideSource, floating, model=None, masks=(), preferences=None):
        super().__init__(application=app, title="Desktop Assistant")
        self.pair_window = False
        self.app_control = None
        self.desktop_control = None
        self.source = source
        self.model = model
        self.local_model = model if isinstance(model, str) else None
        self.provider = cloud_name(model) if isinstance(model, dict) else ""
        self.cloud = isinstance(model, dict)
        self.find_share_seconds = 90
        self.engine = None
        self.masks = masks
        self.search = None
        self.snapshot = False
        self.playback = None
        self.compact = False
        self.area = None
        self.preferences = preferences
        self.capture_hidden = False
        self.capture_transparent = False
        self.capture_position = None
        self.capture_opacity = 1.0
        self.capture_pass_through = False
        self.destroying = False
        self.save_timer = 0
        self.dragging = False
        self.reduced = (preferences.reduced_motion if preferences and preferences.reduced_motion is not None
                        else not self.get_settings().get_property("gtk-enable-animations"))
        self.set_keep_above(True)
        transparent = window_style(self, "companion")
        self.set_icon(image(orb(0, False)))
        self.marker = DesktopMarker(image(cursor())) if floating and transparent else None
        self.brackets = DesktopMarker(image(focus_brackets()), (64, 40)) if self.marker else None
        self.idle = self.provider + " cloud" if self.cloud else "Ollama" if model else "Offline vision"
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.box.set_name("panel")
        self.add(self.box)
        row = Gtk.Box(spacing=5)
        self.box.add(row)
        self.art = Gtk.Image()
        self.orb = Gtk.Button()
        self.orb.set_name("orb")
        self.orb.add(self.art)
        describe(self.orb, "Collapse to orb")
        self.orb.connect("clicked", lambda _: self.toggle())
        row.add(self.orb)
        self.controls = Gtk.Box(spacing=6)
        row.pack_start(self.controls, True, True, 0)
        self.entry = Gtk.Entry()
        self.entry.set_width_chars(23)
        self.entry.set_max_length(160)
        input_area = Gtk.Overlay()
        input_area.add(self.entry)
        hint = Gtk.Label(label="Find a control or icon…" if self.cloud else "Find a label or point…", name="prompt", xalign=0)
        input_area.add_overlay(hint)
        input_area.set_overlay_pass_through(hint, True)
        self.entry.connect("changed", lambda field: hint.set_visible(not field.get_text()))
        self.entry.connect("preedit-changed", lambda field, text: hint.set_visible(not text and not field.get_text()))
        describe(self.entry, "Enter a visible label to share a source, or type center, top left, tour, or X,Y percentages")
        self.entry.connect("activate", self.on_enter)
        self.entry.connect("changed", self.clear_error)
        self.controls.pack_start(input_area, True, True, 0)
        self.go = button("go-up-symbolic", "Show pointer", self.submit)
        self.go.set_name("go")
        self.go.set_valign(Gtk.Align.CENTER)
        from voice_panel import VoiceControls
        self.voice = VoiceControls(self, button, describe)
        self.controls.add(self.go)
        self.motion = button("media-playback-pause-symbolic", "Reduce motion", self.motion_toggle)
        self.controls.add(self.motion)
        self.controls.add(button("window-close-symbolic", "Quit desktop assistant", self.close))
        self.footer = Gtk.Box(spacing=5)
        self.footer.set_margin_bottom(3)
        self.box.add(self.footer)
        grip = Gtk.EventBox()
        grip.add(Gtk.Label(label="⠿", name="grip"))
        describe(grip, "Drag panel")
        grip.connect("button-press-event", self.drag)
        self.footer.add(grip)
        self.status = Gtk.Label(label=self.idle, xalign=0, name="status")
        from gi.repository import Pango
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.status.set_max_width_chars(38)
        self.status.connect("notify::label", lambda label, _: label.set_tooltip_text(label.get_text()))
        self.footer.pack_start(self.status, True, True, 0)
        self.presets = Gtk.Box(spacing=5)
        self.footer.add(self.presets)
        for name in ("Center", "Top right", "Tour"):
            preset = Gtk.Button(label=name)
            preset.get_style_context().add_class("preset")
            preset.connect("clicked", lambda _, key=name: self.run_guide(key))
            self.presets.add(preset)

        self.find_button = Gtk.Button(label="Find")
        self.find_button.get_style_context().add_class("preset")
        describe(self.find_button, "Find on shared screen with " + self.idle)
        self.find_button.connect("clicked", lambda _: self.find(self.entry.get_text().strip()))
        self.presets.add(self.find_button)
        self.provider_button = button("emblem-system-symbolic", "Vision provider settings", self.choose_provider)
        self.presets.add(self.provider_button)
        self.follow_button = Gtk.Button(label="Follow")
        self.follow_button.get_style_context().add_class("preset")
        self.follow_button.connect("clicked", self.toggle_follow)
        self.footer.add(self.follow_button)
        self.update_follow_button()
        self.answer = Gtk.Label(xalign=0)
        self.answer.set_line_wrap(True)
        self.answer.set_max_width_chars(48)
        self.answer.set_selectable(True)
        self.answer.set_margin_start(6)
        self.answer.set_margin_end(6)
        self.answer.set_no_show_all(True)
        self.box.add(self.answer)
        self.preview = Gtk.Fixed(name="preview")
        self.preview.set_size_request(300, 194)
        self.preview.set_margin_start(5)
        self.preview.set_margin_bottom(4)
        self.preview_image = Gtk.Image()
        self.preview.put(self.preview_image, 0, 0)
        self.preview_icon = Gtk.Image.new_from_pixbuf(image(cursor()))
        self.preview_icon.set_no_show_all(True)
        self.preview.put(self.preview_icon, 0, 0)
        self.preview.set_no_show_all(bool(self.marker))
        self.box.add(self.preview)

        self.connect("key-press-event", self.key)
        self.connect("destroy", self.cleanup)
        self.display = self.get_display()
        self.monitor_signals = [
            self.display.connect(name, self.monitors_changed)
            for name in ("monitor-added", "monitor-removed")
        ]
        self.monitor_geometry_signals = []
        self.watch_monitors()
        self.connect("unmap", self.unmapped)
        self.connect("configure-event", self.configured)
        self.connect("window-state-event", self.window_state)
        self.orb_time = 0
        self.timer = 0
        self.update_motion()
        self.show_all()
        self.entry.grab_focus()
        self.place_floating_panel()

    def place_floating_panel(self):
        if self.marker:
            monitor = self.display.get_primary_monitor() or self.display.get_monitor(0)
            area = monitor.get_workarea()
            width, height = self.get_size()
            preferred = self.box.get_preferred_size()[1]
            width, height = max(width, preferred.width), max(height, preferred.height)
            preferences = self.preferences
            position = (preferences.position if preferences and preferences.position
                        else (area.x + (area.width - width) // 2, area.y + 14))
            self.move(*restore_position((*position, width, height), self.workareas())[:2])

    def window_state(self, _, event):
        if event.new_window_state & Gdk.WindowState.ICONIFIED:
            self.stop()

    def watch_monitors(self):
        for monitor, signal_id in self.monitor_geometry_signals:
            monitor.disconnect(signal_id)
        self.monitor_geometry_signals = []
        for index in range(self.display.get_n_monitors()):
            monitor = self.display.get_monitor(index)
            for prop in ("geometry", "workarea", "scale-factor"):
                if monitor.find_property(prop) is not None:
                    self.monitor_geometry_signals.append(
                        (monitor, monitor.connect("notify::" + prop, self.display_changed)))

    def monitors_changed(self, *_):
        self.watch_monitors()
        self.display_changed()

    def display_changed(self, *_):
        self.stop("Display changed")
        if self.marker:
            self.move(*restore_position(self.panel_rect(), self.workareas())[:2])

    def workareas(self):
        return [(a.x, a.y, a.width, a.height) for a in
                (self.display.get_monitor(i).get_workarea()
                 for i in range(self.display.get_n_monitors()))]

    def panel_rect(self):
        return (*self.get_position(), *self.get_size())

    def unmapped(self, *_):
        if not self.capture_hidden and not self.destroying:
            self.stop()

    def configured(self, *_):
        if self.dragging:
            self.schedule_position_save()
        return False

    def schedule_position_save(self):
        if self.save_timer:
            GLib.source_remove(self.save_timer)
        self.save_timer = GLib.timeout_add(450, self.save_position)

    def save_position(self):
        self.save_timer = 0
        self.dragging = False
        if self.preferences and self.marker and not self.capture_hidden:
            self.preferences.position = tuple(self.get_position())
            self.preferences.save()
        return False

    def hide_for_capture(self, relinquish_focus=False):
        if self.capture_hidden or self.destroying or not self.get_mapped():
            return False
        self.capture_hidden = True
        self.capture_position = self.get_position() if self.marker else None
        # Unmapping a managed XWayland window lets the compositor place it
        # again. Keep the floating panel mapped, with its original position
        # and keyboard focus, while making it transparent and click-through.
        self.capture_transparent = bool(self.marker and self.get_screen().is_composited() and not relinquish_focus)
        if self.capture_transparent:
            window = self.get_window()
            self.capture_opacity = Gtk.Widget.get_opacity(self)
            self.capture_pass_through = window.get_pass_through()
            window.set_pass_through(True)
            Gtk.Widget.set_opacity(self, 0.0)
        else:
            self.hide()
        self.get_display().flush()
        return True

    def capture_is_clear(self):
        if not self.capture_hidden:
            return False
        if self.capture_transparent:
            return (self.get_mapped() and self.get_screen().is_composited()
                    and Gtk.Widget.get_opacity(self) == 0.0)
        return not self.get_mapped()

    def restore_after_capture(self):
        if not self.capture_hidden:
            return
        if not self.destroying:
            if self.capture_transparent:
                Gtk.Widget.set_opacity(self, self.capture_opacity)
                window = self.get_window()
                if window:
                    window.set_pass_through(self.capture_pass_through)
            else:
                previous = self.get_focus_on_map()
                self.set_focus_on_map(False)
                self.show()
                self.set_focus_on_map(previous)
            if self.capture_position and tuple(self.get_position()) != tuple(self.capture_position):
                self.move(*self.capture_position)
            self.get_display().flush()
        self.capture_hidden = False
        self.capture_transparent = False
        self.capture_position = None

    def move_clear_of_target(self, point, area, workareas=None):
        x, y = pixel(point, area[2], area[3])
        current = self.panel_rect()
        target = (area[0]+x-36, area[1]+y-36, 72, 72)
        safe = avoid_target(current, target, self.workareas() if workareas is None else workareas)
        if safe != current:
            self.move(*safe[:2])
        return not intersects(safe, target)

    def drag(self, widget, event):
        if event.button == 1:
            self.stop()
            if self.preferences and self.marker:
                self.dragging = True
                self.schedule_position_save()
            self.begin_move_drag(1, int(event.x_root), int(event.y_root), event.time)
            return True
        return False

    def key(self, _, event):
        if event.keyval == Gdk.KEY_F8 and not self.compact:
            return self.voice.key_down(event)
        if event.keyval == Gdk.KEY_Escape:
            if (self.playback or self.search or self.voice.listener.turn or self.voice.held or self.voice.draft
                    or (self.app_control and self.app_control.box.get_visible())
                    or (self.desktop_control and self.desktop_control.stop_btn.get_sensitive())):
                self.stop()
            else:
                self.toggle()
            return True
        if event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_q:
            self.close()
            return True
        return False

    def toggle(self):
        self.stop()
        if self.app_control:
            self.app_control.box.hide()
        old_width = self.get_size().width
        x, y = self.get_position()
        self.compact = not self.compact
        for widget in (self.controls, self.footer):
            widget.set_visible(not self.compact)
        if self.desktop_control:
            self.desktop_control.box.set_visible(not self.compact)
        self.preview.set_visible(not self.marker and not self.compact)
        style = self.box.get_style_context()
        if self.compact:
            style.add_class("compact")
            self.orb.grab_focus()
        else:
            style.remove_class("compact")
            self.entry.grab_focus()
        describe(self.orb, "Open command bar" if self.compact else "Collapse to orb")
        preferred = self.box.get_preferred_size()[1]
        width, height = preferred.width, preferred.height
        self.resize(width, height)
        if self.marker:
            area = self.get_area()
            new_x = x + (old_width - width) // 2
            self.move(max(area.x, min(new_x, area.x + area.width - width)),
                      max(area.y, min(y, area.y + area.height - height)))

    def motion_toggle(self):
        self.reduced = not self.reduced
        if self.preferences:
            self.preferences.reduced_motion = self.reduced
            self.preferences.save()
        self.stop()
        self.update_motion()

    def update_motion(self):
        icon = "media-playback-start-symbolic" if self.reduced else "media-playback-pause-symbolic"
        self.motion.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        describe(self.motion, "Enable animation" if self.reduced else "Reduce motion")
        self.art.set_from_pixbuf(orb_frame(0, False))
        self.update_timer()

    def update_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.playback or not self.reduced:
            self.timer = GLib.timeout_add(16 if self.playback else 66, self.tick)

    def clear_error(self, field):
        if self.status.get_style_context().has_class("error"):
            self.status.get_style_context().remove_class("error")
            self.status.set_text(self.idle)
            self.presets.show()

    def match_monitor(self, props, size):
        if self.marker is None or props.get("source_type") != 1:
            return None
        position, logical = props.get("position"), props.get("size")
        if not position or not logical:
            return None
        matches = []
        for index in range(self.display.get_n_monitors()):
            bounds = self.display.get_monitor(index).get_geometry()
            if (bounds.x, bounds.y) == tuple(position) and (bounds.width, bounds.height) == tuple(logical):
                if abs(size[0] / size[1] - bounds.width / bounds.height) < .01:
                    matches.append((bounds.x, bounds.y, bounds.width, bounds.height))
        return matches[0] if len(matches) == 1 else None

    def needs_concealment(self, area, size, point=None):
        if area is None:
            return True
        x, y, w, h = self.panel_rect()
        panel = (x-4, y-4, w+8, h+8)
        if point is None:
            return intersects(panel, area)
        from vision import target_patch
        l, t, r, b = target_patch(size, point)
        ax, ay, aw, ah = area
        # Cover the complete verification patch, accounting for the
        # source-to-desktop scale and the self-mask padding.
        patch = (ax+l*aw/size[0], ay+t*ah/size[1],
                 (r-l)*aw/size[0], (b-t)*ah/size[1])
        return intersects(panel, patch)

    def mask_panel(self, frame, area):
        regions = list(self.masks)
        from screencast import mask_regions
        mask_regions(frame, regions)
        if area is None or self.capture_is_clear():
            return regions
        x, y = self.get_position()
        width, height = self.get_size()
        left, top, w, h = area
        if not intersects((x, y, width, height), area):
            return regions
        sx, sy = frame.width / w, frame.height / h
        frame.paste("black", (int((x-left-4)*sx), int((y-top-4)*sy),
                              int((x-left+width+4)*sx), int((y-top+height+4)*sy)))

        regions.append(((x-left-4)/w, (y-top-4)/h, (x-left+width+4)/w, (y-top+height+4)/h))
        return regions

    def show_answer(self, answer):
        self.sharing("Screen explanation · Gemini")
        self.answer.set_text(answer)
        self.answer.show()
        self.voice.speak(answer)

    def clear_hint(self):
        self.voice.narrator.cancel()
        self.answer.set_text("")
        if self.answer.get_visible():
            self.answer.hide()
            self.resize(1, 1)
        self.playback = None
        if self.marker:
            self.marker.hide()
            self.brackets.hide()
        self.preview_icon.hide()
        self.preview_image.clear()
        if self.snapshot:
            self.snapshot = False
            self.preview.set_size_request(300, 194)
            self.preview.set_visible(not self.marker)
            self.resize(1, 1)

    def choose_provider(self):
        self.voice.cancel()
        if self.search:
            return
        from providers import GEMINI, GROQ, NVIDIA
        modes = {"offline": None, "gemini": {"models": GEMINI},
                 "groq": {"models": (GROQ,)}, "nvidia": {"models": NVIDIA}}
        labels = {"offline": "Offline vision", "gemini": "Gemini", "groq": "Groq", "nvidia": "NVIDIA"}
        initial = self.provider.lower() if self.cloud else "offline"
        if self.cloud:
            modes[initial] = self.model
        if self.local_model:
            modes["ollama"] = self.local_model
            labels["ollama"] = "Ollama · " + self.local_model
            if self.model == self.local_model:
                initial = "ollama"
        dialog = Gtk.Dialog(title="Vision provider", transient_for=self, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Select", Gtk.ResponseType.OK)
        choices = Gtk.ComboBoxText()
        for name, label in labels.items():
            choices.append(name, label)
        choices.set_active_id(initial)
        dialog.get_content_area().add(choices)
        dialog.show_all()
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                selection = choices.get_active_id()
                self.model = modes[selection]
                self.cloud = isinstance(self.model, dict)
                self.provider = cloud_name(self.model) if self.cloud else ""
                self.engine = None
                self.idle = labels[selection] + (" cloud" if self.cloud else "")
                describe(self.find_button, "Find on shared screen with " + self.idle)
                self.stop()
        finally:
            dialog.destroy()

    def confirm_cloud(self, follow=False, desktop=False):
        from credentials import credential
        name = self.provider
        from providers import GEMINI
        info = {"Groq": "https://console.groq.com/docs/vision",
                "Gemini": "https://ai.google.dev/gemini-api/terms",
                "NVIDIA": "https://build.nvidia.com/"}
        detail = {"Groq": "One image per request. ",
                  "Gemini": "Google receives up to two requests per Find. An explanation sends the current masked screen and your question in one request. ",
                  "NVIDIA": "Find may use two requests including overlapping crops. "}
        from vision import VisionError
        dialog = Gtk.Dialog(title=f"Share with {name}", transient_for=self, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Choose monitor…" if desktop else "Choose source…", Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        box.set_border_width(16)
        box.set_spacing(12)
        description = (
            "When local accessibility matching cannot resolve Find, your question and a masked image of the selected "
            f"source may be sent to {name}. " + detail[name] + f"{name}’s data " +
            "terms and API charges apply. Avoid private content. Stop ends sharing "
            "but cannot recall sent images. " + ("Follow expires after 90 seconds." if follow else
            "Enter searches the same source until you stop sharing or the timer expires."))
        if desktop:
            observations = ("masked window images, and visible accessibility labels and states"
                            if name == "Gemini" else "masked images of the selected monitor")
            description = (f"{name} may receive your instruction, recent task context, {observations} "
                           "to choose actions, locate controls and check outcomes. "
                           f"{name}’s data terms and API charges apply. Stop ends the control session.")
        notice = Gtk.Label(xalign=0, label=description)
        notice.set_max_width_chars(48)
        notice.set_line_wrap(True)
        box.add(notice)
        if follow:
            tracking = Gtk.Label(xalign=0, label=(
                "Follow checks for changes locally. When the target moves or disappears, "
                f"automatic searches may send the masked source and question to {name} "
                "up to twice per minute. Pause suspends processing. Stop ends the share."))
            tracking.set_max_width_chars(48)
            tracking.set_line_wrap(True)
            box.add(tracking)
        terms = Gtk.LinkButton.new_with_label(info[name],
                                              f"{name} API information")
        box.add(terms)
        if name == "Gemini":
            choices = Gtk.ComboBoxText()
            choices.append("auto", "Auto · Flash Lite first, then Flash")
            for model in GEMINI:
                choices.append(model, model)
            current = self.model["models"]
            choices.set_active_id(current[0] if len(current) == 1 else "auto")
            box.add(choices)
        else:
            box.add(Gtk.Label(label=self.model["models"][0], xalign=0))
        if not follow and not desktop:
            reuse = Gtk.CheckButton(label="Keep this source shared for 15 minutes instead of 90 seconds")
            reuse.set_active(True)
            box.add(reuse)
        change = Gtk.CheckButton(label="Enter a new key instead of using the Linux keyring")
        box.add(change)
        key = Gtk.Entry()
        key.set_visibility(False)
        key.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        key.set_placeholder_text(f"{name} key · saved to your Linux keyring")
        box.add(key)
        change.connect("toggled", lambda button: key.set_visible(button.get_active()))
        dialog.show_all()
        key.hide()
        try:
            while True:
                if dialog.run() != Gtk.ResponseType.OK:
                    return False
                if change.get_active():
                    value = key.get_text().strip()
                    key.set_text("")
                    if not value:
                        key.grab_focus()
                        continue
                    credential("store", value, provider=name.lower())
                else:
                    try:
                        credential(provider=name.lower())
                    except VisionError as exc:
                        if str(exc) != f"Set {name} key first":
                            raise
                        change.set_active(True)
                        key.grab_focus()
                        continue
                break
            if name == "Gemini":
                selected = choices.get_active_id()
                self.model = {"models": GEMINI if selected == "auto" else (selected,)}
            if not follow and not desktop:
                self.find_share_seconds = 900 if reuse.get_active() else 90
            return True
        except VisionError as exc:
            self.status.set_text(str(exc))
            return False
        finally:
            dialog.destroy()

    def request_window_title(self):
        dialog = Gtk.Dialog(title="Pair an accessible window", transient_for=self, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Visual only", Gtk.ResponseType.NO)
        pair = dialog.add_button("Pair for this search", Gtk.ResponseType.OK)
        pair.set_sensitive(False)
        box = dialog.get_content_area()
        box.set_border_width(16)
        box.set_spacing(10)
        notice = Gtk.Label(xalign=0, label=(
            "Enter the exact visible title of the window you will share. Allow local "
            "access to its control names and positions for this search. If the title "
            "or dimensions cannot be matched, Find uses visual recognition."))
        notice.set_max_width_chars(48)
        notice.set_line_wrap(True)
        box.add(notice)
        entry = Gtk.Entry()
        entry.set_max_length(120)
        entry.set_placeholder_text("Window title")
        entry.connect("changed", lambda field: pair.set_sensitive(len(field.get_text().strip()) >= 4))
        box.add(entry)
        dialog.show_all()
        try:
            response = dialog.run()
            if response == Gtk.ResponseType.NO:
                return ""
            return entry.get_text().strip() if response == Gtk.ResponseType.OK else None
        finally:
            dialog.destroy()

    def update_follow_button(self):
        following = self.search and self.search.follow
        paused = following and self.search.paused
        label = ("Resume" if paused else "Pause") if following else "Follow"
        self.follow_button.set_sensitive(not following or bool(self.search.expiry))
        self.follow_button.set_label(label)
        describe(self.follow_button, label + " target tracking on the selected source")
        self.follow_button.set_visible(bool(following or not self.search))
        self.entry.set_sensitive(not paused)

    def toggle_follow(self, _):
        if self.search is None:
            self.find(self.entry.get_text().strip(), follow=True)
        elif self.search.follow:
            if self.search.paused:
                self.search.resume()
            else:
                self.search.pause()

    def find(self, text, follow=False):
        self.voice.cancel()
        if self.app_control and self.app_control.box.get_visible():
            self.app_control.stop()
            self.app_control.box.hide()
        if self.search and self.search.paused:
            return
        if not text:
            self.status.set_text("Type a target, then press Find")
            self.status.get_style_context().add_class("error")
            self.presets.hide()
            self.entry.grab_focus()
            return
        if self.search:
            if self.search.ask(text):
                self.entry.set_text("")
            return
        from conversation import Conversation, ContextError
        try:
            context = Conversation()
            if context.explanation(text) and self.provider != "Gemini":
                raise ContextError("Choose Gemini to explain shared content")
            context.resolve(text)
        except ContextError as error:
            self.status.set_text(str(error))
            return
        title = ""
        if self.pair_window and not self.search:
            title = self.request_window_title()
            if title is None:
                return
        if self.cloud and not self.search and not self.confirm_cloud(follow):
            return
        self.clear_hint()
        self.entry.set_text("")
        try:
            from search import Search
            self.search = Search(self, self.model, follow=follow)
            self.search.start(text, title, window_only=follow and self.marker is None)
        except (ImportError, ValueError, GLib.Error, RuntimeError):
            self.stop("Check capture dependencies")

    def offer_retry(self, question):
        # A new capture always goes through the user-facing picker.
        if not self.entry.get_text():
            self.entry.set_text(question)
            self.entry.select_region(0, -1)

    def sharing(self, message):
        self.update_follow_button()
        engine = self.engine or (self.provider + " cloud" if self.cloud else ("Ollama" if self.model else "Offline vision"))
        if engine == "OCR":
            engine = "Offline vision"
        if self.search and not self.search.coordinator.available:
            engine += " (Python)"
        prefix = "" if message.startswith(("NVIDIA ", "Groq ", "Gemini ")) else f"{engine}  ·  "
        self.status.set_text(f"● {prefix}{message}")
        self.presets.hide()
        self.go.set_image(Gtk.Image.new_from_icon_name("media-playback-stop-symbolic", Gtk.IconSize.BUTTON))
        self.go.get_style_context().add_class("busy")
        describe(self.go, "Stop screen sharing (Escape)")

    def found(self, frame, point, area):
        following = self.search and self.search.follow
        self.sharing("Following target" if following else "Sharing · Enter to find again")
        if area and following and (frame.width < 128 or frame.height < 80):
            area = None
        if area and self.move_clear_of_target(point, area):
            self.area = Gdk.Rectangle()
            self.area.x, self.area.y, self.area.width, self.area.height = area
            if following:
                self.brackets.fit_patch(self.area, frame.size)
                self.brackets.place(point, self.area)
                return
            self.playback = Playback(Guide("Found", (point,)), time.monotonic(), self.reduced)
            self.update_timer()
            self.tick()
            return
        # Letterbox the selected source. Window streams have no trusted desktop origin.
        self.snapshot = True
        width = max(300, self.get_size().width - 32)
        frame.thumbnail((width - 44, 240))
        height = frame.height + 48
        self.preview.set_size_request(width, height)
        pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(frame.tobytes()), GdkPixbuf.Colorspace.RGB, False,
            8, frame.width, frame.height, frame.width * 3)
        self.preview_image.set_from_pixbuf(pixbuf)
        self.preview.move(self.preview_image, 20, 20)
        self.preview.move(self.preview_icon, *pixel(point, frame.width, frame.height))
        self.preview.show()
        self.preview_image.show()
        self.preview_icon.show()
        self.sharing("Following · preview" if following else "Sharing · snapshot")

    def on_enter(self, field):
        if field.get_text().strip():
            self.run_guide(field.get_text())
        else:
            self.submit()

    def submit(self):
        if self.playback or self.search or self.voice.listener.turn or self.voice.held:
            self.stop()
        else:
            self.run_guide(self.entry.get_text())

    def run_guide(self, command):
        self.voice.cancel()
        text = command.strip()
        if text.lower() in ("stop", "clear"):
            self.stop()
            self.entry.set_text("")
            return
        if self.app_control and self.app_control.command(text):
            return
        if self.desktop_control and self.desktop_control.command(text):
            return
        if parse_mouse_request(text):
            # Keep an existing capture grant available for a subsequent Find.
            self.status.set_text("Guide mode · desktop mouse control unavailable")
            return
        if self.search:
            self.find(text)
            return
        self.stop()
        try:
            guide = self.source.resolve(text or "center")
        except ValueError:
            self.find(text)
            return
        self.entry.set_text("")
        self.status.set_text(guide.label)
        self.playback = Playback(guide, time.monotonic(), self.reduced)
        self.area = self.get_area() if self.marker else None
        if self.area and len(guide.points) == 1:
            area = (self.area.x, self.area.y, self.area.width, self.area.height)
            self.move_clear_of_target(guide.points[0], area, [area])
        self.go.set_image(Gtk.Image.new_from_icon_name("media-playback-stop-symbolic", Gtk.IconSize.BUTTON))
        self.go.get_style_context().add_class("busy")
        describe(self.go, "Stop guidance (Escape)")
        self.update_timer()
        self.tick()

    def get_area(self):
        return self.display.get_monitor_at_window(self.get_window()).get_workarea()

    def tick(self):
        now = time.monotonic()
        if not self.reduced and now >= self.orb_time:
            index = int(now * 15) % 120
            self.art.set_from_pixbuf(orb_frame(index, self.playback is not None))
            self.orb_time = now + .032
        if self.playback:
            point = self.playback.sample(now)
            if point is None:
                if self.search or self.desktop_control:
                    self.clear_hint()
                    self.update_timer()
                else:
                    self.stop()
                return False
            if self.marker:
                if not self.search and not self.get_area().equal(self.area):
                    self.display_changed()
                    return False
                self.marker.place(point, self.area)
            else:
                width = self.preview.get_allocated_width()
                height = self.preview.get_allocated_height()
                x, y = pixel(point, max(1, width - 64), max(1, height - 64))
                self.preview.move(self.preview_icon, x+12, y+12)
                self.preview_icon.show()
        return True

    def stop(self, message=None):
        if self.desktop_control:
            self.desktop_control.stop(message or "")
        if self.app_control:
            self.app_control.stop(message or "")
        self.voice.listener.close_paused()
        self.voice.cancel()
        if self.voice.draft:
            self.entry.set_text("")
        if self.search:
            self.search.close()
            self.search = None
        self.clear_hint()
        self.update_follow_button()
        self.status.set_text(message or self.idle)
        style = self.status.get_style_context()
        if message:
            style.add_class("error")
        else:
            style.remove_class("error")
        self.presets.show()
        self.go.get_style_context().remove_class("busy")
        self.go.set_image(Gtk.Image.new_from_icon_name("go-up-symbolic", Gtk.IconSize.BUTTON))
        describe(self.go, "Show pointer")
        self.update_timer()

    def cleanup(self, *_):
        if self.desktop_control:
            self.desktop_control.close()
        if self.app_control:
            self.app_control.close()
        self.voice.shutdown()
        self.destroying = True
        if self.save_timer:
            GLib.source_remove(self.save_timer)
            self.save_timer = 0
        if self.search:
            self.search.close()
            self.search = None
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        for handler in self.monitor_signals:
            self.display.disconnect(handler)
        for monitor, handler in self.monitor_geometry_signals:
            monitor.disconnect(handler)
        self.monitor_geometry_signals.clear()
        if self.marker:
            self.marker.window.destroy()
            self.brackets.window.destroy()


def mask_rect(value):
    try:
        left, top, right, bottom = map(int, value.split(","))
        if 0 <= left < right <= 100 and 0 <= top < bottom <= 100:
            return (left / 100, top / 100, right / 100, bottom / 100)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected left,top,right,bottom percentages within 0–100")


def launch(floating, model=None, masks=(), pair_window=False, app_control=False, desktop_control=False):
    if not Gtk.init_check()[0]:
        raise SystemExit("Cannot open display. Run inside your desktop session or omit --floating.")
    # The panel's display is already connected. Let launched apps inherit
    # the desktop session's backend preference.
    if _FLOATING_BACKEND:
        if _DESKTOP_GDK_BACKEND is None:
            os.environ.pop("GDK_BACKEND", None)
        else:
            os.environ["GDK_BACKEND"] = _DESKTOP_GDK_BACKEND
    css = Gtk.CssProvider()
    css.load_from_path(str(Path(__file__).with_name("panel.css")))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    if app_control and "Wayland" not in type(Gdk.Display.get_default()).__name__:
        raise SystemExit("Editor control preview requires a native Wayland session.")
    mode = "Floating" if floating else "Preview"
    provider = cloud_name(model) if isinstance(model, dict) else ("Ollama" if model else "OCR")
    import hashlib
    config = (model, masks, pair_window, "editor" if app_control else "desktop" if desktop_control else "guide")
    configuration = hashlib.sha256(repr(config).encode()).hexdigest()[:16]
    app = Gtk.Application(application_id=f"org.example.DesktopAssistant.{mode}.{provider}.c{configuration}",
                          flags=Gio.ApplicationFlags.FLAGS_NONE)

    def activate(application):
        panel = application.get_active_window()
        if panel is None:
            panel = Panel(application, LocalGuide(), floating, model, masks, Preferences.load())
            panel.pair_window = pair_window
            if app_control:
                from app_control_panel import AppControl
                panel.app_control = AppControl(panel, image, image(cursor()))
            if desktop_control:
                from desktop_control import DesktopControl
                panel.desktop_control = DesktopControl(panel)
                panel.place_floating_panel()
        if panel.compact:
            panel.toggle()
        panel.present()

    app.connect("activate", activate)
    try:
        from gi.repository import GLibUnix
        add_signal = GLibUnix.signal_add
    except ImportError:
        add_signal = GLib.unix_signal_add
    for sig in (signal.SIGTERM, signal.SIGINT):
        add_signal(GLib.PRIORITY_DEFAULT, sig, app.quit)
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-control", action="store_true", help="Enable experimental GNOME Text Editor control")
    parser.add_argument("--desktop-control", action="store_true",
                        help="Enable opt-in RemoteDesktop + libei mouse and keyboard control for any open app")
    parser.add_argument("--pair-window", action="store_true", help="Offer one-search AT-SPI pairing by visible window title")
    parser.add_argument("--floating", action="store_true", help="Use X11/XWayland for desktop overlay")
    parser.add_argument("--mouse-fixture", choices=("review", "smoke"),
                        help="Run the offline cooperating GTK mouse fixture")
    parser.add_argument("--mouse-workspace", choices=("review", "smoke"),
                        help="Run native mouse gestures in the private Wayland workspace")
    from nvidia_vision import DEFAULTS
    providers = parser.add_mutually_exclusive_group()
    from providers import GEMINI
    providers.add_argument("--gemini", nargs="?", const="auto", choices=("auto", *GEMINI))
    providers.add_argument("--gemini-key", choices=("store", "clear"))
    providers.add_argument("--groq", action="store_true", help="Opt into Groq vision")
    providers.add_argument("--groq-key", choices=("store", "clear"))
    providers.add_argument("--nvidia", action="store_true",
                           help="Opt into NVIDIA Nemotron vision guidance")
    providers.add_argument("--nvidia-key", choices=("store", "clear"), help="Manage the Linux keyring entry")
    providers.add_argument("--ollama", metavar="MODEL", help="Opt into a local Ollama vision model on port 11434")
    parser.add_argument("--mask", type=mask_rect, action="append", default=[],
                        help="Black out left,top,right,bottom percentages of the selected source. Repeatable.")
    args = parser.parse_args()
    if args.mouse_workspace:
        if any((args.floating, args.app_control, args.desktop_control, args.mouse_fixture, args.pair_window, args.mask,
                args.ollama, args.nvidia, args.groq, args.gemini, args.nvidia_key, args.groq_key, args.gemini_key)):
            parser.error("--mouse-workspace runs as a separate local Wayland mode")
        from mouse_workspace import launch_workspace
        try:
            launch_workspace(args.mouse_workspace == "smoke")
        except OSError as exc:
            raise SystemExit(f"Could not open the private Wayland workspace. Run "
                             f"native/linux/build_mouse_workspace.sh and check the wlroots 0.19 runtime. {exc}")
        raise SystemExit(0)
    if args.app_control and (args.floating or args.mouse_fixture or args.desktop_control):
        parser.error("--app-control requires the regular Wayland preview")
    if args.desktop_control and args.mouse_fixture:
        parser.error("--desktop-control cannot be combined with --mouse-fixture")
    if args.mouse_fixture:
        if any((args.floating, args.pair_window, args.mask, args.ollama, args.nvidia,
                args.groq, args.gemini, args.nvidia_key, args.groq_key, args.gemini_key)):
            parser.error("--mouse-fixture is an offline fixture mode")
        from mouse_peer import launch_fixture
        launch_fixture(args.mouse_fixture == "smoke")
        raise SystemExit(0)
    if args.ollama and ("cloud" in args.ollama.lower() or len(args.ollama) > 100):
        parser.error("Use a locally installed vision model")
    if args.nvidia_key or args.groq_key or args.gemini_key:
        from credentials import credential
        from vision import VisionError
        try:
            provider = "gemini" if args.gemini_key else "groq" if args.groq_key else "nvidia"
            credential(args.gemini_key or args.groq_key or args.nvidia_key, provider=provider)
        except VisionError as exc:
            raise SystemExit(str(exc))
        raise SystemExit(0)
    model = args.ollama
    if args.gemini:
        model = {"models": GEMINI if args.gemini == "auto" else (args.gemini,)}
    if args.groq:
        from groq_vision import MODEL
        model = {"models": (MODEL,)}
    if args.nvidia:
        model = {"models": DEFAULTS}
    raise SystemExit(launch(args.floating, model, args.mask, args.pair_window, args.app_control, args.desktop_control))
