"""Read-only GNOME Shell observer client for a cooperating GTK process.

Use from a worker with a running GLib context. A Check result is a point-in-time
observation and cannot authorize pointer delivery.
"""
from dataclasses import dataclass
from time import monotonic
from uuid import UUID

from gi.repository import Gio, GLib

INTERFACE = "org.gnome.Shell.Extensions.DesktopAssistant"
PATH = "/org/gnome/Shell/Extensions/DesktopAssistant"
SHELL = "org.gnome.Shell"


@dataclass(frozen=True)
class Window:
    sequence: int
    left: int
    top: int
    width: int
    height: int

    def contains(self, x, y):
        return (type(x) is int and type(y) is int and
                0 <= x < self.width and 0 <= y < self.height)


class Observer:
    def __init__(self, revoked):
        self.revoked = revoked
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.window = self.token = self.owner = None
        self.subscriptions = []
        self.expires = 0

    def _call(self, method, params, response):
        return self.bus.call_sync(self.owner, PATH, INTERFACE, method, params,
                                  GLib.VariantType.new(response), Gio.DBusCallFlags.NO_AUTO_START,
                                  750, None).unpack()

    def begin(self):
        self.close()
        started = monotonic()
        try:
            self.owner, = self.bus.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "GetNameOwner", GLib.Variant("(s)", (SHELL,)), GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NO_AUTO_START, 750, None).unpack()
            self.subscriptions.append(self.bus.signal_subscribe(
                self.owner, INTERFACE, "Revoked", PATH, None, Gio.DBusSignalFlags.NONE, self._revoked))
            self.subscriptions.append(self.bus.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                "/org/freedesktop/DBus", SHELL, Gio.DBusSignalFlags.NONE, self._owner_changed))
            token, sequence, bounds = self._call("Begin", None, "(st(iiii))")
            if (str(UUID(token)) != token or not sequence or
                    not all(0 < size <= 16384 for size in bounds[2:])):
                raise ValueError("Invalid window observation")
            self.token = token
            self.window = Window(sequence, *bounds)
            self.expires = started + 10
            return self.window
        except (GLib.Error, ValueError):
            self.close()
            return None

    def check(self, x, y):
        if not self.window:
            return False
        if not self.window.contains(x, y) or monotonic() >= self.expires:
            self.close()
            self.revoked("invalid")
            return False
        try:
            hit, = self._call("Check", GLib.Variant("(sii)", (self.token, x, y)), "(b)")
            if hit and monotonic() < self.expires:
                return True
        except GLib.Error:
            pass
        self._invalidate("miss")
        return False

    def _owner_changed(self, _bus, _sender, _path, _interface, _signal, params):
        _, previous, _ = params.unpack()
        if previous == self.owner:
            self._invalidate("disconnect")

    def _revoked(self, _bus, sender, _path, _interface, _signal, params):
        token, reason = params.unpack()
        if sender == self.owner and token == self.token:
            self._invalidate(reason)

    def _invalidate(self, reason):
        self.token = None
        self.close()
        self.revoked(reason)

    def close(self):
        for subscription in self.subscriptions:
            self.bus.signal_unsubscribe(subscription)
        self.subscriptions.clear()
        if self.token:
            try:
                self._call("End", GLib.Variant("(s)", (self.token,)), "()")
            except GLib.Error:
                pass
        self.token = self.owner = self.window = None
