"""Window-bound actions in a cooperating GTK fixture over a private socket pair."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic

from companion import GLib, Gtk, LocalGuide, Panel
from mouse_control import Broker, COMMANDS, EFFECTS, parse
from mouse_fixture import EXAMPLES, FixtureAdapter, TargetWindow
from mouse_lock import SessionLock

MAX_PACKET = 1024
MAX_BATCH = 16
HEARTBEAT_INTERVAL = .1
PEER_TIMEOUT = .5
# Only these exact local commands can cross the channel. Dict order is shared
# by the two processes launched from the same source tree.
COMMAND_IDS = tuple(COMMANDS)


class Peer:
    def __init__(self, sock, receive, tick, lost):
        self.sock = sock
        self.receive, self.tick, self.lost = receive, tick, lost
        self.sock.setblocking(False)
        self.timer = GLib.timeout_add(10, self.poll)

    def send(self, *message):
        if self.sock is None:
            return False
        data = json.dumps(message, allow_nan=False).encode("ascii")
        try:
            if len(data) > MAX_PACKET or self.sock.send(data) != len(data):
                raise OSError("Invalid packet")
        except OSError:
            self.close()
            return False
        return True

    def poll(self):
        if self.sock is None:
            return False
        try:
            for _ in range(MAX_BATCH):
                try:
                    data = self.sock.recv(MAX_PACKET + 1)
                except BlockingIOError:
                    break
                if not data or len(data) > MAX_PACKET or not data.isascii():
                    raise ValueError("Invalid packet")
                message = json.loads(data)
                if type(message) is not list or not message or type(message[0]) is not str:
                    raise ValueError("Invalid message")
                self.receive(message)
                if self.sock is None:
                    return False
            else:
                raise ValueError("Too many pending messages")
            self.tick()
        except (OSError, ValueError, RecursionError):
            self.close()
        return self.sock is not None

    def close(self):
        if self.sock is None:
            return
        self.sock.close()
        self.sock = None
        GLib.source_remove(self.timer)
        self.lost()


class TargetService:
    def __init__(self, sock):
        self.target = TargetWindow("Mouse Control Test")
        self.canary = TargetWindow("Mouse Control Test")
        self.adapter = FixtureAdapter(self.target)
        self.broker = Broker(self.adapter)
        self.last_heartbeat = monotonic()
        self.review_id = 0
        self.reported_grant = None
        self.running = False
        self.interrupted = False
        self.peer = Peer(sock, self.receive, self.advance, self.disconnect)
        self.lock = SessionLock(self.lock_changed)
        self.target.connect("unmap", lambda *_: self.stop("Target hidden"))
        self.target.connect("delete-event", lambda *_: self.close())
        self.canary.connect("delete-event", lambda *_: self.close())
        self.canary.get_child().pack_end(Gtk.Label(label="Second window · excluded"), False, False, 0)
        self.capture_user_activity(self.target)
        self.capture_user_activity(self.canary)
        stop = Gtk.Button(label="Stop fixture control")
        stop.connect("clicked", lambda *_: self.stop("Stopped at target"))
        self.target.get_child().pack_end(stop, False, False, 0)
        self.target.show_all()
        self.canary.show_all()

    def lock_changed(self, unlocked):
        if not unlocked and self.broker.grant:
            self.stop("Session locked or lock state unavailable")
        self.peer.send("available", unlocked)

    def capture_user_activity(self, window):
        motion = Gtk.EventControllerMotion.new(window)
        scroll = Gtk.EventControllerScroll.new(window, Gtk.EventControllerScrollFlags.BOTH_AXES)
        keys = Gtk.EventControllerKey.new(window)
        buttons = Gtk.GestureMultiPress.new(window)
        buttons.set_button(0)
        for controller, signal in ((motion, "motion"), (scroll, "scroll"),
                                   (keys, "key-pressed"), (buttons, "pressed")):
            controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            controller.connect(signal, self.activity)
        window.controllers = motion, scroll, keys, buttons

    def activity(self, *_):
        # GTK may invoke a controller during widget work. Defer the
        # cancellation to the next main-loop turn in that case.
        if self.running:
            self.interrupted = True
        elif self.broker.grant:
            self.stop("User activity in fixture")
        return False

    def receive(self, message):
        operation, *args = message
        if operation == "heartbeat" and not args:
            self.last_heartbeat = monotonic()
        elif operation == "enable" and not args:
            self.stop("Lease replaced")
            if self.lock.unlocked and self.target.layout():
                self.broker.enable(self.adapter.scope)
            else:
                self.peer.send("unavailable")
            self.publish_grant()
        elif operation == "request" and len(args) == 2 and all(type(v) is int for v in args):
            self.review_id, command = args
            if not 0 <= command < len(COMMAND_IDS):
                raise ValueError("Invalid command")
            offer = self.broker.propose(COMMAND_IDS[command])
            self.peer.send("review", self.review_id, offer.id if offer else 0, offer.expires if offer else 0)
        elif operation == "approve" and len(args) == 1 and type(args[0]) is int:
            offer = self.broker.pending
            if not offer or offer.id != args[0] or not self.broker.approve(offer):
                self.peer.send("rejected")
        elif operation == "dismiss" and not args:
            self.broker.dismiss()
        elif operation == "stop" and not args:
            self.stop("Stopped at review")
        else:
            raise ValueError("Unknown fixture message")

    def publish_grant(self):
        expires = self.broker.grant.expires if self.broker.grant else 0
        if expires != self.reported_grant:
            self.reported_grant = expires
            self.peer.send("lease", expires)

    def advance(self):
        now = monotonic()
        if now - self.last_heartbeat >= PEER_TIMEOUT:
            self.peer.close()
            return
        if self.broker.grant and now >= self.broker.grant.expires:
            self.stop("Lease expired")
            return
        self.running = True
        try:
            receipt = self.broker.step()
        finally:
            self.running = False
        self.publish_receipt(receipt)
        if self.interrupted:
            self.interrupted = False
            self.stop("User activity in fixture")
        self.publish_grant()

    def publish_receipt(self, receipt):
        if receipt:
            self.peer.send("receipt", receipt.id, receipt.status.value, receipt.reason,
                           receipt.attempts, receipt.delivered, receipt.elapsed_ms,
                           sum(self.target.events.values()), sum(self.canary.events.values()))

    def stop(self, reason):
        self.publish_receipt(self.broker.disarm(reason))
        self.publish_grant()

    def close(self):
        self.peer.close()
        return True

    def disconnect(self):
        self.broker.disarm("Review disconnected")
        self.lock.close()
        self.target.destroy()
        self.canary.destroy()
        Gtk.main_quit()


class PeerReview(Panel):
    def __init__(self, sock):
        super().__init__(None, LocalGuide(), False)
        self.set_title("Mouse Control Test · Cooperating App Review")
        self.request_id = 0
        self.lease_expires = self.offer = self.approved = None
        self.receipt = None
        self.sent_at = 0
        self.review = Gtk.Label(label="Guide mode · unlocked GNOME session required",
                                xalign=0, wrap=True)
        self.box.add(self.review)
        self.review.show()
        row = Gtk.Box(spacing=6)
        self.enable = Gtk.Button(label="Enable fixture control", sensitive=False)
        self.approve = Gtk.Button(label="Approve once", sensitive=False)
        self.dismiss = Gtk.Button(label="Dismiss", sensitive=False)
        self.stop_button = Gtk.Button(label="Stop")
        for widget in (self.enable, self.approve, self.dismiss, self.stop_button):
            row.add(widget)
        self.box.add(row)
        row.show_all()
        self.enable.connect("clicked", self.enable_control)
        self.approve.connect("clicked", self.approve_action)
        self.dismiss.connect("clicked", self.dismiss_review)
        self.stop_button.connect("clicked", lambda *_: self.stop())
        self.entry.connect("changed", self.dismiss_review)
        self.peer = Peer(sock, self.receive, self.advance, self.disconnect)
        self.connect("destroy", lambda *_: self.peer.close())

    def enable_control(self, *_):
        self.stop()
        self.peer.send("enable")
        self.entry.grab_focus()

    def run_guide(self, command):
        if command.strip().lower() in ("stop", "clear"):
            self.stop()
            return
        self.voice.cancel()
        self.dismiss_review()
        candidate = parse(command)
        if not candidate or self.approved or not self.lease_expires:
            self.review.set_text("Blocked · enable fixture control and enter a supported request")
            return
        command_id = next(i for i, text in enumerate(COMMAND_IDS) if COMMANDS[text] == candidate)
        self.candidate = candidate
        self.peer.send("request", self.request_id, command_id)

    def dismiss_review(self, *_):
        self.request_id += 1
        self.clear_review()
        self.peer.send("dismiss")

    def clear_review(self):
        self.offer = None
        self.approve.set_sensitive(False)
        self.dismiss.set_sensitive(False)

    def approve_action(self, *_):
        if self.offer and monotonic() < self.offer[1]:
            self.approved = self.offer[0]
            self.receipt = None
            self.review.set_text("Approved · applying to the cooperating fixture")
            self.peer.send("approve", self.approved)
        self.clear_review()

    def receive(self, message):
        operation, *args = message
        if operation == "available" and len(args) == 1 and type(args[0]) is bool:
            self.enable.set_sensitive(args[0])
            if self.receipt is None and not self.lease_expires:
                label = ("Mouse Control Test · Guide mode" if args[0]
                         else "Guide mode · session locked or lock state unavailable")
                self.review.set_text(label)
        elif operation == "unavailable" and not args:
            self.review.set_text("Blocked · fixture or unlocked GNOME session unavailable")
        elif operation == "lease" and len(args) == 1:
            self.lease_expires, = args
            if self.lease_expires:
                self.review.set_text("Mouse Control Test · Fixture control active")
            elif not self.approved:
                self.clear_review()
                self.request_id += 1
                if self.receipt is None and self.enable.get_sensitive():
                    self.review.set_text("Mouse Control Test · Guide mode")
        elif operation == "review" and len(args) == 3:
            request, action_id, expires = args
            if request != self.request_id:
                return
            if not action_id:
                self.review.set_text("Blocked · fixture unavailable or review expired")
                return
            self.offer = action_id, expires
            action, target = self.candidate
            self.review.set_text(f"{action.value} · {target.value} · {EFFECTS[action]}")
            self.approve.set_sensitive(True)
            self.dismiss.set_sensitive(True)
        elif operation == "receipt" and len(args) == 8:
            action_id, status, reason, attempts, delivered, elapsed, events, canary = args
            if action_id == self.approved:
                self.approved = None
                self.receipt = status, attempts, delivered, elapsed, events, canary
                self.review.set_text(f"{status} · {reason}" if reason else status)
        elif operation == "rejected" and not args:
            self.approved = None
            self.review.set_text("Blocked · approval expired or revoked")
        else:
            raise ValueError("Invalid target response")

    def advance(self):
        now = monotonic()
        if now - self.sent_at >= HEARTBEAT_INTERVAL:
            self.sent_at = now
            if not self.peer.send("heartbeat"):
                return
        if self.offer and now >= self.offer[1]:
            self.dismiss_review()
            self.review.set_text("Cancelled · review expired")
        label = ("Enable fixture control" if not self.lease_expires or self.lease_expires <= now
                 else f"Renew fixture control ({int(self.lease_expires - now) + 1}s)")
        if self.enable.get_label() != label:
            self.enable.set_label(label)

    def stop(self, message=None):
        if hasattr(self, "peer"):
            self.request_id += 1
            self.clear_review()
            self.lease_expires = None
            self.review.set_text("Stopping fixture control" if self.approved else "Mouse Control Test · Guide mode")
            self.peer.send("stop")
        super().stop(message)

    def disconnect(self):
        self.clear_review()
        self.enable.set_sensitive(False)
        self.stop_button.set_sensitive(False)
        if self.approved:
            self.review.set_text("Outcome unknown · target disconnected")
            self.approved = None
        else:
            self.review.set_text("Blocked · target disconnected")


def wait_for(condition, seconds=3):
    deadline = monotonic() + seconds
    context = GLib.MainContext.default()
    wake = GLib.timeout_add(int(seconds * 1000), lambda: False)
    try:
        while not condition() and monotonic() < deadline:
            context.iteration(True)
    finally:
        if context.find_source_by_id(wake):
            GLib.source_remove(wake)
    assert condition()


def smoke(panel):
    wait_for(lambda: panel.lease_expires is not None and panel.enable.get_sensitive())
    panel.enable.clicked()
    wait_for(lambda: panel.lease_expires)
    total = 0
    for index, (command, count) in enumerate(zip(EXAMPLES, (1, 3, 5, 2))):
        panel.receipt = None
        if index == 2:
            panel.entry.set_text("")
            panel.voice.review(command)
            assert panel.voice.draft and panel.offer is None
        else:
            panel.entry.set_text(command)
        panel.entry.emit("activate")
        wait_for(lambda: panel.offer is not None)
        panel.approve.clicked()
        wait_for(lambda: panel.receipt is not None)
        status, attempts, delivered, elapsed, events, canary = panel.receipt
        total += count
        assert (status, attempts, delivered, events, canary) == ("Verified", count, count, total, 0), (
            panel.receipt, panel.review.get_text()
        )
        print(f"{command}: {status}, {delivered} modeled events, {elapsed:.1f} ms")

    panel.receipt = None
    panel.entry.set_text(EXAMPLES[0])
    panel.entry.emit("activate")
    wait_for(lambda: panel.offer is not None)
    started = monotonic()
    panel.approve.clicked()
    panel.stop_button.clicked()
    wait_for(lambda: panel.receipt is not None)
    status, attempts, delivered, _, events, canary = panel.receipt
    assert status in ("Cancelled", "Outcome unknown")
    assert attempts == delivered <= 1 and events == total + delivered and canary == 0
    print(f"Stop acknowledged in {(monotonic() - started) * 1000:.1f} ms, "
          f"{delivered} events before disarm. Canary events: 0.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--target-fd", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.target_fd is not None:
        TargetService(socket.socket(fileno=args.target_fd))
        Gtk.main()
        return
    launch_fixture(args.smoke)


def launch_fixture(run_smoke=False):
    local, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with child:
        target = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                   "--target-fd", str(child.fileno())], pass_fds=(child.fileno(),))
    try:
        panel = PeerReview(local)
        try:
            if run_smoke:
                smoke(panel)
            else:
                panel.connect("destroy", Gtk.main_quit)
                Gtk.main()
        finally:
            panel.destroy()
    finally:
        local.close()
        try:
            target.wait(timeout=2)
        except subprocess.TimeoutExpired:
            target.kill()
            target.wait()
        if target.returncode:
            raise SystemExit(target.returncode)


if __name__ == "__main__":
    main()
