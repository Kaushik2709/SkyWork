"""Measure Phase 5 policy against real GTK widgets with modeled input events."""
from collections import defaultdict
from statistics import quantiles
from time import monotonic, sleep

from mouse_fixture import EXAMPLES, FixtureAdapter, GLib, TargetWindow
from mouse_control import Broker, Event, Status

TRIALS = 100


def percentile(samples):
    return quantiles(samples, n=100, method="inclusive")[94]


def exercise(target, canary):
    adapter = FixtureAdapter(target)
    broker = Broker(adapter)
    context = GLib.MainContext.default()
    times = defaultdict(list)
    event_totals = defaultdict(int)
    adjustment = target.list.get_vadjustment()
    sleep(.1)
    while context.pending():
        context.iteration(False)
    assert target.layout() and canary.layout()
    assert adjustment.get_upper() > adjustment.get_page_size()

    for _ in range(TRIALS):
        for command, expected in zip(EXAMPLES, (1, 3, 5, 2)):
            target.tooltip.set_text(" ")
            target.tabs.set_current_page(0)
            target.word.select_region(0, 0)
            adjustment.set_value(adjustment.get_lower())
            assert broker.enable(adapter.scope)
            proposal = broker.propose(command)
            assert proposal and broker.approve(proposal)
            assert not broker.approve(proposal)
            deadline = monotonic() + 1
            receipt = None
            while receipt is None and monotonic() < deadline:
                receipt = broker.step()
                if broker.execution and broker.execution.next_at > monotonic():
                    sleep(max(0, broker.execution.next_at - monotonic()))
            assert receipt and receipt.status is Status.VERIFIED, receipt
            assert receipt.attempts == receipt.delivered == expected
            assert not adapter.held and not canary.events
            times[command].append(receipt.elapsed_ms)
            event_totals[command] += receipt.delivered
        while context.pending():
            context.iteration(False)

    stops = []
    already_delivered = 0
    for trial in range(TRIALS):
        assert broker.enable(adapter.scope)
        proposal = broker.propose(EXAMPLES[2])
        assert proposal and broker.approve(proposal)
        expected_events = trial % 4
        for _ in range(expected_events):
            assert broker.step() is None
        started = monotonic()
        receipt = broker.disarm("Acceptance Stop")
        stops.append((monotonic() - started) * 1000)
        expected_status = Status.UNKNOWN if expected_events else Status.CANCELLED
        assert receipt.status is expected_status and receipt.delivered == expected_events
        already_delivered += receipt.delivered
        before = target.events.copy()
        assert broker.step() is None and not broker.approve(proposal)
        assert not adapter.held and not canary.events and target.events == before

    cleanups = target.events["cleanup"]
    assert cleanups == TRIALS // 4
    assert sum(target.events[event] for event in Event) == sum(event_totals.values()) + already_delivered
    for command, samples in times.items():
        print(f"{command}: {len(samples)}/{TRIALS} verified, "
              f"{event_totals[command]} modeled events, p95 {percentile(samples):.2f} ms")
    print(f"{TRIALS} fixture Stop trials, p95 {percentile(stops):.3f} ms, "
          f"{already_delivered} events before disarm, {cleanups} owned-button cleanups")
    print("Zero canary events, duplicate executions, dispatches after Stop, or held buttons.")
    assert percentile(stops) < 100


if __name__ == "__main__":
    target, canary = TargetWindow("Mouse Control Test"), TargetWindow("Mouse Control Test")
    target.show_all()
    canary.show_all()
    try:
        exercise(target, canary)
    finally:
        target.destroy()
        canary.destroy()
