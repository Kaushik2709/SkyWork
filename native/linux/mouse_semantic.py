"""Consented AT-SPI operations against a private, disposable GTK child."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
from time import monotonic
from uuid import uuid4

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

from mouse_fixture import EXAMPLES, GLib, Gtk, TargetWindow
from mouse_control import Action, Broker, Observation, Scope, Status, Target
from mouse_lock import SessionLock
from mouse_peer import PEER_TIMEOUT, Peer, PeerReview, TargetService, wait_for

CONTROL_IDS = {
    Target.TAB: ("tabs", Atspi.Role.PAGE_TAB_LIST),
    Target.WORD: ("word", Atspi.Role.TEXT),
    Target.LIST: ("scroll", Atspi.Role.SCROLL_BAR),
}
TITLE = "Mouse Control Test"


def children(node):
    count = node.get_child_count()
    if not 0 <= count <= 128:
        raise RuntimeError("Unexpected accessibility tree")
    for index in range(count):
        child = node.get_child_at_index(index)
        if child is None:
            raise RuntimeError("Incomplete accessibility tree")
        yield child


def unique(nodes):
    result, = nodes
    return result


def visible(node):
    node.clear_cache()
    states = node.get_state_set()
    return (all(states.contains(state) for state in (
        Atspi.StateType.VISIBLE, Atspi.StateType.SHOWING,
        Atspi.StateType.SENSITIVE, Atspi.StateType.ENABLED))
        and not states.contains(Atspi.StateType.DEFUNCT))


def control_nodes(window, depth=0):
    # The fixture exposes only these containers above its controls. Avoid
    # descending into text, child dialogs, or the list's individual rows.
    if depth > 6:
        raise RuntimeError("Unexpected control nesting")
    for node in children(window):
        if node.get_role() in (Atspi.Role.FILLER, Atspi.Role.PANEL, Atspi.Role.SCROLL_PANE):
            yield from control_nodes(node, depth + 1)
        else:
            yield node


def find_control(window, target):
    identifier, role = CONTROL_IDS[target]
    node = unique(n for n in control_nodes(window) if n.get_accessible_id() == identifier)
    if node.get_role() != role or not visible(node):
        raise RuntimeError("Unexpected role or visibility")
    if target is Target.TAB:
        tabs = tuple(children(node))
        if (len(tabs) != 2 or tabs[1].get_role() != Atspi.Role.PAGE_TAB
                or tabs[1].get_name() != "Appearance" or not visible(tabs[1])):
            raise RuntimeError("Unexpected notebook")
    elif target is Target.WORD:
        if (node.get_state_set().contains(Atspi.StateType.EDITABLE)
                or node.get_character_count() != 7 or Atspi.Text.get_text(node, 0, 7) != "Example"):
            raise RuntimeError("Unexpected text surface")
    elif not node.get_state_set().contains(Atspi.StateType.VERTICAL):
        raise RuntimeError("Unexpected scroll axis")
    return node


def bounds(node):
    rect = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    if rect.width <= 0 or rect.height <= 0:
        raise RuntimeError("Invalid accessibility bounds")
    return rect.x, rect.y, rect.width, rect.height


def read_value(node, target):
    if target is Target.TAB:
        return node.get_selection_iface().is_child_selected(1)
    if target is Target.WORD:
        if not node.get_n_selections():
            return False
        selection = Atspi.Text.get_selection(node, 0)
        return (selection.start_offset, selection.end_offset) == (0, 7)
    return node.get_value_iface().get_current_value()


def apply(node, target, desired):
    if target is Target.TAB:
        return node.get_selection_iface().select_child(1)
    if target is Target.WORD:
        if node.get_n_selections():
            return Atspi.Text.set_selection(node, 0, 0, 7)
        return node.add_selection(0, 7)
    return node.get_value_iface().set_current_value(desired)


class SemanticAdapter:
    def __init__(self, process, window_id):
        self.process = process
        self.scope = Scope(str(process.pid), window_id)
        self.app = self.window = None
        self.layout_key = None
        self.geometry = self.frame = 0
        self.effects = 0

    def layout(self):
        if self.process.poll() is not None:
            return False
        try:
            if self.app is None:
                self.app = unique(n for n in children(Atspi.get_desktop(0))
                                  if n.get_process_id() == self.process.pid)
            window = unique(n for n in children(self.app) if n.get_accessible_id() == self.scope.window)
            if (window.get_role() != Atspi.Role.FRAME or not visible(window)
                    or window.get_process_id() != self.process.pid):
                return False
            if self.window is not None and window != self.window:
                return False
            self.window = window
            return True
        except (GLib.Error, RuntimeError, ValueError):
            return False

    def observe(self, target, action):
        if target not in CONTROL_IDS:
            return Observation(self.scope, 0, 0, monotonic(), target, False)
        try:
            if not self.layout():
                raise RuntimeError("Window unavailable")
            node = find_control(self.window, target)
            layout = (self.window.path, node.path, bounds(self.window), bounds(node))
            if self.layout_key != layout:
                self.geometry += 1
                self.layout_key = layout
            self.frame += 1
            self.node = node
            self.current = read_value(node, target)
            self.desired = True
            if target is Target.LIST:
                value = node.get_value_iface()
                delta = 48 if action is Action.SCROLL_DOWN else -48
                self.desired = max(value.get_minimum_value(),
                                   min(value.get_maximum_value(), self.current + delta))
            unchanged = self.current == self.desired
            return Observation(self.scope, self.geometry, self.frame, monotonic(), target, True,
                               unchanged and target is not Target.LIST,
                               unchanged and target is Target.LIST)
        except (GLib.Error, ValueError, AttributeError) as exc:
            raise RuntimeError("AT-SPI target unavailable") from exc


class SemanticBroker(Broker):
    """One reviewed semantic operation, with a separate readback on a later tick."""

    def __init__(self, adapter, interrupted):
        super().__init__(adapter)
        self.interrupted = interrupted

    def step(self):
        # This broker is owned by a single GLib context in a dedicated process.
        # Check the interruption channel again after synchronous accessibility reads.
        job = self.execution
        if job is None:
            return None
        proposal = job.approval.proposal
        original = proposal.observation
        try:
            state = self.adapter.observe(original.target, proposal.action)
            now = self.clock()
            if now >= job.approval.expires:
                return self._finish(Status.CANCELLED, "Approval expired", revoke=True)
            if self.interrupted():
                # The next poll drains Stop, activity and heartbeat packets
                # before trying any dispatch. A heartbeat alone keeps the job.
                return None
            if (not self._valid(state, original.target, now) or state.geometry != original.geometry
                    or state.frame <= original.frame):
                return self._finish(Status.BLOCKED, "Control changed", revoke=True)
            if job.attempts:
                if self.adapter.current == self.expected:
                    return self._finish(Status.VERIFIED)
                if now < self.verify_until:
                    return None
                return self._finish(Status.UNKNOWN, "No matching AT-SPI readback", revoke=True)
            if state.at_limit:
                return self._finish(Status.LIMIT)
            if state.reached:
                return self._finish(Status.VERIFIED, "Already selected")
            self.expected = self.adapter.desired
            self.verify_until = now + .25
            job.attempts = 1
            if not apply(self.adapter.node, original.target, self.expected):
                return self._finish(Status.UNKNOWN, "AT-SPI did not acknowledge", revoke=True)
            job.delivered = 1
            self.adapter.effects += 1
        except (GLib.Error, RuntimeError, AttributeError, ValueError):
            status = Status.UNKNOWN if job.attempts else Status.FAILED
            return self._finish(status, "AT-SPI unavailable", revoke=True)
        return None


@contextmanager
def child_process(*args, pass_fds=(), env=None):
    command = [sys.executable, str(Path(__file__).resolve()), *args]
    with subprocess.Popen(command, pass_fds=pass_fds, env=env) as process:
        try:
            yield process
        finally:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=2)


class SemanticService(TargetService):
    def __init__(self, sock, process, window_id, activity):
        self.target = self.adapter = SemanticAdapter(process, window_id)
        self.activity_channel = activity
        self.broker = SemanticBroker(self.adapter, self.interruption_pending)
        self.last_heartbeat = monotonic()
        self.reported_grant = None
        self.interrupted = False
        self.peer = Peer(sock, self.receive, self.advance, self.disconnect)
        self.lock = SessionLock(self.lock_changed)
        self.ready = False
        self.canary_effects = 0

    def interruption_pending(self):
        return (not self.lock.unlocked or self.peer.sock is None or
                monotonic() - self.last_heartbeat >= PEER_TIMEOUT or
                bool(select.select([self.activity_channel, self.peer.sock], [], [], 0)[0]))

    def lock_changed(self, unlocked):
        if not unlocked or self.ready:
            super().lock_changed(unlocked)

    def advance(self):
        if self.adapter.process.poll() is not None:
            self.peer.close()
            return
        if not self.ready and self.adapter.layout():
            self.ready = True
            self.lock_changed(self.lock.unlocked)
        if select.select([self.activity_channel], [], [], 0)[0]:
            activity = self.activity_channel.recv(64)
            if not activity:
                self.peer.close()
                return
            self.canary_effects += activity.count(b"!")
            self.stop("Fixture activity")
        super().advance()

    def publish_receipt(self, receipt):
        if receipt:
            self.peer.send("receipt", receipt.id, receipt.status.value, receipt.reason,
                           receipt.attempts, receipt.delivered, receipt.elapsed_ms,
                           self.adapter.effects, self.canary_effects)

    def disconnect(self):
        self.broker.disarm("Review disconnected")
        self.lock.close()
        Gtk.main_quit()


class Windows:
    def __init__(self, window_id, activity):
        self.channel = activity
        GLib.io_add_watch(activity.fileno(), GLib.PRIORITY_HIGH,
                          GLib.IO_HUP | GLib.IO_ERR, self.disconnected)
        self.target = TargetWindow(TITLE)
        self.canary = TargetWindow(TITLE)
        self.canary.get_child().add(Gtk.Label(label="Excluded window"))
        self.target.get_accessible().set_accessible_id(window_id)
        self.canary.get_accessible().set_accessible_id("excluded")
        for window in (self.target, self.canary):
            for widget, identifier in ((window.tabs, "tabs"), (window.word, "word"),
                                       (window.list.get_vscrollbar(), "scroll")):
                widget.get_accessible().set_accessible_id(identifier)
            window.connect("delete-event", lambda *_: Gtk.main_quit())
            window.connect("unmap", self.activity)
            TargetService.capture_user_activity(self, window)
            window.show_all()
        self.canary.tabs.connect("switch-page", self.canary_changed)
        self.canary.word.connect("notify::selection-bound", self.canary_changed)
        self.canary.list.get_vadjustment().connect("value-changed", self.canary_changed)

    def disconnected(self, *_):
        Gtk.main_quit()
        return False

    def canary_changed(self, *_):
        self.notify(b"!")

    def activity(self, *_):
        return self.notify(b"x")

    def notify(self, value):
        try:
            self.channel.send(value, socket.MSG_DONTWAIT)
        except OSError:
            Gtk.main_quit()
        return False


def smoke(panel):
    wait_for(lambda: panel.enable.get_sensitive(), seconds=6)
    panel.enable.clicked()
    wait_for(lambda: panel.lease_expires)
    up = "Scroll up a little in this list"
    operations = [(EXAMPLES[1], "Verified", 1), (EXAMPLES[1], "Verified", 0),
                  (EXAMPLES[2], "Verified", 1), (EXAMPLES[3], "Verified", 1),
                  (up, "Verified", 1), (up, "Already at limit", 0)]
    for request, expected, count in operations:
        panel.entry.set_text(request)
        panel.entry.emit("activate")
        wait_for(lambda: panel.offer is not None)
        panel.approve.clicked()
        wait_for(lambda: panel.receipt is not None)
        status, attempts, delivered, elapsed, _, excluded = panel.receipt
        assert (status, attempts, delivered, excluded) == (expected, count, count, 0), (
            panel.receipt, panel.review.get_text())
        print(f"{request}: {status}, {delivered} AT-SPI calls, {elapsed:.1f} ms, excluded changes {excluded}")
    panel.stop()


def launch_semantic(run_smoke=False):
    local, remote = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with child_process("--service", str(remote.fileno()), pass_fds=(remote.fileno(),)):
        remote.close()
        panel = PeerReview(local)
        panel.set_title("AT-SPI fixture review")
        label = Gtk.Label(label="AT-SPI · Select the tab or word, or scroll the list. Hover unavailable.")
        panel.box.add(label)
        label.show()
        try:
            if run_smoke:
                smoke(panel)
            else:
                panel.connect("destroy", Gtk.main_quit)
                Gtk.main()
        finally:
            panel.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--service", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--fixture", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--window", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.fixture is not None:
        Windows(args.window, socket.socket(fileno=args.fixture))
        Gtk.main()
    elif args.service is not None:
        Atspi.set_timeout(100, 150)
        window_id = uuid4().hex
        activity, child = socket.socketpair()
        env = dict(os.environ, GTK_MODULES="atk-bridge", NO_AT_BRIDGE="0")
        with child_process("--fixture", str(child.fileno()), "--window", window_id,
                           pass_fds=(child.fileno(),), env=env) as process:
            child.close()
            SemanticService(socket.socket(fileno=args.service), process, window_id, activity)
            Gtk.main()
            activity.close()
    else:
        launch_semantic(args.smoke)


if __name__ == "__main__":
    main()
