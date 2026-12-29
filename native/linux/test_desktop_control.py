import io
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from PIL import Image

from companion import Gtk  # Load the same GTK version as the application.
from application_map import ApplicationMap, MappedControl
from desktop_actions import Step
from desktop_control import DesktopControl, FocusUnavailable, LaunchOutcome, TargetChanged, TaskEnded
from desktop_targets import ForegroundTarget
from gemini import MODELS
from guide import Point
from guide_wire import identity, pack, read
from grounding import TemporaryFailure
from vision import VisionError


class DesktopFocusTests(unittest.TestCase):
    def setUp(self):
        self.control = DesktopControl.__new__(DesktopControl)
        self.control.generation = 1
        self.control.stop_event = Mock()
        self.control.stop_event.is_set.return_value = False
        self.control.is_active = Mock(return_value=True)
        self.control._post = Mock()

    def test_handoff_uses_keyboard_focus(self):
        panel = Mock()
        panel.is_active.return_value = True
        panel.has_toplevel_focus.return_value = False
        self.control._focus_changed(panel, None)
        with patch("desktop_control.time.monotonic", side_effect=[0, .1, .4]):
            self.assertTrue(self.control._wait_for_handoff(1))

    def test_handoff_times_out_with_keyboard_focus(self):
        self.control.panel_focused = True
        with patch("desktop_control.time.monotonic", side_effect=[0, 16]):
            self.assertFalse(self.control._wait_for_handoff(1))
        self.control._post.assert_called_with(1, "Focus timed out · use Alt+Tab after submitting", "error")

    def test_idle_cursor_uses_the_panel_anchor(self):
        self.control.panel = SimpleNamespace(reduced=False)
        self.control.cursor = Mock()
        area = object()
        self.control._monitor_rect = Mock(return_value=area)
        self.control._cursor_origin = Mock(return_value=Point(.45, .12))
        self.control._show_cursor("idle")
        self.control.cursor.show.assert_called_once_with(area, "idle", Point(.45, .12),
                                                         reduced=False, direction=None)


class DesktopLocatorTests(unittest.TestCase):
    def setUp(self):
        self.control = DesktopControl.__new__(DesktopControl)
        self.control.panel = SimpleNamespace(masks=())
        self.control.stop_event = threading.Event()
        self.frame = Image.new("RGB", (12, 8))
        self.monitor = (0, 0, 120, 80)

    def resolve(self, reply):
        def exchange(payload, timeout):
            stream = io.BytesIO(payload)
            request = read(stream)
            self.assertEqual(request["question"], "Apply button")
            self.assertEqual(request["semantic"]["area"], list(self.monitor))
            self.assertEqual(stream.read(), self.frame.tobytes())
            return pack(identity(request) | reply), None

        worker = Mock(returncode=0)
        worker.communicate.side_effect = exchange
        worker.poll.return_value = 0
        with patch("desktop_control.subprocess.Popen", return_value=worker):
            return self.control._locate(self.frame, "Apply button", 1, None, self.monitor)

    def test_worker_accepts_ticket_and_returns_a_point(self):
        self.assertEqual(self.resolve({"kind": "point", "points": [[.25, .75]], "engine": "AT-SPI"}),
                         (.25, .75))

    def test_lookup_reports_ambiguity(self):
        with self.assertRaisesRegex(VisionError, "Multiple matches"):
            self.resolve({"kind": "error", "error": "Multiple matches · try more words"})

    def test_window_crop_excludes_other_apps_and_remaps_pointer(self):
        frame = Image.new("RGB", (120, 80), "red")
        frame.paste("blue", (60, 0, 120, 80))

        def exchange(gen, fields, cropped, timeout):
            self.assertEqual(cropped.size, (60, 80))
            self.assertEqual(cropped.getpixel((0, 0)), (0, 0, 255))
            ticket = dict(version=1, session="a" * 32, generation=gen, revision=1, request=1)
            return ticket, io.BytesIO(pack(dict(ticket, kind="point", points=[[.5, .5]], engine=None)))

        self.control._exchange = exchange
        self.assertEqual(self.control._locate(frame, "New tab button", 1, None, self.monitor,
                                              bounds=(60, 0, 60, 80)), (.75, .5))


class DesktopTaskTests(unittest.TestCase):
    def setUp(self):
        self.control = DesktopControl.__new__(DesktopControl)
        self.control.generation = 1
        self.control.session = Mock()
        self.control.panel = Mock()
        self.control.panel.masks = ()
        self.control.panel_focused = False
        self.control.granted_devices = 3
        self.control.stop_event = Mock()
        self.control.stop_event.wait.return_value = False
        self.control.dispatching = threading.Event()
        self.control.paused = threading.Event()
        self.control.external_focus = None
        self.control.opened_window = None
        self.control.files_context = None
        self.control.files_cancel = None
        self.control.review = None
        self.enterContext(patch("application_map.snapshot", return_value=None))
        self.control._check_task = Mock()
        self.control._on_gtk = Mock(side_effect=lambda gen, callback: callback())
        self.control._post = Mock()
        self.control._remember = Mock()
        self.control._present_target = Mock()
        self.control._await_review = Mock()
        self.initial = Image.new("RGB", (128, 64), "black")
        self.new_tab = Image.new("RGB", (128, 64), "white")
        self.results = Image.new("RGB", (128, 64), "orange")
        self.model = {"models": MODELS}
        self.monitor = (0, 0, 128, 64)

    def test_gemini_uses_browser_search_after_opening_the_tab(self):
        instruction = "In another tab, look up Ada Lovelace"
        self.control._proposal = Mock(side_effect=[
            {"goal": "Search in a new tab", "constraints": ["Use a fresh tab"],
             "success": ["Results for Ada Lovelace are visible"]},
            {"status": "act", "step": {"action": "new_tab"}, "expect": "A fresh tab is active"},
            {"status": "act", "step": {"action": "search", "text": "Ada Lovelace"}, "expect": "Results are visible"},
            {"status": "done", "message": "The search results show the requested name",
             "source": "screen", "evidence": "The search results show the requested name"},
        ])
        browser = ForegroundTarget("Brave", 10, ":1.1", "/window", self.monitor)
        desktop = self.simulate_live_desktop(browser)
        self.control._browser_focused = Mock(return_value=True)
        self.control._locate = Mock(return_value=(.4, .06))

        def dispatch(gen, session, step, before, point, destination, app, focus, application):
            desktop.frame = self.new_tab if step.kind == "new_tab" else self.results
            return focus

        self.control._perform_step = Mock(side_effect=dispatch)
        order = Mock()
        order.attach_mock(self.control._locate, "locate")
        order.attach_mock(self.control._await_review, "review")
        order.attach_mock(self.control._perform_step, "dispatch")

        self.control._run_task(1, instruction, None, "review", self.model, self.monitor, ())

        self.assertEqual([entry[0] for entry in order.mock_calls],
                         ["locate", "review", "dispatch", "review", "dispatch"])
        self.assertEqual(self.control._locate.call_args.kwargs["bounds"], (0, 0, 128, 60))
        self.assertIs(self.control._perform_step.call_args_list[1].args[3], self.new_tab)
        self.assertIsNone(self.control._perform_step.call_args_list[1].args[4])
        self.assertEqual(self.control._perform_step.call_args_list[1].args[2].text, "Ada Lovelace")
        self.assertEqual(self.control._proposal.call_args_list[0],
                         call(1, "intent", self.model, instruction, context=()))
        self.assertEqual(self.control._proposal.call_args_list[2].args[4].tobytes(), self.new_tab.tobytes())
        self.assertEqual(self.control._proposal.call_args_list[3].args[4].tobytes(), self.results.tobytes())
        self.control._post.assert_called_with(1, "The search results show the requested name",
                                              "active", cursor_state="completed")

    def simulate_live_desktop(self, focus):
        desktop = SimpleNamespace(focus=focus, frame=self.initial)

        def query(expected, application="", required=False):
            if expected and expected.identity != desktop.focus.identity:
                raise FocusUnavailable("Focus changed · no more input was sent")
            if application and application != desktop.focus.application:
                raise RuntimeError(f"Focus {application} before continuing")
            return desktop.focus

        self.control._query_focus = Mock(side_effect=query)
        self.control._capture_clean_frame = Mock(side_effect=lambda *_: desktop.frame)
        return desktop

    def test_closed_previous_window_allows_a_reviewed_relaunch(self):
        previous = ForegroundTarget("VLC", 10, ":1.1", "/closed", self.monitor)
        other = ForegroundTarget("Other", 11, ":1.2", "/other", self.monitor)
        current = ForegroundTarget("VLC", 12, ":1.3", "/new", self.monitor)
        desktop = self.simulate_live_desktop(other)
        self.control.opened_window = ("VLC", previous)
        self.control._resolve_launch = Mock(return_value=SimpleNamespace(name="VLC", id="VLC"))
        self.control._focus_application = Mock(return_value=current)

        def dispatch(*args):
            desktop.focus = current
            return LaunchOutcome(args[6])

        self.control._perform_step = Mock(side_effect=dispatch)
        self.control._proposal = Mock(side_effect=[
            {"goal": "Reopen VLC", "constraints": [], "success": ["VLC is open"]},
            {"status": "act", "step": {"action": "launch", "target": "VLC"}, "expect": "VLC opens"},
            {"status": "done", "message": "VLC is open", "source": "window", "evidence": "VLC is open"},
        ])
        self.control._run_task(1, "Reopen VLC", None, "review", self.model, self.monitor, ())

        self.assertIsNone(self.control._proposal.call_args_list[1].kwargs["observation"])
        self.control._await_review.assert_called_once_with(1, "Open VLC")
        self.assertEqual(self.control.opened_window, ("VLC", current))
        self.control._post.assert_called_with(1, "VLC is open", "active", cursor_state="completed")

    def test_dynamic_document_workflow_reviews_handoff_and_reads_viewer_observation(self):
        instruction = "Open the selected invoice and tell me the total if it is visible"
        library = ForegroundTarget("Library", 10, ":1.1", "/catalog", (8, 4, 100, 56))
        reader = ForegroundTarget("Document Viewer", 11, ":1.2", "/viewer", (16, 8, 96, 48))
        desktop = self.simulate_live_desktop(library)
        mapped = {
            library.identity: ApplicationMap(library, (
                MappedControl("invoice.pdf", "list item", (16, 10, 30, 10), frozenset({"selected"}), (0,)),
            )),
            reader.identity: ApplicationMap(reader, (
                MappedControl("Page 1 of 1", "label", (20, 10, 50, 10), frozenset(), (0,)),
            )),
        }
        self.control._focus_application = Mock(side_effect=lambda gen, application, expected: expected)
        self.control._locate = Mock(return_value=(.4, .4))

        def dispatch(*_):
            desktop.focus, desktop.frame = reader, self.results
            return library

        self.control._perform_step = Mock(side_effect=dispatch)
        self.control._proposal = Mock(side_effect=[
            {"goal": "Read the invoice", "constraints": ["Report the total only if visible"],
             "success": ["The invoice is open and the visible total is reported"]},
            {"status": "act", "step": {"action": "double_click", "target": "invoice.pdf"},
             "expect": "The selected invoice opens", "opens_window": True},
            {"status": "done", "message": "The total is 42.00", "source": "screen",
             "evidence": "The document shows Total 42.00"},
        ])
        with patch("application_map.snapshot", side_effect=lambda target: mapped[target.identity]):
            self.control._run_task(1, instruction, None, "review", self.model, self.monitor, ())

        self.control._perform_step.assert_called_once()
        self.control._await_review.assert_has_calls([call(1, "Double-click “invoice.pdf”"),
                                                     call(1, "Continue this task in Document Viewer")])
        viewer_call = self.control._proposal.call_args_list[-1]
        self.assertEqual(viewer_call.args[4].size, (96, 48))
        self.assertEqual(viewer_call.kwargs["observation"]["controls"][0]["name"], "Page 1 of 1")
        self.assertEqual(self.control.opened_window, ("Document Viewer", reader))
        self.control._post.assert_called_with(1, "The total is 42.00\nThe document shows Total 42.00",
                                             "active", cursor_state="completed")

    def test_dynamic_replans_if_a_dialog_appears_during_the_provider_call(self):
        instruction = "If Bluetooth is off, turn it on"
        settings = ForegroundTarget("Settings", 10, ":1.1", "/settings", self.monitor)
        desktop = self.simulate_live_desktop(settings)
        self.control._perform_step = Mock()

        def propose(gen, kind, model, text, frame=None, **kwargs):
            if kind == "intent":
                return {"goal": "Enable Bluetooth if needed", "constraints": ["Only if off"],
                        "success": ["Bluetooth is on"]}
            if frame.tobytes() == self.initial.tobytes():
                desktop.frame = self.new_tab
                return {"status": "act", "step": {"action": "click", "target": "Bluetooth switch"},
                        "expect": "Bluetooth turns on"}
            self.assertIn("No input sent", kwargs["history"][-1]["effect"])
            return {"status": "blocked", "message": "An app dialog covers Bluetooth settings"}

        self.control._proposal = Mock(side_effect=propose)
        self.control._run_task(1, instruction, None, "auto", self.model, self.monitor, ())

        self.control._perform_step.assert_not_called()
        self.control._post.assert_called_with(1, "An app dialog covers Bluetooth settings",
                                             "error", cursor_state="failed")

    def test_unannounced_same_app_dialog_requires_review_before_observation(self):
        from intent_planner import Decision

        window = ForegroundTarget("VLC", 10, ":1.1", "/main", self.monitor)
        dialog = ForegroundTarget("VLC", 10, ":1.1", "/about", (16, 8, 96, 48), dialog=True)
        self.simulate_live_desktop(dialog)
        self.control._focus_application = Mock(return_value=dialog)
        decision = Decision("act", Step("click", target="About"), "Version appears")

        def review(_, label):
            self.assertEqual(label, "Continue this task in the VLC dialog")
            self.assertIsNone(self.control.opened_window)
            self.control._focus_application.assert_not_called()

        self.control._await_review.side_effect = review
        focus, application, _ = self.control._confirm_live_effect(1, decision, window, "VLC", "")
        self.assertEqual((focus, application), (dialog, "VLC"))
        self.control._focus_application.assert_called_once_with(1, "VLC", dialog)
        self.assertEqual(self.control.opened_window, ("VLC", dialog))

    def test_unannounced_dialog_cancellation_does_not_bind_window(self):
        from intent_planner import Decision

        window = ForegroundTarget("VLC", 10, ":1.1", "/main", self.monitor)
        dialog = ForegroundTarget("VLC", 10, ":1.1", "/about", self.monitor, dialog=True)
        self.simulate_live_desktop(dialog)
        self.control._await_review.side_effect = TaskEnded
        with self.assertRaises(TaskEnded):
            self.control._confirm_live_effect(1, Decision("act", Step("key", shortcut="enter")), window, "VLC", "")
        self.assertIsNone(self.control.opened_window)

    def test_unannounced_non_dialog_or_cross_process_focus_change_stops(self):
        from intent_planner import Decision

        window = ForegroundTarget("VLC", 10, ":1.1", "/main", self.monitor)
        desktop = self.simulate_live_desktop(window)
        decision = Decision("act", Step("click", target="About"))
        for target in (
            ForegroundTarget("VLC", 10, ":1.1", "/other", self.monitor),
            ForegroundTarget("VLC", 11, ":1.2", "/other", self.monitor, dialog=True),
        ):
            with self.subTest(target=target):
                desktop.focus = target
                with self.assertRaisesRegex(VisionError, "Focus changed"):
                    self.control._confirm_live_effect(1, decision, window, "VLC", "")
        self.control._await_review.assert_not_called()
        self.assertIsNone(self.control.opened_window)

    def test_gemini_receives_compound_launch_requests(self):
        with patch("desktop_targets.resolve_app", side_effect=ValueError("Unknown name")):
            for request in ("Launch Brave and show me the current page title", "Launch Cursor with an empty file"):
                with self.subTest(request=request):
                    self.assertIsNone(self.control._local_steps(request, parser=False))
                    self.assertIsNone(self.control._local_steps(request, parser=True))
                    self.assertIsNone(self.control._local_steps(request, strict=True))

    def test_volatile_tab_memory_suffix_does_not_trigger_false_replan(self):
        browser = ForegroundTarget("Brave Browser", 10, ":1.1", "/window", self.monitor, editable=False)
        self.simulate_live_desktop(browser)
        tab_before = MappedControl("Project Board", "page tab", (1, 1, 40, 16),
                                   frozenset({"enabled", "selected", "sensitive"}), (0,))
        tab_after = MappedControl("Project Board - Memory usage - 24.9 MB", "page tab", (1, 1, 40, 16),
                                  frozenset({"enabled", "selected", "sensitive"}), (0,))
        tab_renamed = MappedControl("Other Page - Memory usage - 24.9 MB", "page tab", (1, 1, 40, 16),
                                    frozenset({"enabled", "selected", "sensitive"}), (0,))
        with patch("application_map.snapshot", return_value=ApplicationMap(browser, (tab_before,))):
            original = self.control._live_window(1, self.monitor, browser)
        with patch("application_map.snapshot", return_value=ApplicationMap(browser, (tab_after,))):
            self.control._require_fresh_live_window(1, self.monitor, original)
        with patch("application_map.snapshot", return_value=ApplicationMap(browser, (tab_renamed,))):
            with self.assertRaises(TargetChanged):
                self.control._require_fresh_live_window(1, self.monitor, original)

    def test_type_skips_redundant_click_for_already_focused_editable_target(self):
        browser = ForegroundTarget("Brave Browser", 10, ":1.1", "/window", self.monitor, editable=True)
        self.control._query_focus = Mock(return_value=browser)
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._locate_control = Mock()
        find_entry = MappedControl("Find", "entry", (20, 20, 60, 20),
                                   frozenset({"focused", "editable", "sensitive"}), (0,))
        with patch("application_map.snapshot", return_value=ApplicationMap(browser, (find_entry,))):
            _, point, destination, action = self.control._prepare_step(
                1, Step("type", target="Find", text="crates"), self.model, self.monitor, "Brave", browser)
        self.assertIsNone(point)
        self.assertIsNone(destination)
        self.assertEqual((action.kind, action.target, action.text), ("type", "", "crates"))
        self.control._locate_control.assert_not_called()

    def test_screen_answer_survives_map_refresh_but_input_requires_a_fresh_map(self):
        window = ForegroundTarget("Cursor", 10, ":1.1", "/editor", self.monitor)
        self.simulate_live_desktop(window)
        button = MappedControl("Welcome", "button", (1, 1, 20, 20), frozenset({"enabled"}), (1,))
        with patch("application_map.snapshot", return_value=ApplicationMap(window, (button,))):
            original = self.control._live_window(1, self.monitor, window)
        self.control._require_fresh_live_window(1, self.monitor, original, screen_answer=True)
        with self.assertRaises(TargetChanged):
            self.control._require_fresh_live_window(1, self.monitor, original)
        self.control._capture_clean_frame = Mock(return_value=self.results)
        with self.assertRaises(TargetChanged):
            self.control._require_fresh_live_window(1, self.monitor, original, screen_answer=True)

    def test_unavailable_pointer_geometry_replans_to_a_keyboard_action(self):
        instruction = "Find Bluetooth in Settings"
        settings = ForegroundTarget("Settings", 10, ":1.1", "/settings", self.monitor)
        self.simulate_live_desktop(settings)
        bluetooth = MappedControl("Bluetooth", "button", (0, 0, 20, 10),
                                  frozenset({"sensitive"}), (0,), (10, 20, 20, 10), "/bluetooth")
        search = MappedControl("Search", "entry", (0, 0, 30, 10),
                               frozenset({"focused"}), (1,), (10, 5, 30, 10))
        current = ApplicationMap(settings, (bluetooth,))

        def dispatch(*args):
            nonlocal current
            self.assertEqual(args[2].shortcut, "ctrl+f")
            current = ApplicationMap(settings, (bluetooth, search))
            return settings

        self.control._perform_step = Mock(side_effect=dispatch)
        self.control._proposal = Mock(side_effect=[
            {"goal": "Find Bluetooth", "constraints": [], "success": ["Settings search is open"]},
            {"status": "act", "step": {"action": "click", "target": "Bluetooth button"},
             "expect": "Bluetooth opens"},
            {"status": "act", "step": {"action": "key", "shortcut": "ctrl+f"}, "expect": "Settings search opens"},
            {"status": "done", "source": "controls", "message": "Settings search is open",
             "evidence": "Settings search is open"},
        ])
        with (patch("application_map.snapshot", side_effect=lambda _: current),
              patch("application_control.available", return_value=False)):
            self.control._run_task(1, instruction, None, "review", self.model, self.monitor, ())

        self.control._perform_step.assert_called_once()
        self.assertIn("desktop positions are unavailable",
                      self.control._proposal.call_args_list[2].kwargs["history"][-1]["effect"])
        self.control._post.assert_called_with(1, "Settings search is open", "active", cursor_state="completed")

    def test_repeated_unavailable_target_offers_manual_handoff(self):
        settings = ForegroundTarget("Settings", 10, ":1.1", "/settings", self.monitor)
        self.simulate_live_desktop(settings)
        bluetooth = MappedControl("Bluetooth", "button", (0, 0, 20, 10),
                                  frozenset({"sensitive"}), (0,), (10, 20, 20, 10), "/bluetooth")
        decision = {"status": "act", "step": {"action": "click", "target": "Bluetooth button"},
                    "expect": "Bluetooth opens"}
        self.control._proposal = Mock(side_effect=[
            {"goal": "Check Bluetooth", "constraints": [], "success": ["Observe Bluetooth status"]},
            decision, decision,
        ])
        self.control._perform_step = Mock()
        with (patch("application_map.snapshot", return_value=ApplicationMap(settings, (bluetooth,))),
              patch("application_control.available", return_value=False)):
            self.control._run_task(1, "Check Bluetooth", None, "review", self.model, self.monitor, ())

        self.control._perform_step.assert_not_called()
        self.control._post.assert_called_with(
            1, "Open or focus “Bluetooth button” in Settings, then ask SkyDive what to check next",
            "error", cursor_state="failed")

    def test_provider_failure_does_not_send_partial_offline_browser_query(self):
        instruction = ("Open Brave, go to https://en.wikipedia.org, wait for the page to load, "
                       "search the page for Wayland using Ctrl+F, and press Enter")
        self.control._proposal = Mock(side_effect=TemporaryFailure("Gemini is temporarily unavailable"))
        self.control._perform_step = Mock()
        self.control._run_task(1, instruction, None, "auto", self.model, self.monitor, ())
        self.control._perform_step.assert_not_called()
        self.control._await_review.assert_not_called()
        self.control._post.assert_called_with(
            1, "Gemini is temporarily unavailable · offline mode could not resolve the full request",
            "error", cursor_state="failed")

    def test_launch_confirms_window_and_scopes_a_separate_followup(self):
        app = SimpleNamespace(id="org.example.Files.desktop", name="Files")
        window = SimpleNamespace(bounds=self.monitor)
        self.control._resolve_launch = Mock(side_effect=lambda step: app if step.kind == "launch" else None)
        self.control._focus_application = Mock(return_value=window)
        self.control._query_focus = Mock(return_value=window)
        self.control._locate = Mock(return_value=(.5, .5))
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._perform_step = Mock(side_effect=[LaunchOutcome(app), window])

        with patch("application_map.snapshot", return_value=None):
            self.control._run_task(1, "Open Files", [Step("launch", target=app.id)],
                                   "review", None, self.monitor, ())
            self.control._run_task(1, "Click Search", [Step("click", target="Search")],
                                   "review", None, self.monitor, ())

        self.assertEqual(self.control.opened_window, (app.id, window))
        self.control._focus_application.assert_has_calls([call(1, app.id, None), call(1, app.id, window)])
        self.assertEqual(self.control._perform_step.call_args.args[-2:], (window, app.id))

    def test_search_opens_search_control_only_when_field_is_missing(self):
        app_id = "org.example.Editor.desktop"
        window = ForegroundTarget("Sample Editor", 10, ":1.1", "/window", self.monitor)
        self.control.opened_window = (app_id, window)
        self.control._focus_application = Mock(return_value=window)
        self.control._query_focus = Mock(return_value=window)
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._perform_step = Mock(return_value=window)
        self.control._locate = Mock(side_effect=[
            VisionError("No clear match for search field"), (.8, .1), (.5, .1),
        ])
        with patch("application_map.snapshot", return_value=None):
            self.control._run_task(1, "Search for invoices", [self.control._app_search("invoices")],
                                   "auto", None, self.monitor, ())
        sent = [entry.args[2] for entry in self.control._perform_step.call_args_list]
        self.assertEqual([(step.kind, step.target) for step in sent],
                         [("click", "Search button"), ("type", "search field")])
        self.assertEqual(sent[1].text, "invoices")
        self.assertEqual(self.control._await_review.call_count, 2)

    def test_search_uses_existing_field_without_opening_search(self):
        window = ForegroundTarget("Sample Editor", 10, ":1.1", "/window", self.monitor)
        self.control.opened_window = ("org.example.Editor.desktop", window)
        self.control._focus_application = Mock(return_value=window)
        self.control._query_focus = Mock(return_value=window)
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._perform_step = Mock(return_value=window)
        mapped = Mock()
        mapped.locate.return_value = (.5, .1)
        self.control.panel.masks = ()
        with patch("application_map.snapshot", return_value=mapped):
            self.control._run_task(1, "Search for invoices", [self.control._app_search("invoices")],
                                   "review", None, self.monitor, ())
        self.control._perform_step.assert_called_once()
        self.assertEqual(self.control._perform_step.call_args.args[2].kind, "type")

    def test_invalid_window_geometry_blocks_visual_fallback(self):
        mapped = Mock(has_screen_geometry=False)
        window = SimpleNamespace(bounds=self.monitor)
        self.control._query_focus = Mock(return_value=window)
        self.control._locate = Mock()
        with patch("application_map.snapshot", return_value=mapped):
            with self.assertRaisesRegex(VisionError, "desktop positions are unavailable"):
                self.control._locate_control(self.initial, "Search button", 1, None, self.monitor,
                                             window, self.monitor, visual=True)
        self.control._locate.assert_not_called()

    def test_files_search_binds_new_window_for_folder_followup(self):
        from files_search import APP_ID

        old = ForegroundTarget("Files", 10, ":1.1", "/original", self.monitor)
        new = ForegroundTarget("Files", 10, ":1.1", "/search", self.monitor)
        self.control._focus_application = Mock(return_value=old)
        self.control._query_focus = Mock(return_value=new)
        with patch("files_search.FilesSearch") as provider:
            files = provider.return_value
            files.search_view.return_value = True
            files.results.return_value = [object()]
            focus, status = self.control._run_files_action(1, self.control._app_search("invoices"), old)
        self.assertEqual(focus, new)
        self.assertIn("Verified", status)
        self.assertEqual(self.control.opened_window, (APP_ID, new))
        self.assertEqual(self.control.files_context, (new.identity, "invoices"))
        files.launch.assert_called_once()
        self.control._await_review.assert_called_once()
        self.assertIsNone(self.control.files_cancel)

    def test_files_search_cancelled_in_review_never_calls_launch(self):
        window = ForegroundTarget("Files", 10, ":1.1", "/original", self.monitor)
        self.control._await_review.side_effect = TaskEnded
        with patch("files_search.FilesSearch") as provider:
            with self.assertRaises(TaskEnded):
                self.control._run_files_action(1, self.control._app_search("invoices"), window)
        provider.return_value.launch.assert_not_called()
        self.assertIsNone(self.control.files_cancel)

    def test_changed_first_folder_requires_new_review(self):
        from files_search import FolderOffer

        window = ForegroundTarget("Files", 10, ":1.1", "/search", self.monitor)
        self.control.files_context = (window.identity, "invoices")
        self.control._focus_application = Mock(return_value=window)
        offer = FolderOffer("invoices", "file:///tmp/invoices", "/row1")
        changed = FolderOffer("invoices updated", "file:///tmp/invoices-updated", "/row2")
        with patch("files_search.FilesSearch") as provider, patch("application_map.snapshot"):
            provider.return_value.first_folder.side_effect = [offer, changed]
            with self.assertRaisesRegex(RuntimeError, "first matching folder changed"):
                self.control._run_files_action(1, Step("open_first_folder"), window)
        provider.return_value.open_folder.assert_not_called()

    def test_followup_cannot_act_before_original_window_is_confirmed(self):
        target = SimpleNamespace(bounds=self.monitor)
        self.control.opened_window = ("org.example.Files.desktop", target)
        self.control._focus_application = Mock(side_effect=RuntimeError("Different window"))
        self.control._capture_clean_frame = Mock()
        self.control._perform_step = Mock()
        self.control._run_task(1, "Click Search", [Step("click", target="Search")],
                               "review", None, self.monitor, ())
        self.control._capture_clean_frame.assert_not_called()
        self.control._perform_step.assert_not_called()

    def test_cancel_in_review_never_dispatches(self):
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._locate = Mock(return_value=(.5, .5))
        self.control._await_review.side_effect = TaskEnded
        self.control._perform_step = Mock()
        self.control._run_task(1, "Click Apply", [Step("click", target="Apply")],
                               "review", None, self.monitor, ())
        self.control._perform_step.assert_not_called()
        self.control.session.release_all.assert_called_once()

    def test_a_moved_target_gets_fresh_approval_even_in_auto(self):
        self.control._capture_clean_frame = Mock(side_effect=[self.initial, self.new_tab, self.results])
        self.control._locate = Mock(side_effect=[(.5, .5), (.7, .6)])
        self.control._perform_step = Mock(side_effect=[TargetChanged(), None])
        self.control._run_task(1, "Click Apply", [Step("click", target="Apply")],
                               "auto", None, self.monitor, ())
        self.control._await_review.assert_called_once_with(1, "Click “Apply”")
        self.assertEqual(self.control._perform_step.call_args.args[4], (.7, .6))

    def test_screen_change_blocks_dispatch_at_original_coordinates(self):
        self.control._capture_clean_frame = Mock(return_value=self.new_tab)
        with self.assertRaises(TargetChanged):
            self.control._perform_step(1, self.control.session, Step("click", target="Apply"),
                                       self.initial, (.5, .5), None, None, None, "")
        self.control.session.eis.click.assert_not_called()

    def test_domain_search_enters_browser_search_mode(self):
        focus = SimpleNamespace(editable=True)
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._query_focus = Mock(return_value=focus)
        self.control._browser_focused = Mock(return_value=True)
        self.control._show_cursor = Mock()
        self.control._pulse = Mock()
        self.control.session.pointer_scope.return_value = {}
        self.control._perform_step(1, self.control.session, Step("search", text="example.net"),
                                   self.initial, (.5, .5), None, None, None, "")
        self.assertEqual([entry[0] for entry in self.control.session.eis.mock_calls],
                         ["click", "shortcut", "type_text", "shortcut"])
        self.control.session.eis.shortcut.assert_has_calls([call("ctrl+k"), call("enter")])
        self.assertEqual(self.control.session.eis.type_text.call_args.args, ("example.net",))

    def test_wrong_window_stops_named_click_before_dispatch(self):
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._query_focus = Mock(side_effect=RuntimeError("Focus Brave before continuing"))
        with self.assertRaisesRegex(RuntimeError, "Focus Brave"):
            self.control._perform_step(1, self.control.session, Step("new_tab", target="New tab button"),
                                       self.initial, (.5, .5), None, None, object(), "Brave")
        self.control.session.eis.click.assert_not_called()

    def test_named_click_rejects_point_outside_window(self):
        browser = SimpleNamespace(bounds=(64, 0, 64, 64))
        self.control.session.monitor = self.monitor
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._query_focus = Mock(return_value=browser)
        self.control._browser_focused = Mock(return_value=True)
        with self.assertRaisesRegex(TargetChanged, "outside"):
            self.control._perform_step(1, self.control.session, Step("new_tab", target="New tab button"),
                                       self.initial, (.25, .5), None, None, browser, "Brave")
        self.control.session.eis.click.assert_not_called()

    def test_new_tab_cannot_click_a_plus_inside_the_web_page(self):
        browser = SimpleNamespace(bounds=self.monitor)
        self.control.session.monitor = self.monitor
        self.control._capture_clean_frame = Mock(return_value=self.initial)
        self.control._query_focus = Mock(return_value=browser)
        self.control._browser_focused = Mock(return_value=True)
        with self.assertRaises(TargetChanged):
            self.control._perform_step(1, self.control.session, Step("new_tab", target="New tab button"),
                                       self.initial, (.5, .98), None, None, browser, "Brave")
        self.control.session.eis.click.assert_not_called()
