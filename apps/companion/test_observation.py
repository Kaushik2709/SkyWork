import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from nvidia_vision import DEFAULTS, NvidiaLocator
from guide import Point
from locate_worker import run
from observation import Observation, Update, changed_region
from quota import Usage
from vision import VisionError


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGB", (960, 540), "white")
        self.frame.paste("black", (450, 260, 510, 280))
        self.watch = Observation()
        self.watch.remember(self.frame, Point(.5, .5))

    def test_unchanged_noise_and_unrelated_changes(self):
        self.assertEqual(self.watch.observe(self.frame, 0), Update.QUIET)
        other = self.frame.copy()
        other.putpixel((480, 270), (255, 255, 255))
        self.assertEqual(self.watch.observe(other, .3), Update.QUIET)
        other.paste("red", (15, 15, 60, 60))
        self.assertEqual(changed_region(self.frame, other), (15, 15, 481, 271))
        self.assertEqual(self.watch.observe(other, .6), Update.REFRESH)
        self.assertEqual(self.watch.observe(other, 1), Update.QUIET)

    def test_scroll_coalesces_and_rechecks_once(self):
        for index in range(10):
            moved = Image.new("RGB", self.frame.size, "white")
            moved.paste("black", (450, 270+index*10, 510, 290+index*10))
            self.assertEqual(self.watch.observe(moved, index*.15),
                             Update.QUIET if index else Update.LOST)
        self.assertIsNone(self.watch.point)
        self.assertEqual(self.watch.observe(moved, 1.7), Update.SEARCH)
        self.assertEqual(self.watch.observe(moved, 3), Update.QUIET)

    def test_scene_switch_even_with_identical_target(self):
        frame = self.frame.copy()
        frame.paste("black", (0, 0, 960, 200))
        self.assertEqual(self.watch.observe(frame, 1), Update.LOST)

    def test_two_hours_virtual_time_bounded_sampling(self):
        frame = self.frame.resize((64, 48))
        watch = Observation()
        watch.remember(frame)
        searches = 0
        for tick in range(48000):
            now = tick * .15
            if tick % 400 == 0:
                frame.paste("black" if tick % 800 == 0 else "white", (0, 0, 12, 12))
            if now >= watch.next_sample and watch.observe(frame, now) == Update.SEARCH:
                searches += 1
                watch.remember(frame)
        self.assertEqual(searches, 120)

    def test_automatic_local_hit_precedes_cloud(self):
        ticket = dict(version=1, session="a"*32, generation=1, revision=1, request=1)
        message = dict(ticket, kind="locate", size=self.frame.size, question="Orion",
                       model={"models": list(DEFAULTS), "automatic": True})
        key = Mock(side_effect=AssertionError("Unexpected key access"))
        with patch("locate_worker.locate_local", return_value=Point(.5, .5)):
            result = run(message, io.BytesIO(self.frame.tobytes()), key)
        self.assertEqual(result["engine"], "OCR")
        key.assert_not_called()

    @patch("quota.time.time")
    @patch("nvidia_vision.request")
    def test_rate_limit_survives_worker_change(self, send, now):
        send.return_value = (200, b'{"choices":[{"finish_reason":"stop","message":{"content":"{\\"found\\":false}"}}]}')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            def lookup(index):
                locator = NvidiaLocator(DEFAULTS, lambda: "synthetic", Usage(path, automatic=True))
                locator.locate(self.frame, "Find a gear icon")
            for index, stamp in enumerate((1000.5, 1010)):
                now.return_value = stamp
                with self.assertRaisesRegex(VisionError, "No clear match"):
                    lookup(index)
            self.assertEqual(send.call_count, 2)
            now.return_value = 1060.4
            with self.assertRaisesRegex(VisionError, "Follow limit"):
                lookup(2)
            self.assertEqual(send.call_count, 2)
            now.return_value = 1060.5
            with self.assertRaisesRegex(VisionError, "No clear match"):
                lookup(2)
            self.assertEqual(send.call_count, 3)
