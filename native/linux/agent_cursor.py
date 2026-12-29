"""Click-through cursor presentation for desktop actions on XWayland."""

from dataclasses import dataclass
import io
import math
import time

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from guide import Point


SPEEDS = ("deliberate", "balanced", "fast")
_SPEED_FACTORS = {"deliberate": 1.45, "balanced": 1.0, "fast": .65}
_DEFAULT_POINT = Point(.5, .16)
_DEFAULT_HEADING = -2.2
_AMBIENT_STATES = {"listening", "thinking", "searching"}
_COLORS = {
    "idle": (.66, .84, 1),
    "listening": (.43, .94, .87),
    "thinking": (.72, .72, 1),
    "searching": (.61, .82, 1),
    "moving": (.47, .88, 1),
    "hover": (.49, .96, .93),
    "review": (1, .82, .45),
    "click": (.55, 1, .81),
    "typing": (.83, .78, 1),
    "scroll": (.59, .87, 1),
    "drag": (1, .80, .43),
    "completed": (.56, 1, .74),
    "failed": (1, .63, .50),
    "interrupted": (1, .74, .49),
}
_OUTLINE = (.045, .07, .13)


def hotspot(point, width, height):
    """Use the same normalized range as the EIS absolute pointer."""
    return round(point.x * (width - 1)), round(point.y * (height - 1))


@dataclass(frozen=True)
class CursorPath:
    start: tuple[int, int]
    end: tuple[int, int]
    control: tuple[float, float]
    duration: float

    @classmethod
    def between(cls, start, end, width, height, speed):
        x0, y0 = start
        x1, y1 = end
        dx, dy = x1 - x0, y1 - y0
        distance = math.hypot(dx, dy)
        bend = min(32, distance * .065) / max(1, distance)
        control = (max(0, min(width - 1, (x0 + x1) / 2 - dy * bend)),
                   max(0, min(height - 1, (y0 + y1) / 2 + dx * bend)))
        duration = min(.72, .16 + distance / 2400) * _SPEED_FACTORS[speed] if distance else 0
        return cls(start, end, control, duration)

    def sample(self, fraction):
        t = min(1, max(0, fraction))
        t = t * t * (3 - 2 * t)
        x, y = self.control
        x0, y0 = self.start
        x1, y1 = self.end
        cx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * x + t ** 2 * x1
        cy = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y + t ** 2 * y1
        dx = (1 - t) * (x - x0) + t * (x1 - x)
        dy = (1 - t) * (y - y0) + t * (y1 - y)
        heading = math.atan2(dy, dx) if dx or dy else _DEFAULT_HEADING
        return (cx, cy), heading


class AgentCursor:
    """Paint status and intent. Call from the GTK main context."""

    def __init__(self):
        self.window = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.window.set_name("agent-cursor")
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_keep_above(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_skip_taskbar_hint(True)
        screen = self.window.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None:
            self.window.set_visual(visual)

        css = Gtk.CssProvider()
        css.load_from_data(b"""
            #agent-cursor { background-color: transparent; }
            .agent-cursor-label {
                background-color: rgba(11, 20, 35, 0.95);
                color: #f4f8ff;
                border: 1px solid rgba(172, 208, 246, 0.55);
                border-radius: 8px;
                padding: 3px 7px;
                font-size: 11px;
                font-weight: 600;
            }
        """)
        self.window.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.fixed = Gtk.Fixed()
        self.image = Gtk.Image()
        self.label = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=23, xalign=0)
        self.label.get_style_context().add_class("agent-cursor-label")
        self.label.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.fixed.put(self.image, 0, 0)
        self.fixed.put(self.label, 0, 0)
        self.window.add(self.fixed)
        self.fixed.show()
        self.image.show()
        self.window.realize()
        self.window.get_window().set_pass_through(True)

        self.area = None
        self.point = None
        self.position = None
        self.state = "idle"
        self.reduced = False
        self.direction = None
        self.timer = 0
        self.closed = False

    def _set_area(self, area):
        geometry = (area.x, area.y, area.width, area.height)
        if geometry != self.area:
            self.point = None
            self.position = None
        self.area = geometry

    def show(self, area, state="idle", point=None, label="", reduced=False, direction=None):
        """Keep the marker visible until the coordinator changes its state."""
        if self.closed:
            return
        self._stop_timer()
        self._set_area(area)
        self.reduced = reduced
        self.direction = direction
        self.state = state
        self.point = point or self.point or _DEFAULT_POINT
        self.position = hotspot(self.point, area.width, area.height)
        self._set_label(label)
        self._render()
        self._ambient()

    def move(self, area, point, state="review", label="", speed="balanced", reduced=False,
             on_done=None, origin=None):
        """Travel to a hotspot. Call on_done only after arriving."""
        if self.closed:
            return
        self._stop_timer()
        self._set_area(area)
        self.reduced = reduced
        self.direction = None
        start = self.position
        if start is None:
            start = hotspot(origin or _DEFAULT_POINT, area.width, area.height)
        end = hotspot(point, area.width, area.height)
        path = CursorPath.between(start, end, area.width, area.height, speed)
        self._set_label(label)
        started = time.monotonic()

        def animate():
            now = time.monotonic()
            progress = 1 if self.reduced or not path.duration else min(1, (now - started) / path.duration)
            self.position, _ = path.sample(progress)
            if progress == 1:
                self.point = point
                self.position = end
                self.state = state
                self._render()
                self._ambient()
                if on_done:
                    on_done()
                return
            self.state = "drag" if state == "drag" else "moving"
            self._render(now=now)
            self._schedule(16, animate)

        animate()

    def pulse(self, state="click", count=1, on_done=None):
        """Mark an action at the last hotspot using one or two distinct cues."""
        if self.closed or self.position is None:
            return
        self._stop_timer()
        previous = self.state
        self.state = state
        count = min(2, max(1, count))
        started = time.monotonic()
        spacing = .19
        duration = .17

        def animate():
            elapsed = time.monotonic() - started
            if elapsed >= (count - 1) * spacing + duration:
                self.state = previous
                self._render()
                self._ambient()
                if on_done:
                    on_done()
                return
            index = min(count - 1, int(elapsed / spacing))
            progress = (elapsed - index * spacing) / duration
            self._render(ripple=min(1, progress) if progress < 1 else None)
            self._schedule(32 if self.reduced else 16, animate)

        animate()

    def _ambient(self):
        if self.reduced or self.state not in _AMBIENT_STATES:
            return

        def animate():
            self._render()
            self._schedule(40, animate)

        self._schedule(40, animate)

    def _schedule(self, interval, callback):
        def tick():
            self.timer = 0
            callback()
            return False

        self.timer = GLib.timeout_add(interval, tick)

    def _stop_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _set_label(self, text):
        self.label.set_text(" ".join(text.split())[:64])
        self.label.set_visible(bool(self.label.get_text()))

    def hide(self):
        """Remove the overlay for capture while retaining the hotspot."""
        self._stop_timer()
        if not self.closed:
            self.window.hide()

    def cancel(self):
        """Cancel any reveal or animation without firing its callback."""
        if self.closed:
            return
        self.hide()
        self.point = None
        self.position = None
        self._set_label("")

    def close(self):
        if not self.closed:
            self.cancel()
            self.closed = True
            self.window.destroy()

    def _render(self, now=None, ripple=None):
        ax, ay, aw, ah = self.area
        x, y = self.position
        width, height = min(276, aw), min(126, ah)
        left = max(0, min(aw - width, round(x) - 72))
        top = max(0, min(ah - height, round(y) - 56))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        context.translate(-left, -top)
        color = _COLORS[self.state]
        now = time.monotonic() if now is None else now
        context.translate(x, y)
        self._draw_feedback(context, color, now, ripple)
        self._draw_arrow(context, ripple)

        encoded = io.BytesIO()
        surface.write_to_png(encoded)
        pixbuf_loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        pixbuf_loader.write(encoded.getvalue())
        pixbuf_loader.close()
        self.image.set_from_pixbuf(pixbuf_loader.get_pixbuf())

        if self.label.get_visible():
            _, natural = self.label.get_preferred_size()
            label_x, label_y = round(x - left + 22), round(y - top + 16)
            if label_y + natural.height > height:
                label_y = round(y - top - natural.height - 18)
            self.fixed.move(self.label, max(0, min(width - natural.width, label_x)),
                            max(0, min(height - natural.height, label_y)))
        self.window.resize(width, height)
        self.window.move(ax + left, ay + top)
        if not self.window.get_visible():
            self.window.show()
            self.window.move(ax + left, ay + top)

    def _draw_feedback(self, context, color, now, ripple):
        state = self.state
        if ripple is not None:
            background_radius = 21 if self.reduced else 9 + 22 * ripple
            context.arc(0, 0, background_radius, 0, math.tau)
            context.set_source_rgba(*_OUTLINE, .85)
            context.set_line_width(4)
            context.stroke_preserve()
            context.set_source_rgba(*color, .96 if self.reduced else 1 - ripple * .74)
            context.set_line_width(2)
            context.stroke()
        elif state in _AMBIENT_STATES:
            breath = 0 if self.reduced else 1 + math.sin(5 * now)
            context.arc(0, 0, 12 + breath * 2, 0, math.tau)
            context.set_source_rgba(*color, .28 + breath * .11)
            context.set_line_width(2)
            context.stroke()
        elif state in ("review", "hover", "typing", "drag", "completed", "failed", "interrupted"):
            self._draw_reticle(context, color)
        elif state == "scroll":
            self._draw_scroll(context, color)

    def _draw_reticle(self, context, color):
        for angle in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            context.new_sub_path()
            context.arc(0, 0, 14, angle + .23, angle + math.pi / 2 - .23)
        context.set_source_rgba(*_OUTLINE, .95)
        context.set_line_width(4)
        context.stroke_preserve()
        context.set_source_rgb(*color)
        context.set_line_width(2)
        context.stroke()
        if self.state == "typing":
            for y in (-5, 5):
                context.move_to(-3, y)
                context.line_to(3, y)
            context.move_to(0, -5)
            context.line_to(0, 5)
            context.stroke()

    def _draw_scroll(self, context, color):
        angle = {"down": 0, "left": math.pi / 2, "up": math.pi, "right": -math.pi / 2}
        context.save()
        context.rotate(angle.get(self.direction, 0))
        for y in (12, 18):
            context.move_to(-6, y - 4)
            context.line_to(0, y)
            context.line_to(6, y - 4)
        context.set_source_rgba(*_OUTLINE, .95)
        context.set_line_width(4)
        context.stroke_preserve()
        context.set_source_rgb(*color)
        context.set_line_width(2)
        context.stroke()
        context.restore()

    def _draw_arrow(self, context, pulse):
        context.save()
        if not self.reduced and pulse is not None:
            compression = 1 - .09 * max(0, 1 - 3 * pulse)
            context.scale(compression, compression)
        context.move_to(0, 0)
        context.line_to(0, 17)
        context.line_to(4.5, 13)
        context.line_to(8, 20)
        context.line_to(11, 18.5)
        context.line_to(7.5, 11.5)
        context.line_to(14, 11.5)
        context.close_path()
        context.set_line_join(cairo.LINE_JOIN_ROUND)
        context.set_source_rgb(*_OUTLINE)
        context.set_line_width(2.5)
        context.stroke_preserve()
        context.set_source_rgb(.92, .97, 1)
        context.fill()
        context.restore()
