import threading
import unittest
from dataclasses import replace
from time import perf_counter

from mouse_control import Broker, Event, Observation, Scope, Status, Target

HOVER = "Hover over the info icon"
CLICK = "Click the Appearance tab"
DOUBLE = "Double-click the word Example"
SCROLL = "Scroll up a little in this list"


class FakeFixture:
    def __init__(self):
        self.now = 1
        self.scope = Scope("app", "window")
        self.state = Observation(self.scope, 1, 0, self.now, Target.INFO, True)
        self.events = []
        self.attempts = 0
        self.held = False
        self.fault = ""
        self.double_click_delay = .05
        self.double_click_limit = .25
        self.verify = True

    def observe(self, target, action):
        if self.fault == "observe":
            raise OSError
        self.state = replace(self.state, target=target, frame=self.state.frame + 1)
        return self.state

    def deliver(self, state, event, action):
        self.attempts += 1
        if self.fault == "reject":
            return False
        self.events.append(event)
        if event is Event.DOWN:
            self.held = True
        if event is Event.UP:
            self.held = False
        if self.fault == "lost reply":
            raise OSError
        if self.verify:
            self.state = replace(self.state, reached=True)
        return True

    def release_owned(self):
        if self.held:
            self.events.append("cleanup")
            self.held = False

    def advance(self, seconds):
        self.now += seconds
        self.state = replace(self.state, captured=self.now)


class MousePolicy(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeFixture()
        self.broker = Broker(self.adapter, lambda: self.adapter.now)
        self.assertTrue(self.broker.enable(self.adapter.scope))

    def approve(self, command):
        proposal = self.broker.propose(command)
        self.assertIsNotNone(proposal)
        self.assertTrue(self.broker.approve(proposal))
        return proposal

    def complete(self):
        for _ in range(10):
            result = self.broker.step()
            if result:
                return result
            self.adapter.advance(.02)
        self.fail("Expected a receipt")

    def test_actions_and_duplicate_delivery(self):
        for command, count in ((HOVER, 1), (CLICK, 3), (DOUBLE, 5), (SCROLL, 2)):
            with self.subTest(command=command):
                self.setUp()
                proposal = self.approve(command)
                self.assertFalse(self.broker.approve(proposal))
                result = self.complete()
                self.assertIs(result.status, Status.VERIFIED)
                self.assertEqual((result.attempts, result.delivered), (count, count))
                self.assertFalse(self.broker.approve(proposal))
                self.assertIsNone(self.broker.step())
                self.assertFalse(self.adapter.held)

    def test_known_state_and_scroll_edge(self):
        self.adapter.state = replace(self.adapter.state, reached=True)
        self.approve(CLICK)
        self.assertIs(self.complete().status, Status.VERIFIED)
        self.adapter.state = replace(self.adapter.state, at_limit=True)
        self.approve(SCROLL)
        self.assertIs(self.complete().status, Status.LIMIT)
        self.assertEqual(self.adapter.attempts, 0)

    def test_approval_replacement_alteration_dismissal_expiry_and_malformed(self):
        first = self.broker.propose(HOVER)
        second = self.broker.propose(CLICK)
        self.assertFalse(self.broker.approve(first))
        self.assertFalse(self.broker.approve(replace(second, action=first.action)))
        self.broker.dismiss()
        self.assertFalse(self.broker.approve(second))
        for text in (None, "click launcher", CLICK + " and type", SCROLL + " 1000", "hover" * 200):
            self.assertIsNone(self.broker.propose(text))
        proposal = self.broker.propose(HOVER)
        self.adapter.advance(10)
        self.assertFalse(self.broker.approve(proposal))
        self.adapter.advance(50)
        self.assertIsNone(self.broker.propose(HOVER))
        self.assertEqual(self.adapter.attempts, 0)

    def test_fresh_scope_and_geometry_required(self):
        for changes in ({"geometry": 2}, {"scope": Scope("another", "window")},
                        {"scope": Scope("app", "another")}, {"ready": False},
                        {"captured": 0}, {"captured": 2}):
            with self.subTest(changes=changes):
                self.setUp()
                self.approve(HOVER)
                self.adapter.state = replace(self.adapter.state, **changes)
                self.assertIs(self.complete().status, Status.BLOCKED)
                self.assertIsNone(self.broker.grant)
                self.assertEqual(self.adapter.attempts, 0)

    def test_partial_click_disarm_and_owned_release(self):
        self.approve(DOUBLE)
        self.broker.step()
        self.broker.step()
        self.assertTrue(self.adapter.held)
        receipt = self.broker.disarm("Takeover")
        self.assertIs(receipt.status, Status.UNKNOWN)
        self.assertEqual(self.adapter.events, [Event.MOVE, Event.DOWN, "cleanup"])
        self.assertFalse(self.adapter.held)
        self.assertIsNone(self.broker.disarm())
        self.assertIsNone(self.broker.step())
        self.assertIsNone(self.broker.propose(CLICK))

    def test_expired_interclick_interval(self):
        self.approve(DOUBLE)
        for _ in range(3):
            self.broker.step()
        self.adapter.advance(.3)
        result = self.complete()
        self.assertIs(result.status, Status.UNKNOWN)
        self.assertEqual(self.adapter.events, [Event.MOVE, Event.DOWN, Event.UP])

    def test_adapter_failure_and_unverified_effect(self):
        for fault, status, count in (("observe", Status.FAILED, 0),
                                     ("reject", Status.BLOCKED, 1),
                                     ("lost reply", Status.UNKNOWN, 1),
                                     ("", Status.UNKNOWN, 1)):
            with self.subTest(fault=fault):
                self.setUp()
                self.approve(HOVER)
                self.adapter.verify = False
                self.adapter.fault = fault
                result = self.complete()
                self.assertIs(result.status, status)
                self.assertEqual(result.attempts, count)
                self.assertIsNone(self.broker.step())
                self.assertIsNone(self.broker.grant)

    def test_1000_stop_dispatch_races(self):
        timings = []
        for trial in range(1000):
            self.setUp()
            self.approve(DOUBLE)
            for _ in range(trial % 3):
                self.broker.step()
            gate = threading.Barrier(2, timeout=2)

            def dispatch():
                gate.wait()
                self.broker.step()

            runner = threading.Thread(target=dispatch)
            runner.start()
            gate.wait()
            started = perf_counter()
            self.broker.disarm()
            timings.append((perf_counter() - started) * 1000)
            attempts = self.adapter.attempts
            runner.join(timeout=2)
            self.assertFalse(runner.is_alive())
            self.assertEqual(self.adapter.attempts, attempts)
            self.assertFalse(self.adapter.held)
            self.assertIsNone(self.broker.step())
        p95 = sorted(timings)[949]
        print(f"1,000 simulated dispatch/Stop races, disarm p95 {p95:.3f} ms")
        self.assertLess(p95, 100)
