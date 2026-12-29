import io
import json
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from gemini import MODELS
from grounding import TemporaryFailure
from intent_planner import GeminiPlanner, live_evidence_sources, parse_assessment, parse_decision, parse_intent, parse_plan
from locate_worker import run_task
from vision import VisionError


def reply(value):
    return json.dumps({"candidates": [{"finishReason": "STOP", "content": {
        "parts": [{"text": json.dumps(value)}],
    }}]}).encode()


def task(*steps, **extra):
    return {"goal": "Browser task", "steps": list(steps), **extra}


class IntentPlanTests(unittest.TestCase):
    def test_search_preserves_subject_and_domain_without_creating_a_url(self):
        for instruction, subject in [("Fresh tab please and look for Ada Lovelace", "Ada Lovelace"),
                                     ("Google facebook.com in a new tab", "facebook.com"),
                                     ("Could you look up new GTK releases in another tab?", "new GTK releases")]:
            with self.subTest(instruction=instruction):
                result = parse_plan(task({"action": "new_tab"}, {"action": "search", "text": subject}), instruction)
                self.assertEqual([step.kind for step in result.steps], ["new_tab", "search"])
                self.assertEqual(result.steps[0].target, "New tab button")
                self.assertEqual(result.steps[1].text, subject)
        result = parse_plan(task({"action": "navigate", "text": "example.net/docs"}), "Go to example.net/docs")
        self.assertEqual(result.steps[0].text, "https://example.net/docs")

    def test_in_app_search_copies_the_current_request_and_requires_review(self):
        proposal = task({"action": "app_search", "text": "invoices"}, application="Files")
        result = parse_plan(proposal, "Search for invoices in Files")
        self.assertEqual((result.steps[0].kind, result.steps[0].text), ("app_search", "invoices"))
        self.assertTrue(result.steps[0].sensitive)
        with self.assertRaisesRegex(VisionError, "changed the requested search terms"):
            parse_plan(proposal, "Search for receipts in Files", ("Search for invoices in Files",))

    def test_literal_type_and_named_app(self):
        proposal = task({"action": "launch", "target": "Text Editor"},
                        {"action": "type", "target": "document field", "text": "Ada's notes!"},
                        application="Text Editor")
        instruction = "Open Text Editor and type Ada's notes!"
        result = parse_plan(proposal, instruction)
        self.assertEqual(result.application, "Text Editor")
        self.assertEqual(result.steps[1].text, "Ada's notes!")
        self.assertEqual(result.steps[1].target, "document field")
        self.assertEqual(parse_plan(proposal, "Open it and type that", (instruction,)), result)
        with self.assertRaisesRegex(VisionError, "changed the text"):
            parse_plan(proposal, "Open it and type something else")

    def test_clarification_guide_and_wait_are_bounded(self):
        result = parse_plan({"question": "Which app?"}, "Open it")
        self.assertEqual(result.question, "Which app?")
        self.assertEqual(result.steps, ())
        guide = {"action": "guide", "target": "Bluetooth switch"}
        result = parse_plan(task(guide), "Point to Bluetooth")
        self.assertEqual(result.steps[0].kind, "guide")
        with self.assertRaisesRegex(VisionError, "guide request"):
            parse_plan(task(guide, {"action": "click", "target": "Bluetooth switch"}), "Point to Bluetooth")
        result = parse_plan(task({"action": "wait", "seconds": 4, "target": "Downloads folder"}),
                            "Wait for Downloads")
        self.assertEqual((result.steps[0].steps, result.steps[0].target), (4, "Downloads folder"))

    def test_untrusted_fields_handles_and_unbounded_effects_are_rejected(self):
        for field in [
            {"action": "run", "text": "command"},
            {"action": "click", "target": "button", "approved": True},
            {"action": "click", "target": "button", "x": .5, "y": .5},
            {"action": "launch", "target": "/bin/program"},
            {"action": "launch", "target": "Text Editor; other"},
            {"action": "navigate", "text": "https://user@example.net"},
            {"action": "navigate", "text": "file:///etc/hosts"},
            {"action": "navigate", "text": "javascript:example"},
            {"action": "navigate", "text": "mailto:test@example.net"},
            {"action": "key", "shortcut": "ctrl+alt+t"},
            {"action": "key", "shortcut": "alt+f2"},
            {"action": "scroll", "direction": "down", "steps": True},
            {"action": "wait", "seconds": 9},
            {"action": "type", "text": "hello\nworld"},
        ]:
            with self.subTest(field=field), self.assertRaises(VisionError):
                parse_plan(task(field), "Desktop task")
        with self.assertRaises(VisionError):
            parse_plan(task(*[dict(action="new_tab")] * 9), "Open tabs")

    def test_sensitive_action_is_decided_locally(self):
        result = parse_plan(task({"action": "click", "target": "Remove my draft"}), "Clear that draft")
        self.assertTrue(result.steps[0].sensitive)
        result = parse_plan(task({"action": "click", "target": "Continue"}), "Send my message")
        self.assertTrue(result.steps[0].sensitive)


class GeminiPlannerTests(unittest.TestCase):
    def setUp(self):
        self.key = Mock(return_value="example-test-key")
        self.usage = Mock(automatic=False)
        self.usage.update.return_value = 0
        self.planner = GeminiPlanner(MODELS, self.key, self.usage)

    @patch("gemini.request")
    def test_text_planning_uses_gemini_without_an_image(self, request):
        proposal = task({"action": "new_tab"}, {"action": "search", "text": "Ada Lovelace"})
        request.return_value = (200, reply(proposal), 0)
        instruction = "Fresh tab please and look for Ada Lovelace"
        context = ("Open the browser", "Browser opened")
        self.assertEqual(self.planner.plan(instruction, context), proposal)
        model, key, body, timeout = request.call_args.args
        self.assertEqual((model, key, timeout), (MODELS[0], "example-test-key", 14))
        payload = json.loads(body)
        self.assertIn("responseJsonSchema", payload["generationConfig"])
        parts = payload["contents"][0]["parts"]
        self.assertEqual(len(parts), 1)
        self.assertEqual(json.loads(parts[0]["text"]), {"instruction": instruction, "recent_context": list(context)})
        self.key.assert_called_once_with(provider="gemini")

    @patch("gemini.request")
    def test_model_fallback_is_bounded_and_only_for_temporary_failures(self, request):
        proposal = {"question": "Which app?"}
        request.side_effect = [(503, b"", 0), (200, reply(proposal), 0)]
        self.assertEqual(self.planner.plan("Open it"), proposal)
        self.assertEqual(self.planner.used, MODELS[1])
        request.reset_mock(side_effect=True)
        request.return_value = (200, reply(task({"action": "run"})), 0)
        with self.assertRaises(VisionError):
            self.planner.plan("Open it")
        request.assert_called_once()

    @patch("gemini.request")
    def test_transient_overload_then_timeout_can_recover_without_replaying_input(self, request):
        proposal = {"goal": "Read the document", "constraints": [], "success": ["Report its heading"]}
        request.side_effect = [(503, b"", 0), TemporaryFailure("Gemini request timed out"),
                               (200, reply(proposal), 0)]
        self.assertEqual(self.planner.intent("Read the page in qpdfview"), proposal)
        self.assertEqual([call.args[0] for call in request.call_args_list], [MODELS[0], MODELS[1], MODELS[0]])

    @patch("gemini.request")
    def test_primary_rate_limit_survives_fallback_network_errors(self, request):
        self.usage.update.side_effect = [23, 0, 0]
        request.side_effect = TemporaryFailure("Gemini request timed out")
        with self.assertRaisesRegex(TemporaryFailure, "rate limit.*timed out"):
            self.planner.intent("Read the page in qpdfview")
        self.assertEqual([call.args[0] for call in request.call_args_list], list(MODELS[1:]))

    @patch("gemini.request")
    def test_new_decision_schema_requires_action_specific_fields(self, request):
        request.return_value = (200, reply({"status": "act", "step": {"action": "navigate",
                                          "text": "https://example.org"}, "expect": "The page loads"}), 0)
        intent = {"goal": "Read a heading", "constraints": [], "success": ["Report the heading"]}
        self.planner.decide("Visit https://example.org in Chrome", (), intent, None, [], "review")
        schema = json.loads(request.call_args.args[2])["generationConfig"]["responseJsonSchema"]
        actions = schema["anyOf"][0]["properties"]["step"]["anyOf"]
        navigate, = [item for item in actions if "navigate" in item["properties"]["action"]["enum"]]
        self.assertIn("text", navigate["required"])
        self.assertNotIn("shortcut", navigate["properties"])

    @patch("gemini.request")
    def test_assessment_reports_evidence_or_recovery_locator_only(self, request):
        suggestion = {"status": "retry", "message": "The same control has a plus sign", "target": "Tab strip plus button"}
        request.return_value = (200, reply(suggestion), 0)
        args = ("Open a tab", "A new tab", "Click New tab", Image.new("RGB", (32, 32)))
        result = self.planner.assess(*args, recovery=True)
        self.assertEqual(parse_assessment(result, recovery=True).target, "Tab strip plus button")
        with self.assertRaises(VisionError):
            self.planner.assess(*args)
        with self.assertRaises(VisionError):
            parse_assessment({"status": "verified", "message": "New tab visible", "action": "click"})

    @patch("gemini.request")
    def test_worker_sends_goal_visible_controls_and_current_image(self, request):
        intent = {"goal": "Read the selected document", "constraints": ["If present"],
                  "success": ["Report the total shown in the document"]}
        observation = {"application": "Document Reader", "editable": False, "controls": [
            {"role": "button", "name": "Next page", "states": ["enabled"], "bounds": [42, 90, 52, 99]},
        ]}
        next_action = {"status": "act", "step": {"action": "click", "target": "Next page button"},
                       "expect": "The next page is visible"}
        request.side_effect = [(200, reply(intent), 0), (200, reply(next_action), 0)]
        common = {"question": "Read the total if the document is open", "model": {"models": list(MODELS)},
                  "context": []}
        intent_request = dict(common, kind="intent")
        self.assertEqual(run_task(intent_request, set(intent_request), io.BytesIO(), self.key),
                         {"kind": "intent", "proposal": intent})
        first_payload = json.loads(request.call_args.args[2])
        self.assertEqual(len(first_payload["contents"][0]["parts"]), 1)

        frame = Image.new("RGB", (32, 32), "#334455")
        live_request = dict(common, kind="next", intent=intent, observation=observation, history=[],
                            mode="review", size=frame.size)
        result = run_task(live_request, set(live_request), io.BytesIO(frame.tobytes()), self.key)
        self.assertEqual(result, {"kind": "next", "proposal": next_action})
        text_part, image_part = json.loads(request.call_args.args[2])["contents"][0]["parts"]
        self.assertEqual(json.loads(text_part["text"])["observation"], observation)
        self.assertEqual(image_part["inlineData"]["mimeType"], "image/png")

    def test_live_decisions_require_one_allowed_action_or_available_evidence(self):
        intent = parse_intent({"goal": "Read the total", "application": "Reader",
                               "constraints": ["If it is visible"], "success": ["Report the total"]})
        self.assertEqual(intent.constraints, ("If it is visible",))
        self.assertEqual(intent.application, "Reader")
        completion = {"status": "done", "message": "The total is 10", "source": "screen",
                      "evidence": "The total line reads 10"}
        self.assertEqual(parse_decision(completion, "Read the total", (), ["screen"]).status, "done")
        for proposal in [
            completion,
            {"status": "act", "step": {"action": "run", "text": "program"}, "expect": "Runs"},
            {"status": "act", "step": {"action": "click", "x": 10, "target": "Yes"}, "expect": "Selected"},
            {"status": "act", "step": {"action": "type", "text": "different"}, "expect": "Typed"},
            {"status": "act", "step": {"action": "wait", "seconds": 2}, "expect": "Loaded", "opens_window": True},
        ]:
            with self.subTest(proposal=proposal), self.assertRaises(VisionError):
                parse_decision(proposal, "Read the total", (), [])

    def test_launch_uses_local_window_confirmation_with_or_without_provider_flag(self):
        proposal = {"status": "act", "step": {"action": "launch", "target": "Settings"},
                    "expect": "Settings opens"}
        for extra in ({}, {"opens_window": True}, {"opens_window": False}):
            with self.subTest(extra=extra):
                decision = parse_decision(proposal | extra, "Open Settings and check Bluetooth", (), [])
                self.assertEqual(decision.step.kind, "launch")
                self.assertFalse(decision.opens_window)

    def test_prior_verified_search_cannot_verify_a_withheld_folder_open(self):
        observation = {"controls": []}
        search = {"effect": "Verified · search results are visible in Files"}
        folder = {"effect": "No input sent · the window changed"}
        self.assertIn("effect", live_evidence_sources(observation, [search], False))
        self.assertNotIn("effect", live_evidence_sources(observation, [search, folder], False))
