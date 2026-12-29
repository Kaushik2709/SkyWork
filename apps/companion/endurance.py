"""Exercise the release coordinator with synthetic traffic and forced restarts."""
import argparse
import secrets
import time

from coordinator import Coordinator
from guide import Point
from vision import VisionError


def run(seconds):
    core = Coordinator()
    if not core.available:
        raise SystemExit("Build guide-coordinator in release mode first")
    session = secrets.token_hex(16)
    start = time.monotonic()
    cycles = restarts = 0
    report_at = start + 60
    point = Point(.5, .25)
    try:
        while time.monotonic() - start < seconds:
            cycles += 1
            ticket = dict(session=session, generation=1, revision=cycles, request=cycles)
            size = [(800, 600), (2160, 3840), (3840, 2160)][cycles % 3]
            core.begin(ticket, size).result(4)
            crash = cycles % 1000 == 0
            cancel = cycles % 3 == 0
            if crash:
                core.process.kill()
                core.process.wait(3)
                restarts += 1
            elif cancel:
                core.cancel(ticket)
            try:
                result = core.confirm(ticket, point).result(4)
            except VisionError as error:
                expected = "disconnected" if crash else "Stale" if cancel else None
                if not expected or expected not in str(error):
                    raise
            else:
                if crash or cancel or abs(result.x-.5)*size[0] > 1 or abs(result.y-.25)*size[1] > 1:
                    raise RuntimeError("Incorrect guide decision")
            now = time.monotonic()
            if now >= report_at:
                print(f"Running {now-start:.0f}s, {cycles} cycles, {restarts} forced exits", flush=True)
                report_at = now + 60
            time.sleep(.01)
    finally:
        core.close()
        core.thread.join(4)
    if core.thread.is_alive():
        raise RuntimeError("Coordinator failed to stop")
    print(f"{cycles} cycles, {restarts} forced exits, {time.monotonic()-start:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("Duration must be positive")
    run(args.seconds)
