"""Local review for actions in an explicitly selected editor window."""
from concurrent.futures import ThreadPoolExecutor
from re import match
from time import monotonic

from gi.repository import GLib, Gtk
from PIL import Image, ImageDraw

from app_actions import ERRORS, LocalApproval, execute, inspect, parse, windows
from mouse_control import LEASE_SECONDS, REVIEW_SECONDS
from mouse_lock import SessionLock


def layout_preview(proposal):
    width, height = proposal.size
    scale = min(320 / width, 185 / height)
    frame = Image.new("RGB", (max(1, round(width * scale)), max(1, round(height * scale))), "#222a35")
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, frame.width - 1, frame.height - 1), outline="#708093")
    x, y, w, h = proposal.target
    draw.rectangle((x * scale, y * scale, (x + w) * scale, (y + h) * scale),
                   fill="#345779", outline="#8bd2ff")
    return frame, ((x + w / 2) * scale, (y + h / 2) * scale)


CURSOR_HOTSPOT = 20


class AppControl:
    def __init__(self, panel, image, cursor):
        self.panel = panel
        self.make_image = image
        self.cursor = cursor
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="editor-accessibility")
        self.future = self.approval = self.offer = self.selected = None
        self.lease = self.review_until = 0
        self.generation = 0
        self.closed = False
        self.windows = []

        self.open = Gtk.Button(label="Editor control")
        panel.footer.add(self.open)
        self.open.show()
        self.open.connect("clicked", self.toggle)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=6)
        panel.box.add(self.box)
        row = Gtk.Box(spacing=4)
        self.box.add(row)
        self.choices = Gtk.ComboBoxText()
        row.pack_start(self.choices, True, True, 0)
        refresh = Gtk.Button(label="Refresh")
        self.enable = Gtk.Button(label="Enable control")
        self.approve = Gtk.Button(label="Approve once")
        stop = Gtk.Button(label="Stop control")
        for button in (refresh, self.enable, self.approve, stop):
            row.add(button)
        self.status = Gtk.Label(label="Guide mode", xalign=0, wrap=True)
        self.status.set_max_width_chars(55)
        self.box.add(self.status)
        self.map = Gtk.Fixed()
        self.diagram = Gtk.Image()
        self.marker = Gtk.Image.new_from_pixbuf(cursor)
        self.map.put(self.diagram, 0, 0)
        self.map.put(self.marker, 0, 0)
        self.box.add(self.map)
        self.map.set_no_show_all(True)
        self.box.set_no_show_all(True)
        self.choices.connect("changed", self.select)
        refresh.connect("clicked", lambda *_: self.refresh())
        self.enable.connect("clicked", self.arm)
        self.approve.connect("clicked", self.dispatch)
        stop.connect("clicked", lambda *_: self.stop())
        panel.entry.connect("changed", self.edited)
        panel.connect("notify::is-active", self.focus)
        self.lock = SessionLock(self.lock_changed)
        self.update()
        self.timer = GLib.timeout_add(100, self.tick)

    def toggle(self, *_):
        if self.box.get_visible():
            self.stop()
            self.box.hide()
            return
        self.panel.stop()
        self.box.show_all()
        self.box.show()
        self.refresh()

    def refresh(self):
        self.stop()
        self.run(windows, self.listed, "Looking for open GNOME Text Editor windows…")

    def listed(self, windows_found):
        self.windows = windows_found
        self.choices.remove_all()
        self.selected = None
        for window in windows_found:
            self.choices.append_text(f"{window.title} · window {len(self.choices.get_model()) + 1}")
        self.choices.set_active(-1)
        self.status.set_text("Select an editor window · Guide mode" if windows_found
                             else "Open GNOME Text Editor, then refresh")
        self.update()

    def select(self, *_):
        self.stop()
        index = self.choices.get_active()
        self.selected = self.windows[index] if 0 <= index < len(self.windows) else None
        self.update()

    def focus(self, *_):
        if self.lease and not self.panel.is_active() and self.approval is None:
            self.stop("Panel lost focus")

    def lock_changed(self, unlocked):
        if not unlocked:
            self.stop("Desktop locked or lock state unavailable")
        self.update()

    def arm(self, *_):
        if self.selected and self.lock.unlocked and self.panel.is_active() and not self.future:
            self.lease = monotonic() + LEASE_SECONDS
            self.status.set_text("Control enabled · Click Document Properties, select a word, or scroll")
            self.panel.entry.grab_focus()
            self.update()

    def command(self, text):
        if not self.box.get_visible():
            return False
        command = parse(text)
        if command is None:
            if not match(r"^(click|(double|right|middle)[- ]click|drag|hover|activate|select|scroll)\b", text, flags=2):
                return False
            self.edited()
            self.status.set_text("Guide mode · this editor action is unavailable")
            return True
        self.edited()
        if not self.lease or monotonic() >= self.lease or not self.selected:
            self.status.set_text("Enable control for the selected editor window")
            return True
        selected = self.selected
        self.run(lambda: inspect(selected, command)[0], self.proposed, "Checking the target…")
        return True

    def proposed(self, proposal):
        if not self.lease or monotonic() >= self.lease:
            self.stop("Lease expired")
            return
        self.offer = proposal
        self.review_until = min(self.lease, monotonic() + REVIEW_SECONDS)
        frame, (x, y) = layout_preview(proposal)
        from gi.repository import GdkPixbuf
        pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(frame.tobytes()),
                                                GdkPixbuf.Colorspace.RGB, False, 8,
                                                frame.width, frame.height, frame.width * 3)
        self.diagram.set_from_pixbuf(pixbuf)
        self.map.set_size_request(frame.width + 64, frame.height + 64)
        self.map.move(self.diagram, CURSOR_HOTSPOT, CURSOR_HOTSPOT)
        self.map.move(self.marker, round(x), round(y))
        self.map.show_all()
        self.map.show()
        action, value = proposal.command
        intent = {"word": f"Select “{value}”", "scroll": f"Scroll {value} one step",
                  "click": f"Click {value} · opens its popover"}[action]
        self.status.set_text(f"{intent} in {proposal.window.title}\nWindow map · Approve within 10 seconds")
        self.update()

    def dispatch(self, *_):
        if not self.offer or monotonic() >= self.review_until or not self.panel.is_active():
            return
        proposal = self.offer
        self.offer = None
        approval = self.approval = LocalApproval(self.review_until)
        self.run(lambda: execute(proposal, approval.claim, approval.waiting), self.finished,
                 "Approved · return to the selected editor before approval expires")

    def finished(self, message):
        self.approval = None
        self.hide_marker()
        if message.startswith(("Blocked", "Outcome unknown", "Cancelled")):
            self.lease = 0
        self.status.set_text(message)
        self.update()

    def edited(self, *_):
        if self.offer or (self.future and self.lease) or self.approval:
            committed = self.invalidate()
            if committed:
                self.lease = 0
            status = "Outcome unknown · action already sent" if committed else "Command changed · review again"
            self.status.set_text(status)
            self.update()

    def hide_marker(self):
        self.map.hide()
        self.diagram.clear()

    def invalidate(self):
        self.generation += 1
        self.offer = None
        self.hide_marker()
        approval, self.approval = self.approval, None
        return approval.cancel() if approval else False

    def stop(self, reason=""):
        self.lease = 0
        committed = self.invalidate()
        if committed:
            status = "Outcome unknown · action already sent before Stop"
        elif reason:
            status = f"Guide mode · {reason}"
        else:
            status = "Guide mode"
        self.status.set_text(status)
        self.update()

    def tick(self):
        now = monotonic()
        if self.lease and now >= self.lease:
            self.stop("Lease expired")
        elif self.offer and now >= self.review_until:
            self.invalidate()
            self.status.set_text("Review expired · enter the request again")
        self.update()
        return True

    def update(self):
        remaining = max(0, int(self.lease - monotonic() + .999))
        label = f"Renew ({remaining}s)" if remaining else "Enable control"
        if self.enable.get_label() != label:
            self.enable.set_label(label)
        self.enable.set_sensitive(bool(self.selected and self.lock.unlocked and not self.future))
        self.approve.set_sensitive(bool(self.offer and not self.future and self.lease))

    def run(self, work, completed, message):
        if self.future:
            self.status.set_text("Waiting for the previous editor request to finish")
            return
        generation = self.generation
        self.status.set_text(message)
        self.future = self.executor.submit(work)
        self.future.add_done_callback(lambda future: GLib.idle_add(self.reply, future, generation, completed))
        self.update()

    def reply(self, future, generation, completed):
        if self.closed:
            return False
        self.future = None
        if generation == self.generation:
            try:
                result = future.result()
            except ERRORS as exc:
                self.hide_marker()
                self.status.set_text("Blocked · accessibility target unavailable" if not isinstance(exc, RuntimeError)
                                     else f"Blocked · {exc}")
            else:
                completed(result)
        self.update()
        return False

    def close(self):
        self.closed = True
        self.invalidate()
        self.lock.close()
        GLib.source_remove(self.timer)
        self.executor.shutdown(wait=False, cancel_futures=True)
