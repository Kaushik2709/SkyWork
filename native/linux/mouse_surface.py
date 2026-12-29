"""Disposable GTK Wayland client. Reports widget observations over an inherited FD."""
import json
import socket
import sys
from time import monotonic

from companion import Gdk, GLib, Gtk
from mouse_fixture import TargetWindow


def point(widget, window, x=None, y=None):
    if not widget.get_mapped() or not widget.is_sensitive():
        return None
    if x is None:
        x, y = widget.get_allocated_width() // 2, widget.get_allocated_height() // 2
    return widget.translate_coordinates(window, x, y)


def run(channel):
    target = TargetWindow("Mouse Control Test")
    canary = TargetWindow("Mouse Control Test")
    for window in (target, canary):
        window.set_decorated(False)
        window.set_default_size(360, 380)
        window.info.set_tooltip_text(None)
        window.events.clear()
    canary.tooltip.set_text("Excluded window")
    tab = target.tabs.get_tab_label(target.tabs.get_nth_page(1))
    horizontal = target.list.get_hadjustment()
    target.list.set_policy(Gtk.PolicyType.ALWAYS, Gtk.PolicyType.ALWAYS)
    rows = target.list.get_child().get_child()
    rows.set_size_request(640, -1)
    rows.set_halign(Gtk.Align.FILL)
    pad = Gtk.EventBox()
    pad.set_size_request(-1, 30)
    pad.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                   Gdk.EventMask.POINTER_MOTION_MASK)
    pad_status = Gtk.Label(label="Drag handle                         Drop zone")
    pad.add(pad_status)
    context_item = Gtk.Button(label="Inspect sample")
    gesture_area = Gtk.Stack()
    gesture_area.add_named(pad, "pad")
    gesture_area.add_named(context_item, "context")
    target.get_child().pack_start(gesture_area, False, False, 0)
    drag_started = False
    moved = False
    pad_result = ""
    pad_revision = 0

    def pressed(_, event):
        nonlocal drag_started, moved
        drag_started = event.button == 1 and event.x < pad.get_allocated_width() / 3
        moved = False
        return True

    def motion(_, event):
        nonlocal moved
        moved |= drag_started and event.x > pad.get_allocated_width() * 2 / 3
        return False

    def released(_, event):
        nonlocal pad_result, pad_revision, drag_started, moved
        if event.button == 3:
            pad_result = "context"
            gesture_area.set_visible_child(context_item)
        elif event.button == 2:
            pad_result = "middle"
            pad_status.set_text("Middle click received")
        elif event.button == 1 and drag_started and moved and event.x > pad.get_allocated_width() * 2 / 3:
            pad_result = "drop"
            pad_status.set_text("Handle dropped")
        else:
            drag_started = moved = False
            return True
        pad_revision += 1
        drag_started = moved = False
        return True

    def inspect_sample(_):
        nonlocal pad_result, pad_revision
        pad_result = "inspected"
        pad_revision += 1
        pad_status.set_text("Sample inspected")
        gesture_area.set_visible_child(pad)

    context_item.connect("clicked", inspect_sample)
    pad.connect("button-press-event", pressed)
    pad.connect("motion-notify-event", motion)
    pad.connect("button-release-event", released)
    target.info.connect("enter-notify-event", lambda *_: target.tooltip.set_text("Sample information"))
    target.info.connect("leave-notify-event", lambda *_: target.tooltip.set_text(" "))

    def record(event):
        widget = Gtk.get_event_widget(event)
        if widget:
            top = widget.get_toplevel()
            if top in (target, canary):
                kind = {
                    Gdk.EventType.MOTION_NOTIFY: "move",
                    Gdk.EventType.BUTTON_PRESS: "down",
                    Gdk.EventType.BUTTON_RELEASE: "up",
                    Gdk.EventType.SCROLL: "wheel",
                }.get(event.type)
                if kind:
                    top.events[kind] += 1
        Gtk.main_do_event(event)

    Gdk.event_handler_set(record)
    target.show_all()
    canary.show_all()
    target.word.select_region(0, 0)
    channel.setblocking(False)

    def report():
        nonlocal pad_result, pad_revision, drag_started, moved
        for _ in range(16):
            try:
                cmd = channel.recv(16)
            except BlockingIOError:
                break
            except OSError:
                Gtk.main_quit()
                return False
            if not cmd:
                Gtk.main_quit()
                return False
            if b"R" in cmd:
                target.tooltip.set_text(" ")
                target.tabs.set_current_page(0)
                target.word.select_region(0, 0)
                adj = target.list.get_vadjustment()
                adj.set_value(adj.get_lower())
                horizontal.set_value(horizontal.get_lower())
                gesture_area.set_visible_child(pad)
                pad_status.set_text("Drag handle                         Drop zone")
                pad_result = ""
                pad_revision = 0
                drag_started = moved = False
                target.events.clear()
        offset_x, offset_y = target.word.get_layout_offsets()
        width, height = target.word.get_layout().get_pixel_size()
        adj = target.list.get_vadjustment()
        state = dict(
            captured=monotonic(), points=[
                point(target.info, target), point(tab, target),
                point(target.word, target, offset_x + width // 2, offset_y + height // 2),
                point(target.list, target, target.list.get_allocated_width() // 2,
                      target.list.get_allocated_height() // 2),
                point(gesture_area, target, gesture_area.get_allocated_width() // 5,
                      gesture_area.get_allocated_height() // 2),
                point(gesture_area, target)],
            context=gesture_area.get_visible_child() is context_item,
            drop=point(gesture_area, target, gesture_area.get_allocated_width() * 4 // 5,
                       gesture_area.get_allocated_height() // 2),
            pad=pad_result, pad_revision=pad_revision,
            horizontal=horizontal.get_value(), horizontal_limit=horizontal.get_upper() - horizontal.get_page_size(),
            hover=target.tooltip.get_text() == "Sample information",
            tab=target.tabs.get_current_page() == 1,
            word=target.word.get_selection_bounds() == (0, 7),
            scroll=adj.get_value(), limit=adj.get_upper() - adj.get_page_size(),
            events=dict(target.events), canary=sum(canary.events.values()))
        try:
            channel.send(json.dumps(state, allow_nan=False).encode())
        except BlockingIOError:
            pass
        except OSError:
            Gtk.main_quit()
            return False
        return True

    GLib.timeout_add(8, report)
    Gtk.main()


if __name__ == "__main__":
    run(socket.socket(fileno=int(sys.argv[1])))
