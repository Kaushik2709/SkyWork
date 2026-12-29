"""Opt-in GNOME pointer/window grant check. The diagnostic sends no input."""
import argparse
import ctypes
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "companion"))
from mouse_lock import SessionLock
from screencast import BUS, CAST, FLAGS, ROOT, SESSION, Gio, GLib, ScreenCast, stream_target, token

REMOTE = "org.freedesktop.portal.RemoteDesktop"
POINTER = 2
WINDOW = 2


class EISCheck:
    """Connect a libei sender and read seat capabilities without binding devices."""

    def __init__(self):
        self.context = None
        self.connected = False
        self.ei = ctypes.CDLL("libei.so.1")
        pointer = ctypes.c_void_p
        integer = ctypes.c_int
        # Signatures and constants from the stable libei-1.0 C interface.
        for name, result, args in (
            ("ei_new_sender", pointer, [pointer]),
            ("ei_configure_name", None, [pointer, ctypes.c_char_p]),
            ("ei_setup_backend_fd", integer, [pointer, integer]),
            ("ei_dispatch", None, [pointer]),
            ("ei_get_event", pointer, [pointer]),
            ("ei_event_get_type", integer, [pointer]),
            ("ei_event_get_seat", pointer, [pointer]),
            ("ei_seat_has_capability", ctypes.c_bool, [pointer, integer]),
            ("ei_event_unref", pointer, [pointer]),
            ("ei_unref", pointer, [pointer]),
        ):
            function = getattr(self.ei, name)
            function.restype = result
            function.argtypes = args

    def open(self, fd):
        self.context = self.ei.ei_new_sender(None)
        if not self.context:
            os.close(fd)
            raise OSError("Cannot allocate sender")
        self.ei.ei_configure_name(self.context, b"Desktop Assistant permission check")
        # libei owns the descriptor from this call until ei_unref().
        if self.ei.ei_setup_backend_fd(self.context, fd) != 0:
            self.close()
            raise OSError("EIS setup failed")

    def poll(self):
        self.ei.ei_dispatch(self.context)
        capabilities = None
        for _ in range(64):
            event = self.ei.ei_get_event(self.context)
            if not event:
                return capabilities
            try:
                kind = self.ei.ei_event_get_type(event)
                if kind == 1:  # EI_EVENT_CONNECT
                    self.connected = True
                elif kind in (2, 4):  # EI_EVENT_DISCONNECT or EI_EVENT_SEAT_REMOVED
                    raise OSError("EIS disconnected")
                elif kind == 3 and self.connected:  # EI_EVENT_SEAT_ADDED
                    seat = self.ei.ei_event_get_seat(event)
                    if not seat:
                        raise OSError("Invalid EIS seat")
                    capabilities = tuple(self.ei.ei_seat_has_capability(seat, cap)
                                         for cap in (1 << 1, 1 << 5, 1 << 4))
            finally:
                self.ei.ei_event_unref(event)
        raise OSError("EIS event queue overflow")

    def close(self):
        if self.context:
            self.ei.ei_unref(self.context)
            self.context = None


class PointerGrantCheck(ScreenCast):
    """One disposable RemoteDesktop session, with its own D-Bus connection."""

    def __init__(self, report):
        super().__init__(None, report)
        self.eis = None
        self.eis_timer = 0
        self.window_only = True
        self.started_once = False

    def start(self):
        if self.closed or self.started_once:
            raise RuntimeError("Use a new check for each consent")
        self.started_once = True
        try:
            self.eis = EISCheck()
            address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
            flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                     Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
            self.timer = GLib.timeout_add_seconds(60, self.timeout)
            Gio.DBusConnection.new_for_address(address, flags, None, None, self.connected)
        except (AttributeError, GLib.Error, OSError):
            self.fail("Session bus or libei unavailable")

    def connected(self, _, result):
        try:
            bus = Gio.DBusConnection.new_for_address_finish(result)
            if self.closed:
                bus.close(None, None)
                return
            self.bus = bus
            bus.set_exit_on_close(False)
            bus.connect("closed", lambda *_: self.fail("Session bus disconnected"))
            self.owner_subscription = bus.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                "/org/freedesktop/DBus", BUS, Gio.DBusSignalFlags.NONE, self.owner_changed)
            self.read_capabilities(REMOTE, self.remote_probed)
        except GLib.Error:
            self.fail("Session bus unavailable")

    def read_capabilities(self, portal, callback):
        self.bus.call(BUS, ROOT, "org.freedesktop.DBus.Properties", "GetAll",
                      GLib.Variant("(s)", (portal,)), GLib.VariantType.new("(a{sv})"),
                      FLAGS, 5000, None, callback)

    def remote_probed(self, bus, result):
        if self.closed:
            return
        try:
            properties, = bus.call_finish(result).unpack()
            if properties["version"] < 2 or not properties["AvailableDeviceTypes"] & POINTER:
                self.fail("RemoteDesktop pointer or EIS unavailable")
                return
            self.read_capabilities(CAST, self.probed)
        except (GLib.Error, KeyError, TypeError):
            self.fail("RemoteDesktop unavailable")

    def probed(self, bus, result):
        if self.closed:
            return
        try:
            properties, = bus.call_finish(result).unpack()
            if properties["version"] < 3 or not properties["AvailableSourceTypes"] & WINDOW:
                self.fail("Window sharing unavailable")
                return
            self.sender = bus.get_unique_name()[1:].replace(".", "_")
            session_id = token()
            self.session = f"{ROOT}/session/{self.sender}/{session_id}"
            self.close_subscription = bus.signal_subscribe(
                BUS, SESSION, "Closed", self.session, None, Gio.DBusSignalFlags.NONE,
                lambda *_: self.fail("Permission revoked"))
            self.request("CreateSession", "", (), {
                "session_handle_token": GLib.Variant("s", session_id)}, self.created, REMOTE)
        except (GLib.Error, KeyError, TypeError):
            self.fail("Window sharing unavailable")

    def created(self, results):
        if results["session_handle"] != self.session:
            raise ValueError("Unexpected session")
        self.request("SelectDevices", "o", (self.session,), {
            "types": GLib.Variant("u", POINTER),
            "persist_mode": GLib.Variant("u", 0),
        }, self.devices_selected, REMOTE)

    def devices_selected(self, _):
        self.request("SelectSources", "o", (self.session,), {
            "types": GLib.Variant("u", WINDOW),
            "multiple": GLib.Variant("b", False),
        }, self.selected)

    def selected(self, _):
        self.request("Start", "os", (self.session, ""), {}, self.started, REMOTE)

    def started(self, results):
        if type(results.get("devices")) is not int or results["devices"] != POINTER:
            self.fail("Expected pointer-only permission")
            return
        (stream,) = results["streams"]
        node, properties = stream
        if (not isinstance(properties, dict) or type(properties.get("source_type")) is not int
                or properties["source_type"] != WINDOW):
            self.fail("Expected one window source")
            return
        # Validate both the stream tuple and optional persistent serial.
        if type(node) is not int or not 0 < node < 2**32 - 1:
            raise ValueError("Invalid stream node")
        stream_target(node, properties)
        self.bus.call_with_unix_fd_list(
            BUS, ROOT, REMOTE, "ConnectToEIS", GLib.Variant("(oa{sv})", (self.session, {})),
            GLib.VariantType.new("(h)"), FLAGS, 5000, None, None, self.opened)

    def opened(self, bus, result):
        try:
            reply, descriptors = bus.call_with_unix_fd_list_finish(result)
            if self.closed:
                return
            index, = reply.unpack()
            if descriptors is None or descriptors.get_length() != 1 or index != 0:
                self.fail("Unexpected EIS descriptor")
                return
            self.eis.open(descriptors.get(index))
            self.eis_timer = GLib.timeout_add(10, self.poll_eis)
        except (GLib.Error, OSError, ValueError):
            self.fail("EIS connection unavailable")

    def poll_eis(self):
        try:
            capabilities = self.eis.poll()
        except OSError:
            self.fail("EIS disconnected")
            return False
        if capabilities is None:
            return True
        absolute, button, scroll = capabilities
        report = self.on_error
        self.close()
        report(f"Pointer-only grant and one window confirmed. EIS seat advertised "
               f"absolute motion {absolute}, buttons {button}, scroll {scroll}. "
               "Session closed. Desktop input stays in Guide mode.")
        return False

    def close(self):
        if self.closed:
            return
        if self.eis_timer:
            GLib.source_remove(self.eis_timer)
            self.eis_timer = 0
        if self.eis:
            self.eis.close()
        super().close()
        # A private sender also releases requests that raced session creation.
        if self.bus and not self.bus.is_closed():
            self.bus.close(None, None)


def main():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    window = Gtk.Window(title="Desktop Assistant · Check pointer permissions")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
    window.add(box)
    status = Gtk.Label(label="Check temporary pointer permission and one window in the system picker. "
                       "The permission can cover the whole desktop. This check sends no input, "
                       "reads no pixels and closes the session after the EIS handshake.",
                       wrap=True, max_width_chars=50, xalign=0)
    box.add(status)
    start = Gtk.Button(label="Open system permission picker", sensitive=False)
    stop = Gtk.Button(label="Stop and close")
    box.add(start)
    box.add(stop)
    check = PointerGrantCheck(status.set_text)

    def lock_changed(unlocked):
        if not unlocked and check.started_once:
            check.fail("Session locked or lock state unavailable")
        start.set_sensitive(unlocked and not check.started_once)

    lock = SessionLock(lock_changed)

    def begin(_button):
        if lock.unlocked and not check.started_once:
            start.set_sensitive(False)
            status.set_text("Checking permissions. Select a disposable window or cancel in the picker.")
            check.start()

    def cleanup(*_):
        check.close()
        lock.close()
        Gtk.main_quit()

    start.connect("clicked", begin)
    stop.connect("clicked", lambda *_: window.destroy())
    window.connect("destroy", cleanup)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    main()
