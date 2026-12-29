"""Unit tests for the read-only GNOME Shell observer client."""
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from gi.repository import GLib
from mouse_gnome import Observer, Window


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.revoked = Mock()
        self.bus = Mock()
        self.bus.signal_subscribe.side_effect = [11, 12]
        with patch("mouse_gnome.Gio.bus_get_sync", return_value=self.bus):
            self.observer = Observer(self.revoked)
        self.token = str(uuid4())

    def begin_with(self, token=None, sequence=7, bounds=(10, 20, 380, 300)):
        self.bus.signal_subscribe.side_effect = [11, 12]
        self.bus.call_sync.side_effect = [
            Mock(unpack=lambda: (":1.50",)),
            Mock(unpack=lambda: (token or self.token, sequence, bounds)),
        ]
        return self.observer.begin()

    def test_window_contains_only_strict_in_bounds_ints(self):
        window = Window(1, 0, 0, 100, 50)
        self.assertTrue(window.contains(0, 0))
        self.assertTrue(window.contains(99, 49))
        self.assertFalse(window.contains(-1, 0))
        self.assertFalse(window.contains(100, 0))
        self.assertFalse(window.contains(0, 50))
        self.assertFalse(window.contains(True, 0))
        self.assertFalse(window.contains(1.0, 1))

    def test_begin_rejects_invalid_token_sequence_or_bounds(self):
        self.assertIsNone(self.begin_with(token="not-a-uuid"))
        self.assertIsNone(self.begin_with(sequence=0))
        self.assertIsNone(self.begin_with(bounds=(0, 0, 0, 100)))
        self.assertIsNone(self.begin_with(bounds=(0, 0, 20000, 100)))
        self.assertIsNone(self.observer.window)

    def test_begin_check_and_close_once(self):
        window = self.begin_with()
        self.assertEqual(window, Window(7, 10, 20, 380, 300))
        self.bus.call_sync.side_effect = [Mock(unpack=lambda: (True,)), Mock(unpack=lambda: ())]
        self.assertTrue(self.observer.check(10, 10))
        self.observer.close()
        self.observer.close()
        self.assertEqual(self.bus.signal_unsubscribe.call_count, 2)
        self.assertEqual(self.bus.call_sync.call_args.args[3], "End")

    def test_out_of_bounds_check_revokes_without_dbus_call(self):
        self.begin_with()
        self.bus.call_sync.reset_mock()
        self.bus.call_sync.side_effect = [Mock(unpack=lambda: ())]
        self.assertFalse(self.observer.check(380, 10))
        self.bus.call_sync.assert_called_once()  # End only, never Check
        self.assertEqual(self.bus.call_sync.call_args.args[3], "End")
        self.revoked.assert_called_once_with("invalid")

    def test_revocation_ignores_foreign_sender_or_token(self):
        self.begin_with()
        self.observer._revoked(None, ":1.99", None, None, None,
                               Mock(unpack=lambda: (self.token, "focus")))
        self.observer._revoked(None, ":1.50", None, None, None,
                               Mock(unpack=lambda: (str(uuid4()), "focus")))
        self.revoked.assert_not_called()
        self.observer._revoked(None, ":1.50", None, None, None,
                               Mock(unpack=lambda: (self.token, "geometry")))
        self.revoked.assert_called_once_with("geometry")
        self.assertIsNone(self.observer.window)

    def test_owner_change_invalidates(self):
        self.begin_with()
        self.observer._owner_changed(None, None, None, None, None,
                                     GLib.Variant("(sss)", ("org.gnome.Shell", ":1.50", ":1.51")))
        self.revoked.assert_called_once_with("disconnect")
        self.assertIsNone(self.observer.window)

    def test_miss_invalidates(self):
        self.begin_with()
        self.bus.call_sync.side_effect = [Mock(unpack=lambda: (False,)), Mock(unpack=lambda: ())]
        self.assertFalse(self.observer.check(10, 10))
        self.revoked.assert_called_once_with("miss")
        self.assertIsNone(self.observer.window)


if __name__ == "__main__":
    unittest.main()
