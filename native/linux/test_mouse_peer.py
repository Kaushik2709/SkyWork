import json
import socket
import unittest
from unittest.mock import Mock, patch

from mouse_peer import MAX_BATCH, MAX_PACKET, Peer, TargetService


class PeerTests(unittest.TestCase):
    def setUp(self):
        self.parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(self.parent.close)
        self.receive, self.tick, self.lost = Mock(), Mock(), Mock()
        self.peer = Peer(child, self.receive, self.tick, self.lost)
        self.addCleanup(self.peer.close)

    def test_stop_is_read_before_next_dispatch(self):
        order = []
        self.peer.receive = lambda packet: order.append(packet[0])
        self.peer.tick = lambda: order.append("step")
        self.parent.sendall(b'["approve", 4]')
        self.parent.sendall(b'["stop"]')
        self.assertTrue(self.peer.poll())
        self.assertEqual(order, ["approve", "stop", "step"])

    def test_peer_loss_after_queued_approval_does_not_dispatch(self):
        self.parent.sendall(b'["approve", 4]')
        self.parent.close()
        self.assertFalse(self.peer.poll())
        self.receive.assert_called_once_with(["approve", 4])
        self.lost.assert_called_once()
        self.tick.assert_not_called()
        self.peer.close()
        self.lost.assert_called_once()

    def test_oversized_packet_revokes_channel(self):
        self.parent.sendall(b"x" * (MAX_PACKET + 1))
        self.assertFalse(self.peer.poll())
        self.lost.assert_called_once()
        self.receive.assert_not_called()
        self.tick.assert_not_called()

    def test_queue_limit_prevents_dispatch(self):
        for _ in range(MAX_BATCH):
            self.parent.sendall(b'["heartbeat"]')
        self.assertFalse(self.peer.poll())
        self.tick.assert_not_called()
        self.lost.assert_called_once()

    def test_replies_preserve_packet_boundaries(self):
        self.assertTrue(self.peer.send("review", 5, 1, 2.0))
        self.assertTrue(self.peer.send("lease", 6.0))
        self.assertEqual(json.loads(self.parent.recv(MAX_PACKET)), ["review", 5, 1, 2.0])
        self.assertEqual(json.loads(self.parent.recv(MAX_PACKET)), ["lease", 6.0])


class TargetServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = TargetService.__new__(TargetService)
        self.service.broker = Mock()
        self.service.peer = Mock()
        self.service.last_heartbeat = 1.0

    def test_stalled_review_revokes_before_step(self):
        with patch("mouse_peer.monotonic", return_value=2):
            self.service.advance()
        self.service.peer.close.assert_called_once()
        self.service.broker.step.assert_not_called()

    def test_foreign_approval_does_not_consume_current_review(self):
        self.service.broker.pending.id = 4
        self.service.receive(["approve", 5])
        self.service.broker.approve.assert_not_called()
        self.service.peer.send.assert_called_once_with("rejected")

    def test_target_activity_disarms_grant(self):
        self.service.running = False
        self.service.stop = Mock()
        self.assertFalse(self.service.activity())
        self.service.stop.assert_called_once_with("User activity in fixture")

    def test_session_lock_revokes_grant(self):
        self.service.stop = Mock()
        self.service.lock_changed(False)
        self.service.stop.assert_called_once_with("Session locked or lock state unavailable")
        self.service.peer.send.assert_called_once_with("available", False)
        self.service.broker.step.assert_not_called()

    def test_locked_session_cannot_enable(self):
        self.service.lock = Mock(unlocked=False)
        self.service.stop = Mock()
        self.service.publish_grant = Mock()
        self.service.receive(["enable"])
        self.service.broker.enable.assert_not_called()
        self.service.peer.send.assert_called_once_with("unavailable")
