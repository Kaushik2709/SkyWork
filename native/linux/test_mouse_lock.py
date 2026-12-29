import unittest
from unittest.mock import Mock, patch

from gi.repository import GLib
from mouse_lock import SessionLock


class SessionLockTests(unittest.TestCase):
    def setUp(self):
        self.changed = Mock()
        with patch("mouse_lock.Gio.bus_watch_name", return_value=1):
            self.monitor = SessionLock(self.changed)
        self.bus = Mock()
        self.bus.call_finish.return_value = GLib.Variant("(b)", (False,))

    def test_signal_beats_outstanding_query(self):
        self.monitor.appeared(self.bus, None, ":1.7")
        old_generation = self.monitor.generation
        self.monitor.active_changed(None, None, None, None, None, GLib.Variant("(b)", (True,)))
        self.monitor.queried(self.bus, None, old_generation)
        self.assertFalse(self.monitor.unlocked)
        self.changed.assert_not_called()

    def test_owner_loss_revokes_unlocked_state(self):
        self.monitor.appeared(self.bus, None, ":1.7")
        self.monitor.queried(self.bus, None, self.monitor.generation)
        self.changed.assert_called_once_with(True)
        self.monitor.vanished()
        self.assertFalse(self.monitor.unlocked)
        self.changed.assert_called_with(False)
        self.bus.signal_unsubscribe.assert_called_once()
