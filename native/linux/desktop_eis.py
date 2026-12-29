"""Opt-in RemoteDesktop + ScreenCast + libei desktop pointer/keyboard adapter.

Uses the documented xdg-desktop-portal RemoteDesktop and ScreenCast interfaces
plus libei.so.1. The user approves the permission once in GNOME's system picker.
All assistant-held buttons and keys are released on Stop, error, or close.
"""
from dataclasses import dataclass
import ctypes
from functools import wraps
import os
from pathlib import Path
import sys
from threading import RLock
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "companion"))
from desktop_actions import (
    BTN_LEFT, BTN_MIDDLE, BTN_RIGHT, encode_text, parse_shortcut,
)
from screencast import (
    BUS, CAST, FLAGS, ROOT, SESSION, Gio, GLib, ScreenCast, stream_target, token,
)

REMOTE = "org.freedesktop.portal.RemoteDesktop"
KEYBOARD = 1
POINTER = 2
DEVICES_REQUESTED = KEYBOARD | POINTER
SOURCE_MONITOR = 1

# libei-1.0 capability flags and event types (verified against installed libei.so.1).
EI_CAP_POINTER = 1 << 0
EI_CAP_POINTER_ABS = 1 << 1
EI_CAP_KEYBOARD = 1 << 2
EI_CAP_SCROLL = 1 << 4
EI_CAP_BUTTON = 1 << 5

EI_EVENT_CONNECT = 1
EI_EVENT_DISCONNECT = 2
EI_EVENT_SEAT_ADDED = 3
EI_EVENT_SEAT_REMOVED = 4
EI_EVENT_DEVICE_ADDED = 5
EI_EVENT_DEVICE_REMOVED = 6
EI_EVENT_DEVICE_PAUSED = 7
EI_EVENT_DEVICE_RESUMED = 8


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int
    mapping_id: str


def synchronized(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self.io_lock:
            return method(self, *args, **kwargs)
    return call


class EISClient:
    """Real libei sender capable of absolute pointer, click, scroll, and keyboard input."""

    def __init__(self, name: bytes = b"Desktop Assistant", cancelled=lambda: False,
                 keyboard_allowed=lambda: True):
        self.name = name
        self.cancelled = cancelled
        self.keyboard_allowed = keyboard_allowed
        self.io_lock = RLock()
        self.ei = ctypes.CDLL("libei.so.1")
        P, I, U, D, B, S, U64 = (
            ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_double,
            ctypes.c_bool, ctypes.c_char_p, ctypes.c_uint64,
        )
        for fn_name, res, args in (
            ("ei_new_sender", P, [P]),
            ("ei_configure_name", None, [P, S]),
            ("ei_setup_backend_fd", I, [P, I]),
            ("ei_get_fd", I, [P]),
            ("ei_dispatch", None, [P]),
            ("ei_get_event", P, [P]),
            ("ei_event_get_type", I, [P]),
            ("ei_event_get_seat", P, [P]),
            ("ei_event_get_device", P, [P]),
            ("ei_seat_has_capability", B, [P, I]),
            ("ei_device_has_capability", B, [P, I]),
            ("ei_device_get_region", P, [P, U]),
            ("ei_region_get_x", U, [P]),
            ("ei_region_get_y", U, [P]),
            ("ei_region_get_width", U, [P]),
            ("ei_region_get_height", U, [P]),
            ("ei_region_get_mapping_id", S, [P]),
            ("ei_device_start_emulating", None, [P, U]),
            ("ei_device_stop_emulating", None, [P]),
            ("ei_device_pointer_motion_absolute", None, [P, D, D]),
            ("ei_device_button_button", None, [P, U, B]),
            ("ei_device_scroll_discrete", None, [P, I, I]),
            ("ei_device_keyboard_key", None, [P, U, B]),
            ("ei_device_frame", None, [P, U64]),
            ("ei_now", U64, [P]),
            ("ei_device_ref", P, [P]),
            ("ei_device_unref", P, [P]),
            ("ei_event_unref", P, [P]),
            ("ei_unref", P, [P]),
        ):
            fn = getattr(self.ei, fn_name)
            fn.restype = res
            fn.argtypes = args
        self._bind_variadic = self.ei.ei_seat_bind_capabilities
        self.context = None
        self.connected = False
        self.ready = False
        self.sequence = 1
        self.devices: dict[int, tuple[object, set[int], list[Region], bool]] = {}
        self.held_buttons: set[tuple[int, int]] = set()
        self.held_keys: set[int] = set()
        self.last_pos: tuple[float, float] | None = None

    def open(self, fd: int):
        self.context = self.ei.ei_new_sender(None)
        if not self.context:
            os.close(fd)
            raise OSError("Cannot allocate libei sender")
        self.ei.ei_configure_name(self.context, self.name)
        if self.ei.ei_setup_backend_fd(self.context, fd) != 0:
            self.close()
            raise OSError("EIS setup failed")

    def _bind_seat(self, seat):
        caps = [
            cap for cap in (EI_CAP_POINTER_ABS, EI_CAP_KEYBOARD, EI_CAP_SCROLL, EI_CAP_BUTTON)
            if self.ei.ei_seat_has_capability(seat, cap)
        ]
        if not caps:
            raise OSError("EIS seat provides no pointer or keyboard capabilities")
        # Variadic C call terminated with sentinel 0.
        self._bind_variadic.restype = None
        self._bind_variadic.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * (len(caps) + 1)
        self._bind_variadic(seat, *caps, 0)

    def _read_regions(self, device) -> list[Region]:
        regions = []
        for idx in range(32):
            reg = self.ei.ei_device_get_region(device, idx)
            if not reg:
                break
            mapping = self.ei.ei_region_get_mapping_id(reg)
            regions.append(Region(
                self.ei.ei_region_get_x(reg),
                self.ei.ei_region_get_y(reg),
                self.ei.ei_region_get_width(reg),
                self.ei.ei_region_get_height(reg),
                mapping.decode("utf-8", errors="ignore") if mapping else "",
            ))
        return regions

    @synchronized
    def poll(self) -> bool:
        """Pump pending libei events. Returns True once at least one device is resumed."""
        if not self.context:
            return False
        self.ei.ei_dispatch(self.context)
        for _ in range(128):
            event = self.ei.ei_get_event(self.context)
            if not event:
                break
            try:
                kind = self.ei.ei_event_get_type(event)
                if kind == EI_EVENT_CONNECT:
                    self.connected = True
                elif kind in (EI_EVENT_DISCONNECT, EI_EVENT_SEAT_REMOVED):
                    raise OSError("EIS disconnected")
                elif kind == EI_EVENT_SEAT_ADDED and self.connected:
                    seat = self.ei.ei_event_get_seat(event)
                    if not seat:
                        raise OSError("Invalid EIS seat")
                    self._bind_seat(seat)
                elif kind == EI_EVENT_DEVICE_ADDED:
                    raw_dev = self.ei.ei_event_get_device(event)
                    if not raw_dev:
                        continue
                    dev = self.ei.ei_device_ref(raw_dev)
                    caps = {
                        cap for cap in (EI_CAP_POINTER, EI_CAP_POINTER_ABS, EI_CAP_KEYBOARD,
                                        EI_CAP_SCROLL, EI_CAP_BUTTON)
                        if self.ei.ei_device_has_capability(dev, cap)
                    }
                    self.devices[int(dev)] = [dev, caps, self._read_regions(dev), False]
                elif kind == EI_EVENT_DEVICE_REMOVED:
                    dev = self.ei.ei_event_get_device(event)
                    if not dev:
                        continue
                    entry = self.devices.pop(int(dev), None)
                    if entry:
                        self.ei.ei_device_unref(entry[0])
                elif kind == EI_EVENT_DEVICE_PAUSED:
                    dev = self.ei.ei_event_get_device(event)
                    if dev and int(dev) in self.devices:
                        self.devices[int(dev)][3] = False
                elif kind == EI_EVENT_DEVICE_RESUMED:
                    dev = self.ei.ei_event_get_device(event)
                    entry = self.devices.get(int(dev)) if dev else None
                    if entry:
                        self.ei.ei_device_start_emulating(entry[0], self.sequence)
                        self.sequence += 1
                        entry[3] = True
            finally:
                self.ei.ei_event_unref(event)
        self.ready = any(entry[3] for entry in self.devices.values())
        return self.ready

    def _device(self, cap: int):
        for entry in self.devices.values():
            if entry[3] and cap in entry[1]:
                return entry
        raise RuntimeError("Required EIS input device unavailable")

    def _frame(self, dev):
        self.ei.ei_device_frame(dev, self.ei.ei_now(self.context))

    def _pointer_target(self, mapping_id, size, position):
        matches = [(dev, region) for dev, caps, regions, resumed in self.devices.values()
                   if resumed and {EI_CAP_POINTER_ABS, EI_CAP_BUTTON, EI_CAP_SCROLL} <= caps
                   for region in regions
                   if (not mapping_id or region.mapping_id == mapping_id)
                   and (size is None or (region.width, region.height) == size)
                   and (position is None or (region.x, region.y) == position)]
        return matches[0] if len(matches) == 1 and (mapping_id or position is not None) else None

    @synchronized
    def region_for(self, mapping_id="", size=None, position=None) -> Region | None:
        match = self._pointer_target(mapping_id, size, position)
        return match[1] if match else None

    def can_type(self):
        with self.io_lock:
            return any(resumed and EI_CAP_KEYBOARD in caps
                       for _, caps, _, resumed in self.devices.values())

    def _check_dispatch(self):
        if self.cancelled():
            raise RuntimeError("Input cancelled")

    def _mapped_point(self, nx, ny, mapping_id, size, position):
        if not (0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0):
            raise ValueError("Normalized coordinates out of bounds")
        match = self._pointer_target(mapping_id, size, position)
        if match is None:
            raise RuntimeError("Shared monitor has no matching EIS pointer region")
        dev, region = match
        return dev, region.x + nx * (region.width - 1), region.y + ny * (region.height - 1)

    @synchronized
    def map_point(self, nx, ny, mapping_id="", size=None, position=None):
        _, x, y = self._mapped_point(nx, ny, mapping_id, size, position)
        return x, y

    @synchronized
    def move_to(self, nx, ny, mapping_id="", size=None, position=None):
        self._check_dispatch()
        dev, x, y = self._mapped_point(nx, ny, mapping_id, size, position)
        self.ei.ei_device_pointer_motion_absolute(dev, x, y)
        self._frame(dev)
        self.last_pos = (x, y)
        return dev

    @synchronized
    def _button(self, code, press, dev=None):
        if press:
            self._check_dispatch()
        if dev is None:
            dev = self._device(EI_CAP_BUTTON)[0]
        entry = self.devices.get(dev)
        if not entry or not entry[3]:
            raise RuntimeError("EIS pointer device unavailable")
        self.ei.ei_device_button_button(dev, code, press)
        self._frame(dev)
        if press:
            self.held_buttons.add((dev, code))
        else:
            self.held_buttons.discard((dev, code))

    def click(self, nx, ny, button="left", mapping_id="", size=None, position=None):
        code = {"left": BTN_LEFT, "right": BTN_RIGHT, "middle": BTN_MIDDLE}[button]
        dev = self.move_to(nx, ny, mapping_id, size, position)
        time.sleep(0.02)
        self._button(code, True, dev)
        time.sleep(0.02)
        self._button(code, False, dev)

    def double_click(self, nx, ny, mapping_id="", size=None, position=None):
        dev = self.move_to(nx, ny, mapping_id, size, position)
        time.sleep(0.02)
        for idx in range(2):
            self._button(BTN_LEFT, True, dev)
            time.sleep(0.02)
            self._button(BTN_LEFT, False, dev)
            if idx == 0:
                time.sleep(0.05)

    def drag(self, nx1, ny1, nx2, ny2, steps=8, mapping_id="", size=None, position=None, progress=None):
        dev = self.move_to(nx1, ny1, mapping_id, size, position)
        time.sleep(0.03)
        self._button(BTN_LEFT, True, dev)
        try:
            for step in range(1, steps + 1):
                t = step / steps
                nx, ny = nx1 + (nx2 - nx1) * t, ny1 + (ny2 - ny1) * t
                self.move_to(nx, ny, mapping_id, size, position)
                if progress:
                    progress(nx, ny)
                time.sleep(0.015)
        finally:
            self._button(BTN_LEFT, False, dev)

    @synchronized
    def _scroll(self, dx, dy, mapping_id, size, position):
        self._check_dispatch()
        match = self._pointer_target(mapping_id, size, position)
        if match is None:
            raise RuntimeError("Shared monitor has no matching EIS pointer region")
        dev, _ = match
        self.ei.ei_device_scroll_discrete(dev, dx, dy)
        self._frame(dev)

    def scroll(self, direction, steps=3, nx=None, ny=None, mapping_id="", size=None, position=None):
        if nx is not None and ny is not None:
            self.move_to(nx, ny, mapping_id, size, position)
            time.sleep(0.02)
        dx, dy = {"up": (0, -120), "down": (0, 120),
                  "left": (-120, 0), "right": (120, 0)}[direction]
        for _ in range(max(1, min(12, steps))):
            self._scroll(dx, dy, mapping_id, size, position)
            time.sleep(0.02)

    @synchronized
    def _key(self, code: int, press: bool):
        if press:
            self._check_dispatch()
            if not self.keyboard_allowed():
                raise RuntimeError("Focus the target app before typing or using shortcuts")
        dev, _, _, _ = self._device(EI_CAP_KEYBOARD)
        self.ei.ei_device_keyboard_key(dev, code, press)
        self._frame(dev)
        if press:
            self.held_keys.add(code)
        else:
            self.held_keys.discard(code)

    def type_text(self, text: str, delay: float = 0.012, should_stop=lambda: False):
        events = encode_text(text)
        shift = 42  # KEY_LEFTSHIFT
        for code, need_shift in events:
            if should_stop():
                break
            if need_shift:
                self._key(shift, True)
                time.sleep(0.005)
            self._key(code, True)
            time.sleep(0.005)
            self._key(code, False)
            if need_shift:
                time.sleep(0.005)
                self._key(shift, False)
            if delay > 0:
                time.sleep(delay)

    def shortcut(self, combo: str):
        mods, key = parse_shortcut(combo)
        for mod in mods:
            self._key(mod, True)
            time.sleep(0.01)
        try:
            self._key(key, True)
            time.sleep(0.02)
            self._key(key, False)
        finally:
            for mod in reversed(mods):
                time.sleep(0.01)
                self._key(mod, False)

    @synchronized
    def release_all(self):
        if not self.context:
            return
        for dev, code in list(self.held_buttons):
            try:
                self._button(code, False, dev)
            except RuntimeError:
                self.held_buttons.discard((dev, code))
        for code in list(self.held_keys):
            try:
                self._key(code, False)
            except RuntimeError:
                self.held_keys.discard(code)

    @synchronized
    def close(self):
        if not self.context:
            return
        self.release_all()
        for dev, _, _, resumed in self.devices.values():
            if resumed:
                self.ei.ei_device_stop_emulating(dev)
            self.ei.ei_device_unref(dev)
        self.devices.clear()
        self.ready = False
        self.connected = False
        self.ei.ei_unref(self.context)
        self.context = None


class DesktopSession(ScreenCast):
    """Combined ScreenCast + RemoteDesktop + libei session sharing one portal grant."""

    def __init__(self, on_frame, on_ready, on_error, needs_frame=lambda: True, masks=(),
                 cancelled=lambda: False, keyboard_allowed=lambda: True):
        super().__init__(on_frame, on_error, needs_frame=needs_frame, masks=masks)
        self.on_ready = on_ready
        self.eis = None
        self.eis_timer = 0
        self.granted_devices = 0
        self.mapping_id = ""
        self.monitor = None
        self.eis_deadline = 0
        self.cancelled = cancelled
        self.keyboard_allowed = keyboard_allowed
        self.ready_reported = False
        self.started_once = False

    def start(self):
        if self.closed or self.started_once:
            raise RuntimeError("Use a new session for each consent")
        self.started_once = True
        import gi
        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
        Gst.init(None)
        try:
            self.eis = EISClient(cancelled=self.cancelled, keyboard_allowed=self.keyboard_allowed)
            address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
            flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                     Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
            self.timer = GLib.timeout_add_seconds(60, self.timeout)
            Gio.DBusConnection.new_for_address(address, flags, None, None, self.connected)
        except (AttributeError, GLib.Error, OSError) as exc:
            print(f"[desktop_eis] start error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"Session bus or libei unavailable: {exc}")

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
            self._read_caps(REMOTE, self._remote_probed)
        except GLib.Error:
            self.fail("Session bus unavailable")

    def _read_caps(self, portal, callback):
        self.bus.call(BUS, ROOT, "org.freedesktop.DBus.Properties", "GetAll",
                      GLib.Variant("(s)", (portal,)), GLib.VariantType.new("(a{sv})"),
                      FLAGS, 5000, None, callback)

    def _remote_probed(self, bus, result):
        if self.closed:
            return
        try:
            props, = bus.call_finish(result).unpack()
            if props["version"] < 2 or not (props["AvailableDeviceTypes"] & POINTER):
                self.fail("RemoteDesktop pointer/EIS unavailable")
                return
            self._read_caps(CAST, self.probed)
        except (GLib.Error, KeyError, TypeError) as exc:
            print(f"[desktop_eis] remote probe error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"RemoteDesktop unavailable: {exc}")

    def probed(self, bus, result):
        if self.closed:
            return
        try:
            props, = bus.call_finish(result).unpack()
            if props["version"] < 3 or not (props["AvailableSourceTypes"] & SOURCE_MONITOR):
                self.fail("Monitor sharing unavailable")
                return
            self.sender = bus.get_unique_name()[1:].replace(".", "_")
            session_id = token()
            self.session = f"{ROOT}/session/{self.sender}/{session_id}"
            self.close_subscription = bus.signal_subscribe(
                BUS, SESSION, "Closed", self.session, None, Gio.DBusSignalFlags.NONE,
                lambda *_: self.fail("Permission revoked"))
            self.request("CreateSession", "", (), {
                "session_handle_token": GLib.Variant("s", session_id)}, self.created, REMOTE)
        except (GLib.Error, KeyError, TypeError) as exc:
            print(f"[desktop_eis] screencast probe error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"Screen sharing unavailable: {exc}")

    def created(self, results):
        if results["session_handle"] != self.session:
            raise ValueError("Unexpected session")
        self.request("SelectDevices", "o", (self.session,), {
            "types": GLib.Variant("u", DEVICES_REQUESTED),
            "persist_mode": GLib.Variant("u", 0),
        }, self._devices_selected, REMOTE)

    def _devices_selected(self, _):
        self.request("SelectSources", "o", (self.session,), {
            "types": GLib.Variant("u", SOURCE_MONITOR),
            "multiple": GLib.Variant("b", False),
        }, self.selected)

    def selected(self, _):
        self.request("Start", "os", (self.session, ""), {}, self.started, REMOTE)

    def started(self, results):
        devices = results.get("devices")
        if type(devices) is not int or not (devices & POINTER):
            self.fail("Pointer permission was not granted")
            return
        self.granted_devices = devices
        streams = results.get("streams") or ()
        if len(streams) != 1:
            self.fail("Expected exactly one shared monitor")
            return
        node, props = streams[0]
        if not isinstance(props, dict) or props.get("source_type", SOURCE_MONITOR) != SOURCE_MONITOR:
            self.fail("Expected a shared monitor")
            return
        self.properties = dict(props)
        self.mapping_id = str(props.get("mapping_id") or props.get("mapping-id") or "")
        position, size = props.get("position"), props.get("size")
        if (isinstance(position, (tuple, list)) and len(position) == 2
                and isinstance(size, (tuple, list)) and len(size) == 2
                and all(type(v) is int for v in (*position, *size)) and min(size) > 0):
            self.monitor = (*position, *size)
        self.eis_deadline = time.monotonic() + 8
        target = stream_target(node, props)
        # Open PipeWire remote FD for screenshots, then connect EIS sequentially
        # to avoid racing portal session state.
        self.bus.call_with_unix_fd_list(
            BUS, ROOT, CAST, "OpenPipeWireRemote", GLib.Variant("(oa{sv})", (self.session, {})),
            GLib.VariantType.new("(h)"), FLAGS, 5000, None, None,
            lambda b, r: self._pipewire_opened(b, r, target),
        )

    def _pipewire_opened(self, bus, result, target):
        try:
            reply, descriptors = bus.call_with_unix_fd_list_finish(result)
            if self.closed:
                return
            index, = reply.unpack()
            if descriptors is None or index >= descriptors.get_length():
                self.fail("PipeWire stream unavailable")
                return
            self.fd = descriptors.get(index)
            self.stream(f"pipewiresrc fd={self.fd} {target} do-timestamp=true keepalive-time=500")
            self.bus.call_with_unix_fd_list(
                BUS, ROOT, REMOTE, "ConnectToEIS", GLib.Variant("(oa{sv})", (self.session, {})),
                GLib.VariantType.new("(h)"), FLAGS, 5000, None, None, self._eis_opened,
            )
        except (GLib.Error, OSError, RuntimeError, ValueError) as exc:
            print(f"[desktop_eis] pipewire error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"PipeWire stream unavailable: {exc}")

    def _eis_opened(self, bus, result):
        try:
            reply, descriptors = bus.call_with_unix_fd_list_finish(result)
            if self.closed:
                return
            index, = reply.unpack()
            if descriptors is None or descriptors.get_length() != 1 or index != 0:
                self.fail("Unexpected EIS descriptor")
                return
            self.eis.open(descriptors.get(index))
            self.eis_timer = GLib.timeout_add(10, self._poll_eis)
        except (GLib.Error, OSError, ValueError) as exc:
            print(f"[desktop_eis] eis open error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"EIS connection unavailable: {exc}")

    def _poll_eis(self):
        if self.closed:
            return False
        try:
            ready = self.eis.poll()
        except OSError as exc:
            print(f"[desktop_eis] eis poll error: {exc}", file=sys.stderr, flush=True)
            self.fail(f"EIS disconnected: {exc}")
            return False
        region = self.eis.region_for(**self.pointer_scope()) if ready else None
        usable = region is not None and self.dimensions is not None
        if usable:
            usable = abs(region.width / region.height - self.dimensions[0] / self.dimensions[1]) < .01
        if self.granted_devices & KEYBOARD:
            usable = usable and self.eis.can_type()
        if self.ready_reported and not usable:
            self.fail("Input devices or monitor mapping changed · enable control again")
            return False
        if usable and not self.ready_reported:
            if self.monitor is None:
                self.monitor = (region.x, region.y, region.width, region.height)
            self.ready_reported = True
            self.on_ready(self.granted_devices)
        elif not usable and time.monotonic() >= self.eis_deadline:
            self.fail("Could not match the shared monitor to GNOME input devices")
            return False
        return True

    def pointer_scope(self):
        return dict(mapping_id=self.mapping_id, position=self.monitor[:2] if self.monitor else None,
                    size=self.monitor[2:] if self.monitor else None)

    def release_all(self):
        if self.eis:
            self.eis.release_all()

    def close(self):
        if self.closed:
            return
        if self.eis_timer:
            GLib.source_remove(self.eis_timer)
            self.eis_timer = 0
        if self.eis:
            self.eis.close()
            self.eis = None
        super().close()
        if self.bus and not self.bus.is_closed():
            self.bus.close(None, None)
