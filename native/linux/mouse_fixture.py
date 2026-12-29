"""Disposable GTK pointer review. All effects stay inside the synthetic widgets."""
import argparse
from collections import Counter
from time import monotonic
from uuid import uuid4

from companion import GLib, Gtk, LocalGuide, Panel
from mouse_control import Action, Broker, EFFECTS, Event, Observation, Scope, Status, Target

APP_INSTANCE = uuid4().hex
EXAMPLES = (
    "Hover over the info icon",
    "Click the Appearance tab",
    "Double-click the word Example",
    "Scroll down a little in this list",
)


class TargetWindow(Gtk.Window):
    def __init__(self, title):
        super().__init__(title=title)
        self.set_default_size(360, 300)
        self.scope = Scope(APP_INSTANCE, uuid4().hex)
        self.events = Counter()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=12)
        self.add(box)
        self.info = Gtk.Button.new_from_icon_name("dialog-information-symbolic", Gtk.IconSize.BUTTON)
        self.info.set_tooltip_text("Sample information")
        self.info.get_accessible().set_name("Info icon")
        box.add(self.info)
        self.tooltip = Gtk.Label(label=" ")
        box.add(self.tooltip)
        self.tabs = Gtk.Notebook()
        self.tabs.append_page(Gtk.Label(label="Sample settings"), Gtk.Label(label="General"))
        self.tabs.append_page(Gtk.Label(label="Sample appearance"), Gtk.Label(label="Appearance"))
        box.add(self.tabs)
        self.word = Gtk.Entry(text="Example", editable=False)
        box.add(self.word)
        self.list = Gtk.ScrolledWindow(min_content_height=100)
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for number in range(1, 41):
            rows.add(Gtk.Label(label=f"Sample item {number}"))
        self.list.add(rows)
        box.pack_start(self.list, True, True, 0)
        self.targets = {
            Target.INFO: self.info, Target.TAB: self.tabs, Target.WORD: self.word, Target.LIST: self.list,
        }
        self.geometry = 0
        self.last_layout = None
        self.live = True
        self.connect("destroy", self.retire)

    def retire(self, *_):
        self.live = False

    def layout(self):
        if not self.live or not self.get_mapped():
            return None
        items = [self.get_scale_factor(), tuple(self.get_size())]
        for widget in self.targets.values():
            bounds = widget.get_allocation()
            items.append((widget.get_mapped(), bounds.x, bounds.y, bounds.width, bounds.height))
        layout = tuple(items)
        if layout != self.last_layout:
            self.last_layout = layout
            self.geometry += 1
        return layout


class FixtureAdapter:
    """In-process signal model. Never translates an event into GDK or portal input."""

    def __init__(self, window):
        self.window = window
        self.scope = window.scope
        self.frame = 0
        self.held = False
        self.clicks = 0
        self.scroll_start = None
        self.double_click_limit = window.get_settings().get_property("gtk-double-click-time") / 1000
        self.double_click_delay = min(0.05, self.double_click_limit / 2)

    def observe(self, target, action):
        window = self.window
        self.frame += 1
        layout = window.layout()
        reached = at_limit = False
        ready = bool(layout and window.targets[target].get_mapped())
        if ready:
            if target is Target.INFO:
                reached = window.tooltip.get_text() == "Sample information"
            elif target is Target.TAB:
                reached = window.tabs.get_current_page() == 1
            elif target is Target.WORD:
                reached = window.word.get_selection_bounds() == (0, len("Example"))
            else:
                adj = window.list.get_vadjustment()
                position = adj.get_value()
                if action is Action.SCROLL_DOWN:
                    limit = adj.get_upper() - adj.get_page_size()
                else:
                    limit = adj.get_lower()
                at_limit = abs(position - limit) < 0.01
                reached = self.scroll_start is not None and (
                    position > self.scroll_start if action is Action.SCROLL_DOWN else position < self.scroll_start)
        return Observation(window.scope, window.geometry, self.frame, monotonic(), target,
                           ready, reached, at_limit)

    def deliver(self, state, event, action):
        window = self.window
        current = self.observe(state.target, action)
        if not current.ready or current.geometry != state.geometry or current.scope != state.scope:
            return False
        window.events[event] += 1
        if event is Event.MOVE:
            self.clicks = 0
            if action is Action.HOVER:
                window.tooltip.set_text("Sample information")
            elif action is Action.DOUBLE_CLICK:
                window.word.select_region(0, 0)
            elif state.target is Target.LIST:
                self.scroll_start = window.list.get_vadjustment().get_value()
        elif event is Event.DOWN:
            self.held = True
        elif event is Event.UP:
            self.held = False
            self.clicks += 1
            if action is Action.CLICK:
                window.tabs.set_current_page(1)
            elif self.clicks == 2:
                window.word.select_region(0, len("Example"))
        else:
            adj = window.list.get_vadjustment()
            delta = 48 if event is Event.WHEEL_DOWN else -48
            adj.set_value(adj.get_value() + delta)
        return True

    def release_owned(self):
        if self.held:
            self.window.events["cleanup"] += 1
            self.held = False


class ReviewPanel(Panel):
    """Uses the regular entry and reviewed F8 transcript, with a fixture-only command route."""

    def __init__(self, target, adapter=None):
        super().__init__(None, LocalGuide(), False)
        self.set_title("Mouse Control Test · Review")
        self.adapter = adapter or FixtureAdapter(target)
        self.broker = Broker(self.adapter)
        self.offer = self.receipt = None
        self.review_label = Gtk.Label(xalign=0, label="Mouse Control Test · Guide mode")
        self.review_label.set_line_wrap(True)
        self.box.add(self.review_label)
        self.review_label.show()
        row = Gtk.Box(spacing=6)
        self.lease = Gtk.Button(label="Enable fixture control")
        self.approve = Gtk.Button(label="Approve once", sensitive=False)
        self.dismiss = Gtk.Button(label="Dismiss", sensitive=False)
        self.cancel_fixture = Gtk.Button(label="Stop")
        for widget in (self.lease, self.approve, self.dismiss, self.cancel_fixture):
            row.add(widget)
        self.box.add(row)
        row.show_all()
        self.lease.connect("clicked", self.enable_fixture)
        self.approve.connect("clicked", self.approve_fixture)
        self.dismiss.connect("clicked", self.dismiss_fixture)
        self.cancel_fixture.connect("clicked", lambda *_: self.stop())
        self.entry.connect("changed", self.dismiss_fixture)
        self.hide_handler = target.connect("unmap", lambda *_: self.stop("Fixture hidden")) if target else None
        self.connect("destroy", self.close_fixture)
        self.mouse_timer = GLib.timeout_add(10, self.advance)

    def enable_fixture(self, *_):
        self.stop()
        self.receipt = None
        if not self.adapter.window.layout() or not self.broker.enable(self.adapter.scope):
            self.review_label.set_text("Blocked · fixture unavailable")
        else:
            self.review_label.set_text("Mouse Control Test · Fixture control active")
        self.entry.grab_focus()

    def run_guide(self, command):
        if command.strip().lower() in ("stop", "clear"):
            self.stop()
            return
        self.voice.cancel()
        self.offer = self.broker.propose(command)
        self.set_review_buttons()
        if self.offer:
            action = self.offer.action
            target = self.offer.observation.target
            self.review_label.set_text(f"{action.value} · {target.value} · {EFFECTS[action]}")
        elif self.broker.execution is None:
            self.review_label.set_text("Blocked · enable fixture control and enter a supported request")

    def set_review_buttons(self):
        self.approve.set_sensitive(self.offer is not None)
        self.dismiss.set_sensitive(self.offer is not None)

    def dismiss_fixture(self, *_):
        if self.offer:
            self.offer = None
            self.broker.dismiss()
            self.set_review_buttons()
            self.review_label.set_text("Cancelled · review dismissed")

    def approve_fixture(self, *_):
        if not self.broker.approve(self.offer):
            self.review_label.set_text("Blocked · review expired")
        else:
            self.review_label.set_text("Approved · running in fixture")
        self.offer = None
        self.set_review_buttons()

    def advance(self):
        receipt = self.broker.step()
        if receipt:
            self.show_receipt(receipt)
        now = monotonic()
        grant = self.broker.grant
        if grant and now >= grant.expires:
            self.stop("Control lease expired")
            grant = None
        label = (f"Renew fixture control ({int(grant.expires - now) + 1}s)"
                 if grant else "Enable fixture control")
        if self.lease.get_label() != label:
            self.lease.set_label(label)
        if self.offer and now >= self.offer.expires:
            self.dismiss_fixture()
            self.review_label.set_text("Cancelled · review expired")
        return True

    def show_receipt(self, receipt):
        self.receipt = receipt
        reason = f" · {receipt.reason}" if receipt.reason else ""
        self.review_label.set_text(receipt.status.value + reason)

    def stop(self, message=None):
        if hasattr(self, "broker"):
            result = self.broker.disarm(message or "Stopped")
            self.offer = None
            self.set_review_buttons()
            if result:
                self.show_receipt(result)
            else:
                self.review_label.set_text("Mouse Control Test · Guide mode" +
                                           (f" · {message}" if message else ""))
        super().stop(message)

    def close_fixture(self, *_):
        if self.mouse_timer:
            GLib.source_remove(self.mouse_timer)
        if self.hide_handler:
            self.adapter.window.disconnect(self.hide_handler)
        self.broker.disarm("Fixture closed")


def run_smoke(panel, target, canary):
    results = []

    def wait_for(condition):
        deadline = monotonic() + 2
        context = GLib.MainContext.default()
        while not condition() and monotonic() < deadline:
            context.iteration(True)
        assert condition()

    wait_for(lambda: bool(target.layout() and canary.layout()))
    panel.lease.clicked()
    for command, expected, count in zip(EXAMPLES, [Status.VERIFIED] * 4, (1, 3, 5, 2)):
        panel.receipt = None
        if count == 5:
            panel.entry.set_text("")
            panel.voice.review(command)
            assert panel.voice.draft and panel.broker.execution is None and panel.offer is None
        else:
            panel.entry.set_text(command)
        panel.entry.emit("activate")
        assert panel.offer and sum(canary.events.values()) == 0
        panel.approve.clicked()
        wait_for(lambda: panel.receipt is not None)
        receipt = panel.receipt
        assert receipt.status is expected and receipt.attempts == receipt.delivered == count, receipt
        results.append(receipt)
    panel.receipt = None
    adj = target.list.get_vadjustment()
    adj.set_value(adj.get_upper())
    panel.entry.emit("activate")
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.LIMIT and panel.receipt.delivered == 0
    panel.entry.emit("activate")
    panel.dismiss.clicked()
    panel.approve.clicked()
    assert panel.broker.execution is None

    panel.entry.set_text(EXAMPLES[0])
    panel.entry.emit("activate")
    panel.approve.clicked()
    panel.stop()
    assert panel.receipt.status is Status.CANCELLED and panel.receipt.attempts == 0

    panel.lease.clicked()
    panel.entry.emit("activate")
    assert panel.offer
    # Retire the reviewed layout before the first event without changing its title.
    target.geometry += 1
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.BLOCKED and panel.receipt.attempts == 0
    panel.stop()
    panel.stop()
    assert not panel.adapter.held and not canary.events
    assert sum(target.events.values()) == 11
    for command, receipt in zip(EXAMPLES, results):
        print(f"{command}: {receipt.status.value}, {receipt.delivered} fixture events, {receipt.elapsed_ms:.1f} ms")
    print("Verified scroll edge, dismissal, Stop, layout invalidation and cleanup. Canary events: 0.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    target = TargetWindow("Mouse Control Test")
    canary = TargetWindow("Mouse Control Test · Canary")
    panel = ReviewPanel(target)
    target.show_all()
    canary.show_all()
    panel.show()
    try:
        if args.smoke:
            run_smoke(panel, target, canary)
        else:
            panel.connect("destroy", Gtk.main_quit)
            Gtk.main()
    finally:
        target.hide()
        panel.destroy()
        target.destroy()
        canary.destroy()


if __name__ == "__main__":
    main()
