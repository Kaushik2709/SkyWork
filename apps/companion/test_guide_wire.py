import io
from pathlib import Path
import struct
import subprocess
import sys
import unittest

from guide_wire import LIMIT, pack, read, response

TICKET = dict(version=1, session="a"*32, generation=2, revision=3, request=4)
WORKER = Path(__file__).resolve().parents[2] / "native/linux/worker.py"


class WireTests(unittest.TestCase):
    def test_single_guide_only(self):
        valid = dict(TICKET, kind="point", points=[[.5, .7]], engine=None)
        result = response(io.BytesIO(pack(valid)), TICKET, (None,))
        self.assertEqual(result, {"x": .5, "y": .7, "engine": None})
        for change in [dict(session="b"*32), dict(revision=2), dict(request=1),
                       dict(generation=1), dict(version=True), dict(kind="click"),
                       dict(engine="unexpected"), dict(approved=True),
                       dict(points=[[True, 0]]), dict(points=[[0, 1]]), dict(points=[])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                response(io.BytesIO(pack(valid | change)), TICKET, (None,))

    def test_explanation_is_separate_from_pointer_reply(self):
        ticket = dict(version=1, session="a"*32, generation=1, revision=1, request=1)
        reply = dict(ticket, kind="answer", engine="gemini", answer="Opens preferences.")
        wire = pack(reply)
        self.assertEqual(response(io.BytesIO(wire), ticket, ("gemini",), explain=True)["answer"],
                         "Opens preferences.")
        for explain, changed in [(False, reply), (True, dict(reply, points=[[.5, .5]])),
                                 (True, dict(reply, answer="bad\x00text")),
                                 (True, dict(reply, revision=2))]:
            with self.assertRaises(ValueError):
                response(io.BytesIO(pack(changed)), ticket, ("gemini",), explain=explain)

    def test_bad_frames(self):
        for data in [b"", struct.pack(">I", LIMIT+1), pack(TICKET)[:-1],
                     struct.pack(">I", 13)+b'{"x":1,"x":2}']:
            with self.assertRaises(ValueError):
                read(io.BytesIO(data))

    def test_disconnected_worker(self):
        for data in [b"", pack(TICKET)[:-3], struct.pack(">I", LIMIT+1)]:
            result = subprocess.run([sys.executable, str(WORKER)], input=data,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
        # A valid envelope with incomplete pixels must fail before any provider call.
        header = pack(dict(TICKET, kind="locate", size=[50, 50], model=None, question="Bold"))
        result = subprocess.run([sys.executable, str(WORKER)], input=header+b"x",
                                capture_output=True, timeout=5, check=True)
        self.assertIn("error", response(io.BytesIO(result.stdout), TICKET, (None,)))


    def test_native_coordinator_round_trip(self):
        from coordinator import BINARY, Coordinator
        from guide import Point
        from vision import VisionError
        if not BINARY.exists():
            self.skipTest("Build guide-coordinator in release mode for cross-language coverage")
        coordinator = Coordinator()
        try:
            point = Point(.5, .25)
            coordinator.begin(TICKET, (800, 600)).result(3)
            pid = coordinator.process.pid
            self.assertEqual(coordinator.confirm(TICKET, point).result(3),
                             Point(400.5/800, 150.5/600))
            with self.assertRaises(VisionError):
                coordinator.confirm(TICKET, point).result(3)
            second = dict(TICKET, request=5, revision=4)
            coordinator.begin(second, (800, 600)).result(3)
            self.assertEqual(coordinator.process.pid, pid)
            coordinator.cancel(TICKET)
            with self.assertRaisesRegex(VisionError, "Stale"):
                coordinator.confirm(TICKET, point).result(3)
            self.assertEqual(coordinator.confirm(second, point).result(3),
                             Point(400.5/800, 150.5/600))
            third = dict(second, request=6)
            coordinator.begin(third, (800, 600)).result(3)
            coordinator.process.kill()
            coordinator.process.wait()
            with self.assertRaisesRegex(VisionError, "disconnected"):
                coordinator.confirm(third, point).result(3)
            with self.assertRaisesRegex(VisionError, "Stale"):
                coordinator.begin(third, (800,600)).result(3)
            fourth = dict(third, request=7)
            coordinator.begin(fourth, (800, 600)).result(3)
            self.assertNotEqual(coordinator.process.pid, pid)
            self.assertEqual(coordinator.confirm(fourth, point).result(3),
                             Point(400.5/800, 150.5/600))
        finally:
            coordinator.close()
            coordinator.thread.join(4)
        self.assertFalse(coordinator.thread.is_alive())

    def test_native_coordinator_repeat_and_cancel(self):
        from coordinator import BINARY, Coordinator
        from guide import Point
        from vision import VisionError
        import time
        if not BINARY.exists():
            self.skipTest("Build guide-coordinator in release mode for cross-language coverage")
        coordinator = Coordinator()
        point = Point(.3, .6)
        try:
            initial = dict(TICKET, revision=1, request=1)
            coordinator.begin(initial, (800,600)).result(3)
            pid = coordinator.process.pid
            for revision in range(2,1002):
                ticket = dict(TICKET, revision=revision, request=revision)
                coordinator.begin(ticket, (800,600)).result(3)
                coordinator.cancel(ticket)
                with self.assertRaises(VisionError):
                    coordinator.confirm(ticket, point).result(3)
            self.assertEqual(coordinator.process.pid,pid)
            start = time.monotonic()
            coordinator.close()
            self.assertLess(time.monotonic()-start,.2)
            with self.assertRaises(VisionError):
                coordinator.begin(dict(TICKET,request=1002), (800,600)).result(3)
        finally:
            coordinator.close()
            coordinator.thread.join(4)
        self.assertFalse(coordinator.thread.is_alive())
