import unittest
from dataclasses import replace
from time import monotonic
from unittest.mock import Mock, patch

from app_actions import LocalApproval, Proposal, Window, execute, parse


class EditorActionsTests(unittest.TestCase):
    def setUp(self):
        self.window = Window(":1.4", "/frame", 42, "Sample")
        self.review = Proposal(self.window, ("scroll", "down"), "/bar",
                               (700, 500), (689, 90, 11, 400), 0, 48, None, None)
        self.node = Mock()
        self.frame = Mock()
        self.frame.get_state_set.return_value.contains.return_value = True
        self.inspect = self.enterContext(patch("app_actions.inspect", return_value=(self.review, self.node)))
        self.enterContext(patch("app_actions.window_for", return_value=self.frame))

    def test_bounded_request_parser(self):
        self.assertEqual(parse("Select the word Example."), ("word", "Example"))
        self.assertEqual(parse("Double-click the word Example"), ("word", "Example"))
        self.assertEqual(parse("Click the Document Properties button"), ("click", "Document Properties"))
        self.assertEqual(parse("  Scroll UP   a little "), ("scroll", "up"))
        for text in ("Click Save", "Scroll down 9999", "select a sentence", "scroll left", "select x then scroll"):
            self.assertIsNone(parse(text))

    def test_different_control_or_geometry_needs_review(self):
        claim = Mock(return_value=True)
        for detail in ({"path": "/new"}, {"target": (600, 0, 12, 100)}, {"current": 5}):
            self.inspect.return_value = replace(self.review, **detail), self.node
            self.assertTrue(execute(self.review, claim, lambda: True).startswith("Blocked"))
        claim.assert_not_called()
        self.node.get_value_iface.assert_not_called()

    def test_focus_loss_between_handoff_and_dispatch(self):
        self.frame.get_state_set.return_value.contains.side_effect = [True, False]
        claim = Mock(return_value=True)
        self.assertTrue(execute(self.review, claim, lambda: True).startswith("Blocked"))
        claim.assert_not_called()
        self.node.get_value_iface.assert_not_called()

    def test_stop_during_target_inspection_prevents_dispatch(self):
        approval = LocalApproval(monotonic() + 5)
        def inspect(*_):
            approval.cancel()
            return self.review, self.node
        self.inspect.side_effect = inspect
        result = execute(self.review, approval.claim, approval.waiting)
        self.assertTrue(result.startswith("Cancelled"))
        self.node.get_value_iface.assert_not_called()

    def test_approved_scroll_is_one_call_with_readback(self):
        approval = LocalApproval(monotonic() + 5)
        with patch("app_actions.visible", return_value=True), patch("app_actions.read", return_value=48):
            self.assertEqual(execute(self.review, approval.claim, approval.waiting), "Verified · scrolled")
        self.node.get_value_iface.return_value.set_current_value.assert_called_once_with(48)
        self.assertFalse(approval.claim())
        self.assertTrue(approval.cancel())

    def test_editor_click_targets_only_the_reviewed_action(self):
        review = replace(self.review, command=("click", "Document Properties"), current=False, desired=True)
        self.inspect.return_value = review, self.node
        action = self.node.get_action_iface.return_value
        action.get_n_actions.return_value = 1
        action.get_action_name.return_value = "click"
        with patch("app_actions.visible", return_value=True), patch("app_actions.read", return_value=True):
            result = execute(review, lambda: True, lambda: True)
        self.assertEqual(result, "Verified · Document Properties opened")
        action.do_action.assert_called_once_with(0)

    def test_unacknowledged_write_stays_unknown(self):
        self.node.get_value_iface.return_value.set_current_value.return_value = False
        approval = LocalApproval(monotonic() + 5)
        result = execute(self.review, approval.claim, approval.waiting)
        self.assertTrue(result.startswith("Outcome unknown"))
        self.node.get_value_iface.return_value.set_current_value.assert_called_once_with(48)


if __name__ == "__main__":
    unittest.main()
