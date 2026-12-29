"""Follow lifecycle tests with isolated synthetic targets and no portal access."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from guide import Point
from search import Search


class FollowTests(unittest.TestCase):
    def setUp(self):
        self.panel = Mock(masks=[])
        self.panel.match_monitor.return_value = None
        self.panel.mask_panel.return_value = []
        with patch("search.Coordinator"):
            self.session = Search(self.panel, {"models": ["nvidia/nemotron-3.5-super-vl-120b-a12b"]}, follow=True)
        self.panel.stop.side_effect = lambda *_: self.session.close()
        self.addCleanup(self.session.close)
        self.frame = Image.new("RGB", (640, 480), "white")
        self.frame.paste("black", (300, 230, 340, 250))
        self.props = {"source_type": 2}
        self.session.ask("Find Orion")
        self.panel.clear_hint.reset_mock()
        self.session.lookup = Mock()

    def test_pause_cancels_worker_and_late_result(self):
        worker = Mock()
        worker.poll.return_value = 0
        self.session.worker = worker
        self.session.pause()
        self.session.finished(worker, self.frame, {"x": .5, "y": .5})
        self.assertFalse(self.session.needs_frame())
        self.assertIsNone(self.session.pending)
        self.session.resume()
        self.session.frame(self.frame, self.props)
        self.session.lookup.assert_not_called()
        self.assertTrue(self.session.observation.scene)
        self.assertFalse(self.session.observation.point)

    def test_delayed_cloud_result_after_scene_change(self):
        worker = Mock()
        self.session.worker = worker
        self.session.finished(worker, self.frame, {"x": .5, "y": .5})
        changed = self.frame.copy()
        changed.paste("blue", (0, 0, 640, 180))
        self.session.frame(changed, self.props)
        self.panel.found.assert_not_called()
        self.assertIsNone(self.session.observation.point)
        self.assertIsNotNone(self.session.observation.dirty_since)

    def test_mask_invalidates_visible_hint(self):
        self.session.question = ""
        self.session.observation.remember(self.frame, Point(.5, .5))
        self.panel.mask_panel.return_value = [(.4, .4, .6, .6)]
        self.session.frame(self.frame, self.props)
        self.panel.clear_hint.assert_called_once()
        self.session.lookup.assert_not_called()
        self.assertIsNone(self.session.observation.point)

    def test_permission_loss_and_queued_delivery(self):
        self.session.capture.fail("Sharing ended")
        self.assertTrue(self.session.closed)
        self.assertFalse(self.session.needs_frame())
        self.assertIsNone(self.session.observation)
        self.assertFalse(self.session.target)
        self.session.frame(self.frame, self.props)
        self.panel.found.assert_not_called()
        self.session.lookup.assert_not_called()

    def test_unmapped_monitor_stops_before_inference(self):
        self.session.frame(self.frame, {"source_type": 1})
        self.assertTrue(self.session.closed)
        self.session.lookup.assert_not_called()

    def test_blank_source_waits_for_content_without_uploading(self):
        with patch("search.time.monotonic", return_value=10) as now:
            blank = Image.new("RGB", self.frame.size)
            self.session.frame(blank, self.props)
            now.return_value = 14
            self.session.frame(blank, self.props)
            self.assertFalse(self.session.closed)
            self.session.lookup.assert_not_called()
            self.session.frame(self.frame, self.props)
            now.return_value = 14.5
            self.session.frame(self.frame, self.props)
            self.session.lookup.assert_called_once()
            self.assertTrue(self.session.automatic)

    def test_correction_drops_old_target(self):
        self.session.observation.remember(self.frame, Point(.5, .5))
        self.session.pending = (self.frame, Point(.5, .5))
        self.session.ask("Find Mercury")
        self.assertIsNone(self.session.observation.scene)
        self.assertIsNone(self.session.pending)
        self.assertEqual(self.session.target, "Find Mercury")
        self.assertFalse(self.session.automatic)

    def test_gemini_find_reuses_grant_until_fixed_expiry(self):
        from providers import GEMINI
        self.panel.find_share_seconds = 900
        with patch("search.Coordinator"):
            session = Search(self.panel, {"models": GEMINI})
        self.addCleanup(session.close)
        self.panel.stop.side_effect = lambda *_: session.close()
        session.lookup = Mock()
        worker = Mock()
        worker.poll.return_value = 0
        with patch("search.GLib.timeout_add_seconds", return_value=42) as timer:
            session.ask("Find Orion")
            session.frame(self.frame, self.props)
            timer.assert_called_once_with(900, session.expire)
            session.worker = worker
            session.finished(worker, self.frame, {"error": "Gemini service unavailable"})
            self.assertFalse(session.closed)
            self.assertEqual(session.expiry, 42)
            session.ask("Find Mercury")
            session.frame(self.frame, self.props)
            self.assertEqual(timer.call_count, 1)
            session.worker = worker
            session.expire()
            self.assertTrue(session.closed)
            session.finished(worker, self.frame, {"x": .5, "y": .5})
            self.assertIsNone(session.pending)
            self.panel.found.assert_not_called()

    def test_followup_uses_verified_target_and_discards_context_at_stop(self):
        self.session.ask("Find Orion")
        self.assertFalse(self.session.ask("Find it again"))
        worker = Mock()
        worker.poll.return_value = 0
        self.session.worker = worker
        self.session.finished(worker, self.frame, {"x": .5, "y": .5})
        # Receiving a proposal is insufficient until the next frame validates it.
        self.assertFalse(self.session.ask("Find it again"))
        self.session.frame(self.frame, self.props)
        self.panel.found.assert_called_once()
        self.assertTrue(self.session.ask("Find Mercury below it"))
        self.assertEqual(self.session.question, "Find Mercury below orion")
        self.assertEqual(self.session.conversation.last_query, "Find Orion")
        self.session.close()
        self.assertEqual(self.session.conversation.last_query, "")

    def test_explanation_waits_for_fresh_frame_and_rejects_changed_target(self):
        from providers import GEMINI
        self.session.model = {"models": GEMINI}
        worker = Mock()
        worker.poll.return_value = 0
        self.session.worker = worker
        self.session.finished(worker, self.frame, {"x": .5, "y": .5})
        self.session.frame(self.frame, self.props)
        self.assertTrue(self.session.ask("What does that do?"))
        self.session.worker = worker
        self.session.finished(worker, self.frame, {"answer": "Opens Orion", "engine": GEMINI[0]})
        self.panel.show_answer.assert_not_called()
        changed = self.frame.copy()
        changed.paste("white", (297, 226, 343, 254))
        self.session.frame(changed, self.props)
        self.panel.show_answer.assert_not_called()
        self.assertIsNone(self.session.reference)

    def test_pending_explanation_is_discarded_on_stop(self):
        from providers import GEMINI
        self.session.model = {"models": GEMINI}
        self.assertTrue(self.session.ask("Describe this screen"))
        worker = Mock()
        worker.poll.return_value = 0
        self.session.worker = worker
        self.session.close()
        self.session.finished(worker, self.frame, {"answer": "Orion", "engine": GEMINI[0]})
        self.panel.show_answer.assert_not_called()
        self.assertIsNone(self.session.pending_answer)
