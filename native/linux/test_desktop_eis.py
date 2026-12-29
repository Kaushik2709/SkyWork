"""Tests for the opt-in RemoteDesktop + libei desktop pointer/keyboard adapter."""
import ctypes
import os
import unittest
from unittest.mock import Mock

from desktop_actions import BTN_LEFT, BTN_MIDDLE, BTN_RIGHT, KEY_H, KEY_LEFTCTRL, KEY_LEFTSHIFT, KEY_T
from desktop_eis import (
    DEVICES_REQUESTED, DesktopSession, EI_CAP_BUTTON, EI_CAP_KEYBOARD,
    EI_CAP_POINTER_ABS, EI_CAP_SCROLL, KEYBOARD, POINTER, REMOTE,
)
from screencast import BUS, CAST, REQUEST, SESSION, Gio, GLib


class EISRoundTripTests(unittest.TestCase):
    def setUp(self):
        try:
            self.eis = ctypes.CDLL("libeis.so.1")
            self.client = ctypes.CDLL("libei.so.1")
        except OSError:
            self.skipTest("libei/libeis unavailable")
        P, I, U, D, B, S = (
            ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32,
            ctypes.c_double, ctypes.c_bool, ctypes.c_char_p,
        )
        for name, res, args in (
            ("eis_new", P, [P]),
            ("eis_setup_backend_fd", I, [P]),
            ("eis_backend_fd_add_client", I, [P]),
            ("eis_dispatch", None, [P]),
            ("eis_get_event", P, [P]),
            ("eis_event_get_type", I, [P]),
            ("eis_event_get_client", P, [P]),
            ("eis_event_get_seat", P, [P]),
            ("eis_client_connect", None, [P]),
            ("eis_client_new_seat", P, [P, S]),
            ("eis_seat_configure_capability", None, [P, I]),
            ("eis_seat_add", None, [P]),
            ("eis_seat_new_device", P, [P]),
            ("eis_device_configure_name", None, [P, S]),
            ("eis_device_configure_capability", None, [P, I]),
            ("eis_device_new_region", P, [P]),
            ("eis_region_set_offset", None, [P, U, U]),
            ("eis_region_set_size", None, [P, U, U]),
            ("eis_region_set_mapping_id", None, [P, S]),
            ("eis_region_add", None, [P]),
            ("eis_device_add", None, [P]),
            ("eis_device_resume", None, [P]),
            ("eis_event_unref", P, [P]),
            ("eis_unref", P, [P]),
            ("eis_seat_unref", P, [P]),
            ("eis_device_unref", P, [P]),
            ("eis_event_pointer_get_absolute_x", D, [P]),
            ("eis_event_pointer_get_absolute_y", D, [P]),
            ("eis_event_button_get_button", U, [P]),
            ("eis_event_button_get_is_press", B, [P]),
            ("eis_event_scroll_get_discrete_dx", I, [P]),
            ("eis_event_scroll_get_discrete_dy", I, [P]),
            ("eis_event_keyboard_get_key", U, [P]),
            ("eis_event_keyboard_get_key_is_press", B, [P]),
        ):
            fn = getattr(self.eis, name)
            fn.restype = res
            fn.argtypes = args

        from desktop_eis import EISClient
        self.sender = EISClient(b"test-sender")
        self.srv = self.eis.eis_new(None)
        self.assertEqual(self.eis.eis_setup_backend_fd(self.srv), 0)
        fd = self.eis.eis_backend_fd_add_client(self.srv)
        self.sender.open(fd)
        self.seat = self.dev = None
        self.received = []
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        self.sender.close()
        if self.dev:
            self.eis.eis_device_unref(self.dev)
        if self.seat:
            self.eis.eis_seat_unref(self.seat)
        self.eis.eis_unref(self.srv)

    def _pump(self, steps=10):
        for _ in range(steps):
            self.eis.eis_dispatch(self.srv)
            while ev := self.eis.eis_get_event(self.srv):
                try:
                    t = self.eis.eis_event_get_type(ev)
                    if t == 1:
                        c = self.eis.eis_event_get_client(ev)
                        self.eis.eis_client_connect(c)
                        self.seat = self.eis.eis_client_new_seat(c, b"default")
                        for cap in (EI_CAP_POINTER_ABS, EI_CAP_KEYBOARD, EI_CAP_SCROLL, EI_CAP_BUTTON):
                            self.eis.eis_seat_configure_capability(self.seat, cap)
                        self.eis.eis_seat_add(self.seat)
                    elif t == 3:
                        s = self.eis.eis_event_get_seat(ev)
                        self.dev = self.eis.eis_seat_new_device(s)
                        self.eis.eis_device_configure_name(self.dev, b"virtual")
                        for cap in (EI_CAP_POINTER_ABS, EI_CAP_KEYBOARD, EI_CAP_SCROLL, EI_CAP_BUTTON):
                            self.eis.eis_device_configure_capability(self.dev, cap)
                        for ox, width, height, mid in ((0, 1920, 1080, b"mon-0"), (1920, 1280, 720, b"win-1")):
                            r = self.eis.eis_device_new_region(self.dev)
                            self.eis.eis_region_set_offset(r, ox, 0)
                            self.eis.eis_region_set_size(r, width, height)
                            self.eis.eis_region_set_mapping_id(r, mid)
                            self.eis.eis_region_add(r)
                        self.eis.eis_device_add(self.dev)
                        self.eis.eis_device_resume(self.dev)
                    elif t == 400:
                        self.received.append((
                            "abs",
                            round(self.eis.eis_event_pointer_get_absolute_x(ev), 1),
                            round(self.eis.eis_event_pointer_get_absolute_y(ev), 1),
                        ))
                    elif t == 500:
                        self.received.append((
                            "btn",
                            self.eis.eis_event_button_get_button(ev),
                            self.eis.eis_event_button_get_is_press(ev),
                        ))
                    elif t == 603:
                        self.received.append((
                            "scroll",
                            self.eis.eis_event_scroll_get_discrete_dx(ev),
                            self.eis.eis_event_scroll_get_discrete_dy(ev),
                        ))
                    elif t == 700:
                        self.received.append((
                            "key",
                            self.eis.eis_event_keyboard_get_key(ev),
                            self.eis.eis_event_keyboard_get_key_is_press(ev),
                        ))
                finally:
                    self.eis.eis_event_unref(ev)
            self.sender.poll()

    def test_pointer_scroll_shortcut_typing_and_release(self):
        self._pump(20)
        self.assertTrue(self.sender.ready)
        # Region selection by mapping_id.
        x, y = self.sender.map_point(0.5, 0.5, mapping_id="win-1")
        self.assertAlmostEqual(x, 1920 + 0.5 * 1279, places=1)
        self.assertAlmostEqual(y, 0.5 * 719, places=1)

        self.sender.click(0.5, 0.5, button="left", mapping_id="mon-0")
        self.sender.click(0.25, 0.25, button="right", mapping_id="mon-0")
        self.sender.click(0.25, 0.25, button="middle", mapping_id="mon-0")
        self.sender.scroll("down", steps=2, mapping_id="mon-0")
        self.sender.scroll("right", steps=1, mapping_id="mon-0")
        self.sender.shortcut("ctrl+t")
        self.sender.type_text("H", delay=0)
        # Simulate stuck button & key released cleanly by release_all().
        self.sender._button(BTN_LEFT, True)
        self.sender._key(KEY_LEFTCTRL, True)
        self.sender.release_all()
        self.assertFalse(self.sender.held_buttons)
        self.assertFalse(self.sender.held_keys)
        self._pump(10)

        self.assertIn(("btn", BTN_LEFT, True), self.received)
        self.assertIn(("btn", BTN_LEFT, False), self.received)
        self.assertIn(("btn", BTN_RIGHT, True), self.received)
        self.assertIn(("btn", BTN_MIDDLE, True), self.received)
        self.assertIn(("scroll", 0, 120), self.received)
        self.assertIn(("scroll", 120, 0), self.received)
        self.assertIn(("key", KEY_LEFTCTRL, True), self.received)
        self.assertIn(("key", KEY_T, True), self.received)
        self.assertIn(("key", KEY_T, False), self.received)
        self.assertIn(("key", KEY_LEFTSHIFT, True), self.received)
        self.assertIn(("key", KEY_H, True), self.received)
        self.assertIn(("key", KEY_LEFTSHIFT, False), self.received)

    def test_rejects_unmapped_monitor_and_cancelled_button(self):
        self._pump(20)
        with self.assertRaisesRegex(RuntimeError, "matching EIS pointer region"):
            self.sender.click(0.5, 0.5, mapping_id="missing", size=(1920, 1080))
        with self.assertRaisesRegex(RuntimeError, "matching EIS pointer region"):
            self.sender.click(0.5, 0.5, size=(1920, 1080))
        self.assertEqual(self.sender.map_point(0.5, 0.5, size=(1920, 1080), position=(0, 0)),
                         (959.5, 539.5))
        checks = iter((False, True))
        self.sender.cancelled = lambda: next(checks)
        with self.assertRaisesRegex(RuntimeError, "Input cancelled"):
            self.sender.click(0.5, 0.5, mapping_id="mon-0")
        self._pump()
        self.assertEqual(self.received, [("abs", 959.5, 539.5)])
        self.assertFalse(self.sender.held_buttons)


class DesktopSessionPortalTests(unittest.TestCase):
    def setUp(self):
        self.on_frame = Mock()
        self.on_ready = Mock()
        self.on_error = Mock()
        self.session = DesktopSession(self.on_frame, self.on_ready, self.on_error)
        self.addCleanup(self.session.close)
        self.bus = Mock()
        self.bus.get_unique_name.return_value = ":1.80"
        self.bus.signal_subscribe.return_value = 1
        self.bus.is_closed.return_value = False
        self.session.bus = self.bus
        self.session.eis = Mock(ready=False)
        self.bus.call_finish.return_value.unpack.return_value = ({"version": 5, "AvailableSourceTypes": 3},)
        self.session.probed(self.bus, None)

    def _reply(self, portal, method, results, code=0):
        args = self.bus.call.call_args.args
        self.assertEqual(args[2:4], (portal, method))
        path = self.session.pending
        self.bus.call_finish.return_value.unpack.return_value = (path,)
        args[-1](self.bus, None)
        reply = Mock()
        reply.unpack.return_value = code, results
        cb = self.bus.signal_subscribe.call_args.args[-1]
        cb(self.bus, None, path, REQUEST, "Response", reply)
        return args[4].unpack()[-1]

    def test_requests_pointer_and_keyboard_and_opens_both_fds(self):
        self._reply(REMOTE, "CreateSession", {"session_handle": self.session.session})
        opts = self._reply(REMOTE, "SelectDevices", {})
        self.assertEqual(opts["types"], DEVICES_REQUESTED)
        self.assertEqual(opts["persist_mode"], 0)
        opts = self._reply(CAST, "SelectSources", {})
        self.assertEqual(opts["types"], 1)
        self.assertFalse(opts["multiple"])
        self._reply(REMOTE, "Start", {
            "devices": POINTER | KEYBOARD,
            "streams": [(55, {"source_type": 1, "mapping_id": "mon-0"})],
        })
        self.assertEqual(self.bus.call_with_unix_fd_list.call_args.args[2:4],
                         (CAST, "OpenPipeWireRemote"))
        # Simulate PipeWire descriptor returning cleanly -> ConnectToEIS follows.
        descriptors = Gio.UnixFDList.new()
        with open(os.devnull, "rb") as dummy:
            descriptors.append(dummy.fileno())
        self.bus.call_with_unix_fd_list_finish.return_value = (GLib.Variant("(h)", (0,)), descriptors)
        self.session.stream = Mock()
        self.session._pipewire_opened(self.bus, None, "path=55")
        methods = [call.args[2:4] for call in self.bus.call_with_unix_fd_list.call_args_list]
        self.assertEqual(methods, [(CAST, "OpenPipeWireRemote"), (REMOTE, "ConnectToEIS")])
        self.assertEqual(self.session.granted_devices, POINTER | KEYBOARD)
        self.assertEqual(self.session.mapping_id, "mon-0")

    def test_denies_without_pointer_grant(self):
        self._reply(REMOTE, "CreateSession", {"session_handle": self.session.session})
        self._reply(REMOTE, "SelectDevices", {})
        self._reply(CAST, "SelectSources", {})
        self._reply(REMOTE, "Start", {
            "devices": KEYBOARD,
            "streams": [(55, {"source_type": 1})],
        })
        self.assertTrue(self.session.closed)
        self.bus.call_with_unix_fd_list.assert_not_called()
        self.on_error.assert_called_once_with("Pointer permission was not granted")


if __name__ == "__main__":
    unittest.main()
