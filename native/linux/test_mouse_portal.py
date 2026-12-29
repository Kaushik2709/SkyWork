"""Portal lifecycle with synthetic D-Bus replies and a private libeis peer."""
import ctypes
import os
import unittest
from unittest.mock import Mock

from mouse_portal import EISCheck, PointerGrantCheck, REMOTE
from screencast import BUS, CAST, Gio, GLib, REQUEST, SESSION


class GrantTests(unittest.TestCase):
    def setUp(self):
        self.report = Mock()
        self.check = PointerGrantCheck(self.report)
        self.addCleanup(self.check.close)
        self.bus = Mock()
        self.bus.get_unique_name.return_value = ":1.45"
        self.bus.signal_subscribe.return_value = 1
        self.bus.is_closed.return_value = False
        self.check.bus = self.bus
        self.check.eis = Mock()
        self.check.eis.poll.return_value = (True, True, False)
        self.bus.call_finish.return_value.unpack.return_value = ({
            "AvailableSourceTypes": 3, "version": 5,
        },)
        self.check.probed(self.bus, None)

    def response(self, portal, method, results, code=0):
        args = self.bus.call.call_args.args
        self.assertEqual(args[2:4], (portal, method))
        values = args[4].unpack()
        if method != "CreateSession":
            self.assertEqual(values[0], self.check.session)
        path = self.check.pending
        self.bus.call_finish.return_value.unpack.return_value = (path,)
        args[-1](self.bus, None)
        reply = Mock()
        reply.unpack.return_value = code, results
        callback = self.bus.signal_subscribe.call_args.args[-1]
        callback(self.bus, None, path, REQUEST, "Response", reply)
        return values[-1]

    def select(self):
        options = self.response(REMOTE, "CreateSession", {"session_handle": self.check.session})
        self.assertTrue(self.check.session.endswith(options["session_handle_token"]))
        options = self.response(REMOTE, "SelectDevices", {})
        self.assertEqual(options["types"], 2)
        self.assertEqual(options["persist_mode"], 0)
        options = self.response(CAST, "SelectSources", {})
        self.assertEqual(options["types"], 2)
        self.assertFalse(options["multiple"])
        self.assertNotIn("persist_mode", options)

    def start(self):
        self.select()
        self.response(REMOTE, "Start", {"devices": 2, "streams": [(37, {"source_type": 2})]})
        args = self.bus.call_with_unix_fd_list.call_args.args
        self.assertEqual(args[2:4], (REMOTE, "ConnectToEIS"))
        self.assertEqual(args[4].unpack(), (self.check.session, {}))

    def test_handshake_and_close_once(self):
        self.start()
        descriptors = Gio.UnixFDList.new()
        with open(os.devnull, "rb") as dummy:
            descriptors.append(dummy.fileno())
        self.bus.call_with_unix_fd_list_finish.return_value = (GLib.Variant("(h)", (0,)), descriptors)
        self.check.eis.open.side_effect = os.close
        self.check.opened(self.bus, None)
        self.assertFalse(self.check.poll_eis())
        self.check.close()
        self.check.eis.close.assert_called_once()
        self.bus.close.assert_called_once()
        self.assertTrue(self.check.closed)
        self.assertIn("Pointer-only grant", self.report.call_args.args[0])

    def test_wrong_devices(self):
        self.select()
        self.response(REMOTE, "Start", {"devices": 3, "streams": [(37, {"source_type": 2})]})
        self.assertTrue(self.check.closed)
        self.bus.call_with_unix_fd_list.assert_not_called()

    def test_monitor_instead_of_window(self):
        self.select()
        self.response(REMOTE, "Start", {"devices": 2, "streams": [(37, {"source_type": 1})]})
        self.assertTrue(self.check.closed)
        self.bus.call_with_unix_fd_list.assert_not_called()

    def test_duplicate_window_stream(self):
        self.select()
        self.response(REMOTE, "Start", {"devices": 2, "streams": [(37, {"source_type": 2})] * 2})
        self.assertTrue(self.check.closed)
        self.bus.call_with_unix_fd_list.assert_not_called()

    def test_bad_stream_node_with_valid_serial(self):
        self.select()
        self.response(REMOTE, "Start", {
            "devices": 2, "streams": [(0, {"source_type": 2, "pipewire-serial": 42})],
        })
        self.assertTrue(self.check.closed)
        self.bus.call_with_unix_fd_list.assert_not_called()

    def test_denied_and_discarded(self):
        self.response(REMOTE, "CreateSession", {}, code=2)
        self.report.assert_called_once_with("Sharing denied")
        self.assertTrue(self.check.closed)

    def test_cancelled(self):
        self.select()
        self.response(REMOTE, "Start", {}, code=1)
        self.report.assert_called_once_with("Sharing cancelled")
        self.assertTrue(self.check.closed)

    def test_revoked_before_creation(self):
        pending = self.check.pending
        signal = self.bus.signal_subscribe.call_args_list[0].args
        self.assertEqual(signal[:4], (BUS, SESSION, "Closed", self.check.session))
        signal[-1]()
        self.report.assert_called_once_with("Permission revoked")
        self.assertTrue(self.check.closed)
        self.assertEqual(self.bus.call.call_args_list[-2].args[1:4], (pending, REQUEST, "Close"))
        self.assertEqual(self.bus.call.call_args.args[1:4], (self.check.session, SESSION, "Close"))

    def test_stop_before_eis_reply(self):
        self.start()
        self.check.close()
        descriptors = Mock()
        self.bus.call_with_unix_fd_list_finish.return_value = (Mock(), descriptors)
        self.check.opened(self.bus, None)
        descriptors.get.assert_not_called()
        self.check.eis.open.assert_not_called()

    def test_descriptor_index_validation(self):
        self.start()
        descriptors = Mock()
        descriptors.get_length.return_value = 1
        self.bus.call_with_unix_fd_list_finish.return_value = (GLib.Variant("(h)", (1,)), descriptors)
        self.check.opened(self.bus, None)
        self.report.assert_called_once_with("Unexpected EIS descriptor")
        descriptors.get.assert_not_called()
        self.assertTrue(self.check.closed)

    def test_portal_owner_replacement(self):
        self.start()
        self.check.owner_changed(None, None, None, None, None,
                                 GLib.Variant("(sss)", (BUS, ":1.2", ":1.3")))
        self.assertTrue(self.check.closed)
        self.check.eis.close.assert_called_once()


class EISHandshakeTests(unittest.TestCase):
    def test_local_seat_capabilities_and_sender_disconnect(self):
        try:
            server = ctypes.CDLL("libeis.so.1")
            check = EISCheck()
        except OSError:
            self.skipTest("libei and libeis unavailable")
        pointer = ctypes.c_void_p
        integer = ctypes.c_int
        for name, result, args in (
            ("eis_new", pointer, [pointer]),
            ("eis_setup_backend_fd", integer, [pointer]),
            ("eis_backend_fd_add_client", integer, [pointer]),
            ("eis_dispatch", None, [pointer]),
            ("eis_get_event", pointer, [pointer]),
            ("eis_event_get_type", integer, [pointer]),
            ("eis_event_get_client", pointer, [pointer]),
            ("eis_client_connect", None, [pointer]),
            ("eis_client_new_seat", pointer, [pointer, ctypes.c_char_p]),
            ("eis_seat_configure_capability", None, [pointer, integer]),
            ("eis_seat_add", None, [pointer]),
            ("eis_seat_unref", pointer, [pointer]),
            ("eis_event_unref", pointer, [pointer]),
            ("eis_unref", pointer, [pointer]),
        ):
            function = getattr(server, name)
            function.restype = result
            function.argtypes = args

        context = server.eis_new(None)
        self.assertTrue(context)
        self.addCleanup(server.eis_unref, context)
        self.assertEqual(server.eis_setup_backend_fd(context), 0)
        fd = server.eis_backend_fd_add_client(context)
        self.assertGreaterEqual(fd, 0)
        check.open(fd)
        self.addCleanup(check.close)
        capabilities = None
        for _ in range(20):
            server.eis_dispatch(context)
            event = server.eis_get_event(context)
            if event:
                try:
                    if server.eis_event_get_type(event) == 91:  # Sync replies on event unref.
                        continue
                    self.assertEqual(server.eis_event_get_type(event), 1)
                    client = server.eis_event_get_client(event)
                    server.eis_client_connect(client)
                    seat = server.eis_client_new_seat(client, b"fixture")
                    server.eis_seat_configure_capability(seat, 1 << 1)
                    server.eis_seat_configure_capability(seat, 1 << 5)
                    server.eis_seat_add(seat)
                    server.eis_seat_unref(seat)
                finally:
                    server.eis_event_unref(event)
            capabilities = check.poll()
            if capabilities:
                break
        self.assertEqual(capabilities, (True, True, False))
        check.close()
        check.close()
        with self.assertRaises(OSError):
            os.fstat(fd)
