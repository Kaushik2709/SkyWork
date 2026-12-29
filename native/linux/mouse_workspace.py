"""Real wl_pointer dispatch inside a private two-surface GTK workspace."""
import argparse
from collections import defaultdict
import ctypes as ct
import json
import os
from pathlib import Path
import socket
from statistics import quantiles
import subprocess
import sys
from time import monotonic
from uuid import uuid4

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

from companion import Gdk, GLib, Gtk, ROOT
from mouse_control import Action, Event, Observation, PRESS, RELEASE, SEQUENCES, Scope, Status, Target
from mouse_fixture import EXAMPLES, ReviewPanel
from mouse_lock import SessionLock
from mouse_peer import wait_for

WIDTH, HEIGHT = 360, 380
SCROLL_UP_COMMAND = "Scroll up a little in this list"
EXTRA_COMMANDS = (
    ("Right-click the gesture pad", 3), ("Middle-click the gesture pad", 3),
    ("Drag the handle to the drop zone", 4), ("Scroll right a little in this list", 2),
    ("Scroll left a little in this list", 2),
)
EVENTS = {
    Event.MOVE: 0, Event.DOWN: 1, Event.UP: 2, Event.WHEEL_UP: 3, Event.WHEEL_DOWN: 4,
    Event.RIGHT_DOWN: 5, Event.RIGHT_UP: 6, Event.MIDDLE_DOWN: 7, Event.MIDDLE_UP: 8,
    Event.WHEEL_LEFT: 9, Event.WHEEL_RIGHT: 10, Event.DRAG_MOTION: 11,
}
PAD_EFFECTS = {Action.RIGHT_CLICK: "context", Action.MIDDLE_CLICK: "middle",
               Action.DRAG: "drop", Action.MENU_CLICK: "inspected"}
MENU_COMMAND = "Click Inspect sample"
HORIZONTAL_ACTIONS = frozenset((Action.SCROLL_LEFT, Action.SCROLL_RIGHT))


def percentile(samples):
    return quantiles(samples, n=100, method="inclusive")[94]


class Workspace:
    actions = frozenset(SEQUENCES)

    def __init__(self):
        build = Path(os.environ.get("PHASE5_BUILD", ROOT / "target/mouse-workspace"))
        self.lib = ct.CDLL(str(build / "workspace.so"))
        self.lib.workspace_open.argtypes = (ct.c_int,)
        self.lib.workspace_open.restype = ct.c_bool
        self.lib.workspace_pump.argtypes = ()
        self.lib.workspace_pump.restype = ct.c_int
        self.lib.workspace_copy_rgba.argtypes = (ct.c_uint, ct.c_void_p)
        self.lib.workspace_copy_rgba.restype = ct.c_bool
        self.lib.workspace_dispatch.argtypes = (ct.c_int, ct.c_int, ct.c_int, ct.c_int)
        self.lib.workspace_dispatch.restype = ct.c_bool
        self.lib.workspace_is_held.argtypes = ()
        self.lib.workspace_is_held.restype = ct.c_bool
        self.lib.workspace_is_retired.argtypes = ()
        self.lib.workspace_is_retired.restype = ct.c_bool
        self.lib.workspace_cancel.argtypes = self.lib.workspace_close.argtypes = ()
        self.lib.workspace_cancel.restype = self.lib.workspace_close.restype = None
        self.scope = Scope(uuid4().hex, uuid4().hex)
        self.state = {}
        self.frame = self.geometry = 0
        self.points = self.cursor = self.waiting = None
        self.second_x = WIDTH
        self.scroll_start = 0
        self.pad_start = 0
        self.last_word_press = float("-inf")
        self.ready = self.held = False
        self.process = None
        self.tiles = [bytearray(WIDTH * HEIGHT * 4) for _ in range(2)]
        self.canvas = bytearray(WIDTH * 2 * HEIGHT * 4)
        self.double_click_limit = Gtk.Settings.get_default().get_property("gtk-double-click-time") / 1000
        self.double_click_delay = min(.05, self.double_click_limit / 2)
        server, client = socket.socketpair()
        self.channel, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.channel.setblocking(False)
        with client, child:
            if not self.lib.workspace_open(server.detach()):
                self.channel.close()
                self.lib.workspace_close()
                raise RuntimeError("Cannot initialize private compositor")
            env = dict(os.environ, WAYLAND_SOCKET=str(client.fileno()), GDK_BACKEND="wayland",
                       GDK_SCALE="1", GDK_DPI_SCALE="1", NO_AT_BRIDGE="1")
            env.pop("DISPLAY", None)
            env.pop("WAYLAND_DISPLAY", None)
            self.process = subprocess.Popen(
                [sys.executable, str(Path(__file__).with_name("mouse_surface.py")), str(child.fileno())],
                env=env, pass_fds=(client.fileno(), child.fileno()))

    def pump(self):
        mapped = self.lib.workspace_pump()
        if mapped < 0 or self.process.poll() is not None:
            return False
        for _ in range(64):
            try:
                packet = self.channel.recv(2048)
            except BlockingIOError:
                break
            if not packet:
                return False
            state = json.loads(packet)
            if state["points"] != self.points or state["drop"] != self.state.get("drop"):
                self.geometry += 1
                self.points = state["points"]
            self.frame += 1
            self.state = state
        self.ready = bool(mapped and self.state and not self.state["canary"] and
                          0 <= monotonic() - self.state["captured"] <= .25)
        return True

    def render_pixbuf(self, review_points=()):
        row_bytes = WIDTH * 4
        canvas_row = WIDTH * 2 * 4
        self.canvas[:] = b"\x20\x20\x20\xff" * (WIDTH * 2 * HEIGHT)
        for index, tile in enumerate(self.tiles):
            buf = (ct.c_char * len(tile)).from_buffer(tile)
            if self.lib.workspace_copy_rgba(index, ct.byref(buf)):
                offset_x = self.second_x if index else 0
                src_start = max(0, -offset_x)
                dst_start = max(0, offset_x)
                copy_w = min(WIDTH - src_start, WIDTH * 2 - dst_start)
                if copy_w <= 0:
                    continue
                copy_bytes = copy_w * 4
                for y in range(HEIGHT):
                    dst_idx = y * canvas_row + dst_start * 4
                    src_idx = y * row_bytes + src_start * 4
                    self.canvas[dst_idx:dst_idx + copy_bytes] = tile[src_idx:src_idx + copy_bytes]
        for cx, cy in (*review_points, *((self.cursor,) if self.cursor else ())):
            for dy in range(-6, 7):
                py = cy + dy
                if not 0 <= py < HEIGHT:
                    continue
                for dx in range(-6, 7):
                    px = cx + dx
                    if not 0 <= px < WIDTH * 2:
                        continue
                    dist2 = dx * dx + dy * dy
                    if dist2 <= 36:
                        idx = py * canvas_row + px * 4
                        color = b"\xff\xff\xff\xff" if dist2 >= 16 else b"\x0d\x73\xcc\xff"
                        self.canvas[idx:idx + 4] = color
        return GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(bytes(self.canvas)), GdkPixbuf.Colorspace.RGB, True, 8,
            WIDTH * 2, HEIGHT, canvas_row)

    def reset_surface(self):
        self.channel.send(b"R")
        self.waiting = None
        self.scroll_start = 0
        self.cursor = None

    def in_tile(self, point):
        return bool(point and 0 <= point[0] < min(WIDTH, self.second_x) and 0 <= point[1] < HEIGHT)

    def observe(self, target, action):
        state = self.state
        if not state or not self.points:
            raise RuntimeError("No frame")
        point = self.points[list(Target).index(target)]
        ready = self.ready and self.in_tile(point)
        limit = False
        if target is Target.LIST:
            axis = "horizontal" if action in HORIZONTAL_ACTIONS else "scroll"
            maximum = state["horizontal_limit" if axis == "horizontal" else "limit"]
            forward = action in (Action.SCROLL_DOWN, Action.SCROLL_RIGHT)
            limit = state[axis] >= maximum if forward else state[axis] <= 0
            reached = state[axis] > self.scroll_start if forward else state[axis] < self.scroll_start
        elif target in (Target.PAD, Target.CONTEXT):
            if target is Target.CONTEXT:
                ready = ready and (state["context"] or state["pad"] == "inspected")
            else:
                ready = ready and (not state["context"] or action is Action.RIGHT_CLICK)
            if action is Action.DRAG:
                ready = ready and self.in_tile(state["drop"])
            reached = state["pad"] == PAD_EFFECTS[action] and state["pad_revision"] > self.pad_start
        else:
            reached = state[{Target.INFO: "hover", Target.TAB: "tab", Target.WORD: "word"}[target]]
        return Observation(self.scope, self.geometry, self.frame, state["captured"], target,
                           ready, reached, limit)

    def deliver(self, state, event, action):
        if not self.points:
            return False
        point = self.points[list(Target).index(state.target)]
        if action is Action.DRAG and event in (Event.DRAG_MOTION, Event.UP):
            point = self.state["drop"]
        if not self.ready or self.geometry != state.geometry or not self.in_tile(point):
            return False
        if action is Action.MENU_CLICK and not self.state["context"]:
            return False
        if action in (Action.RIGHT_CLICK, Action.MIDDLE_CLICK, Action.DRAG) and self.state["context"]:
            return False
        if not self.lib.workspace_dispatch(EVENTS[event], *point, self.second_x):
            return False
        self.cursor = point
        if event is Event.MOVE:
            axis = "horizontal" if action in HORIZONTAL_ACTIONS else "scroll"
            self.scroll_start = self.state[axis]
            self.pad_start = self.state["pad_revision"]
        if event in PRESS or event in RELEASE:
            self.held = event in PRESS
        if event is Event.DOWN and action is Action.DOUBLE_CLICK:
            self.last_word_press = monotonic()
        self.waiting = self.frame, monotonic(), event
        return True

    def is_held(self):
        return bool(self.lib.workspace_is_held())

    def is_retired(self):
        return bool(self.lib.workspace_is_retired())

    def release_owned(self):
        self.lib.workspace_cancel()
        self.held = False
        self.cursor = self.waiting = None

    def close(self):
        try:
            self.channel.close()
        except OSError:
            pass
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None
        self.lib.workspace_close()


class WorkspacePanel(ReviewPanel):
    def __init__(self, workspace, smoke):
        self.automated = smoke
        super().__init__(None, adapter=workspace)
        self.set_title("Desktop Assistant · Private Wayland workspace")
        self.preview.hide()
        self.preview.set_no_show_all(True)
        self.image_view = Gtk.Image()
        self.image_view.set_size_request(WIDTH * 2, HEIGHT)
        self.area_view = Gtk.EventBox()
        self.area_view.add(self.image_view)
        self.area_view.set_size_request(WIDTH * 2, HEIGHT)
        self.box.add(self.area_view)
        self.area_view.show_all()
        self.monitor = SessionLock(self.lock_changed)
        self.lease.set_sensitive(False)
        self.connect("focus-out-event", self.user_interrupt)
        self.area_view.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK |
                                  Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK)
        for signal in ("motion-notify-event", "button-press-event", "scroll-event", "enter-notify-event"):
            self.area_view.connect(signal, self.user_interrupt)
        self.connect("destroy", lambda *_: self.monitor.close())

    def user_interrupt(self, *_):
        if not self.automated:
            self.interrupt()
        return False

    def interrupt(self, *_):
        if self.broker.grant:
            self.stop("Workspace interrupted")
        return False

    def lock_changed(self, unlocked):
        if not unlocked:
            self.interrupt()

    def enable_fixture(self, *_):
        self.stop()
        self.receipt = None
        if (self.automated or self.monitor.unlocked) and self.adapter.ready:
            self.broker.enable(self.adapter.scope)
            self.review_label.set_text("Mouse Control Test · Left window selected")
        self.entry.grab_focus()

    def advance(self):
        adapter = self.adapter
        if not adapter.pump():
            self.stop("Private display disconnected")
            self.lease.set_sensitive(False)
            self.mouse_timer = 0
            return False
        points = []
        if self.offer and self.offer.observation.geometry == adapter.geometry:
            point = adapter.points[list(Target).index(self.offer.observation.target)]
            if adapter.in_tile(point):
                points.append(point)
            if self.offer.action is Action.DRAG and adapter.in_tile(adapter.state["drop"]):
                points.append(adapter.state["drop"])
        self.image_view.set_from_pixbuf(adapter.render_pixbuf(points))
        available = adapter.ready and (self.automated or (self.monitor.unlocked and self.is_active()))
        self.lease.set_sensitive(available)
        if not available:
            self.interrupt()
        job = self.broker.execution
        if (job and job.delivered == 0 and job.approval.proposal.action is Action.DOUBLE_CLICK
                and monotonic() < adapter.last_word_press + adapter.double_click_limit
                and monotonic() < job.approval.expires):
            return True
        if adapter.waiting:
            frame, sent, event = adapter.waiting
            if adapter.frame == frame or monotonic() - sent < .025:
                return True
            adapter.waiting = None
        return super().advance()

    def stop(self, message=None):
        super().stop(message)
        if hasattr(self, "adapter"):
            self.adapter.release_owned()


def wait_fresh_reset(workspace, min_after=0.0):
    before = workspace.frame
    workspace.reset_surface()
    wait_for(lambda: workspace.frame > before and not workspace.state["hover"]
             and not workspace.state["tab"] and not workspace.state["word"]
             and workspace.state["scroll"] == 0.0 and workspace.state["horizontal"] == 0.0
             and not workspace.state["pad"] and not workspace.state["events"]
             and monotonic() >= min_after, 3)


def check(panel):
    workspace = panel.adapter
    wait_for(lambda: panel.lease.get_sensitive(), 5)
    panel.lease.clicked()
    assert panel.broker.propose(MENU_COMMAND) is None
    gestures = (*zip(EXAMPLES, (1, 3, 5, 2)), EXTRA_COMMANDS[0], (MENU_COMMAND, 3), *EXTRA_COMMANDS[1:])
    for command, expected_count in gestures:
        panel.entry.set_text(command)
        panel.entry.emit("activate")
        assert panel.offer, panel.review_label.get_text()
        panel.receipt = None
        panel.approve.clicked()
        wait_for(lambda: panel.receipt is not None)
        print(f"{command} · {panel.receipt.status.value} · {panel.receipt.delivered} events", flush=True)
        assert panel.receipt.status is Status.VERIFIED
        assert panel.receipt.attempts == panel.receipt.delivered == expected_count
        assert workspace.state["canary"] == 0 and not workspace.is_held()
        if command == EXAMPLES[2]:
            # Repeating immediately must not merge into GTK's previous click series.
            panel.entry.emit("activate")
            assert panel.offer
            panel.receipt = None
            panel.approve.clicked()
            wait_for(lambda: panel.receipt is not None)
            assert panel.receipt.status is Status.VERIFIED and panel.receipt.delivered == 5

    # Already-selected idempotency (0 events)
    panel.entry.set_text(EXAMPLES[1])
    panel.entry.emit("activate")
    assert panel.offer
    panel.receipt = None
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.VERIFIED and panel.receipt.delivered == 0
    assert workspace.state["canary"] == 0

    # Scroll up, then verified top edge (Already at limit, 0 events)
    panel.entry.set_text(SCROLL_UP_COMMAND)
    panel.entry.emit("activate")
    assert panel.offer
    panel.receipt = None
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.VERIFIED and panel.receipt.delivered == 2
    wait_fresh_reset(workspace)
    panel.entry.set_text(SCROLL_UP_COMMAND)
    panel.entry.emit("activate")
    assert panel.offer
    panel.receipt = None
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.LIMIT and panel.receipt.delivered == 0

    # Dismissal and duplicate approve produce zero events
    panel.entry.set_text(EXAMPLES[0])
    panel.entry.emit("activate")
    offer = panel.offer
    assert offer
    panel.dismiss.clicked()
    assert not panel.broker.approve(offer)
    assert not workspace.state["events"]

    # Pre-dispatch Stop cancels with zero events
    panel.entry.set_text(EXAMPLES[0])
    panel.entry.emit("activate")
    panel.receipt = None
    panel.approve.clicked()
    panel.stop()
    assert panel.receipt.status is Status.CANCELLED and panel.receipt.attempts == 0
    assert not workspace.state["events"]

    # Stale geometry between proposal and dispatch blocks with zero events
    panel.lease.clicked()
    panel.entry.set_text(EXAMPLES[0])
    panel.entry.emit("activate")
    assert panel.offer
    workspace.geometry += 1
    panel.receipt = None
    panel.approve.clicked()
    wait_for(lambda: panel.receipt is not None)
    assert panel.receipt.status is Status.BLOCKED and panel.receipt.attempts == 0
    assert not workspace.state["events"]

    # Occlusion by the second tile rejects dispatch at the compositor with zero events
    panel.lease.clicked()
    workspace.second_x = 0
    assert not workspace.lib.workspace_dispatch(0, *workspace.points[0], workspace.second_x)
    workspace.second_x = WIDTH
    assert not workspace.state["events"] and workspace.state["canary"] == 0
    assert not workspace.is_held() and not workspace.is_retired()

    print("Verified hover, clicks, drag, scroll in both axes, "
          "edge limit, dismissal, Stop, geometry invalidation and overlap rejection. "
          "Canary events: 0.")


def run_acceptance(trials=100):
    if trials < 1:
        raise ValueError("trials must be positive")
    times = defaultdict(list)
    event_totals = defaultdict(int)
    workspace = Workspace()
    last_word_click = 0.0
    try:
        panel = WorkspacePanel(workspace, smoke=True)
        try:
            wait_for(lambda: panel.lease.get_sensitive(), 5)
            for trial in range(trials):
                gestures = (*zip(EXAMPLES, (1, 3, 5, 2)), *EXTRA_COMMANDS, (MENU_COMMAND, 3))
                for command, expected in gestures:
                    # Wait outside GTK's multi-click window before repeating a
                    # double-click at the exact same widget coordinates.
                    min_after = (last_word_click + workspace.double_click_limit + 0.05
                                 if command == EXAMPLES[2] and last_word_click else 0.0)
                    wait_fresh_reset(workspace, min_after)
                    initial = {EXTRA_COMMANDS[-1][0]: EXTRA_COMMANDS[-2][0], MENU_COMMAND: EXTRA_COMMANDS[0][0]}
                    if command in initial:
                        panel.lease.clicked()
                        panel.entry.set_text(initial[command])
                        panel.entry.emit("activate")
                        panel.receipt = None
                        panel.approve.clicked()
                        wait_for(lambda: panel.receipt is not None)
                        assert panel.receipt.status is Status.VERIFIED
                    panel.lease.clicked()
                    panel.entry.set_text(command)
                    panel.entry.emit("activate")
                    offer = panel.offer
                    assert offer, f"trial {trial} {command}: {panel.review_label.get_text()}"
                    panel.receipt = None
                    panel.approve.clicked()
                    assert not panel.broker.approve(offer)
                    wait_for(lambda: panel.receipt is not None, 3)
                    if command == EXAMPLES[2]:
                        last_word_click = monotonic()
                    receipt = panel.receipt
                    assert receipt.status is Status.VERIFIED, (trial, command, receipt, workspace.state)
                    assert receipt.attempts == receipt.delivered == expected
                    assert workspace.state["canary"] == 0 and not workspace.is_held()
                    times[command].append(receipt.elapsed_ms)
                    event_totals[command] += receipt.delivered
        finally:
            panel.destroy()
    finally:
        workspace.close()
        workspace.close()

    stops = []
    delivered_before_stop = 0
    held_cleanups = 0
    retirements = 0
    workspace = panel = None
    try:
        for trial in range(trials):
            if workspace is None or workspace.is_retired():
                if panel is not None:
                    panel.destroy()
                    panel = None
                if workspace is not None:
                    workspace.close()
                workspace = Workspace()
                panel = WorkspacePanel(workspace, smoke=True)
                wait_for(lambda: panel.lease.get_sensitive(), 5)
            expected_events = trial % 4
            wait_fresh_reset(workspace)
            panel.lease.clicked()
            if expected_events == 2:
                command = EXTRA_COMMANDS[(trial // 4) % 3][0]
            else:
                command = EXAMPLES[2]
            panel.entry.set_text(command)
            panel.entry.emit("activate")
            offer = panel.offer
            assert offer
            panel.receipt = None
            panel.approve.clicked()
            wait_for(lambda: panel.broker.execution is not None and
                     panel.broker.execution.delivered == expected_events, 3)
            was_held = workspace.is_held()
            started = monotonic()
            panel.stop("Acceptance Stop")
            stops.append((monotonic() - started) * 1000)
            receipt = panel.receipt
            expected_status = Status.UNKNOWN if expected_events else Status.CANCELLED
            assert receipt.status is expected_status and receipt.delivered == expected_events, (
                trial, expected_events, receipt)
            delivered_before_stop += receipt.delivered
            if was_held:
                held_cleanups += 1
            if workspace.is_retired():
                retirements += 1
            assert not workspace.is_held()
            assert not workspace.state["canary"]
            assert panel.broker.step() is None and not panel.broker.approve(offer)
    finally:
        if panel is not None:
            panel.destroy()
        if workspace is not None:
            workspace.close()

    for command, samples in times.items():
        print(f"{command}: {len(samples)}/{trials} verified, "
              f"{event_totals[command]} wl_pointer events, p95 {percentile(samples):.2f} ms")
    print(f"{trials} real wl_pointer Stop trials, p95 {percentile(stops):.3f} ms, "
          f"{delivered_before_stop} events before disarm, {held_cleanups} compositor-held cleanups, "
          f"{retirements} retired sessions")
    print("Zero canary events, duplicate executions, dispatches after Stop, or held buttons.")
    assert percentile(stops) < 100


def launch_workspace(smoke=False):
    workspace = Workspace()
    try:
        panel = WorkspacePanel(workspace, smoke)
        try:
            if smoke:
                check(panel)
            else:
                panel.connect("destroy", Gtk.main_quit)
                Gtk.main()
        finally:
            panel.destroy()
    finally:
        workspace.close()
        workspace.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--acceptance", action="store_true")
    parser.add_argument("--trials", type=int, default=100)
    args = parser.parse_args()
    if args.acceptance:
        run_acceptance(args.trials)
    else:
        launch_workspace(args.smoke)
