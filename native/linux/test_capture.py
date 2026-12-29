"""Offline capture regressions using real GstSamples and synthetic RGB."""
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from screencast import BUS, GLib, Gst, ScreenCast, read_frame, sample_time, stream_target
from platform_contract import valid_size, window_scope_size

Gst.init(None)


def sample(width=3, height=2, data=bytes(range(21)), pts=0):
    caps = Gst.Caps.from_string(
        f"video/x-raw,format=RGB,width={width},height={height},framerate=5/1")
    buffer = Gst.Buffer.new_wrapped(data)
    buffer.pts = pts
    segment = Gst.Segment.new()
    segment.init(Gst.Format.TIME)
    return Gst.Sample.new(buffer, caps, segment, None)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.frames = []
        self.errors = []
        self.capture = ScreenCast(lambda frame, _: self.frames.append(frame), self.errors.append)
        self.addCleanup(self.capture.close)

    def test_close_releases_callback_owner(self):
        import weakref
        class Owner:
            def frame(self, *args):
                pass
        owner = Owner()
        ref = weakref.ref(owner)
        capture = ScreenCast(owner.frame, owner.frame, owner.frame)
        del owner
        self.assertIsNotNone(ref())
        capture.close()
        self.assertIsNone(ref())
        self.assertFalse(capture.poll())

    def test_proportional_window_geometry(self):
        self.assertEqual(window_scope_size({"source_type": 2, "size": [640, 420]},
                                           (1280,840), (1280,840)), (640,420))
        self.assertIsNone(window_scope_size({"source_type": 2, "size": [640, 420]},
                                           (1920,1080), (1920,1080)))
        self.assertIsNone(window_scope_size({"source_type": 1}, (640,420), (640,420)))

    def test_window_pairing_rejects_monitor_before_pipewire(self):
        self.capture.window_only = True
        self.capture.started({"streams": [(37, {"source_type": 1})]})
        self.assertTrue(self.capture.closed)
        self.assertEqual(self.errors, ["Expected a window share"])

    def test_stream_identity(self):
        self.assertEqual(stream_target(37, {}), "path=37")
        self.assertEqual(stream_target(37, {"pipewire-serial": 2**40}), "target-object=1099511627776")
        for invalid in (True, 0, -1, 2**64, "42 ! fakesink"):
            with self.assertRaises(ValueError):
                stream_target(37, {"pipewire-serial": invalid})
            with self.assertRaises(ValueError):
                stream_target(invalid, {})

    def test_stride_and_truncation(self):
        frame, _ = read_frame(sample())
        self.assertEqual(frame.getpixel((0, 1)), (12, 13, 14))
        self.assertEqual(frame.getpixel((2, 1)), (18, 19, 20))
        with self.assertRaises(ValueError):
            read_frame(sample(data=bytes(20)))

    def test_native_and_bounded_resolution(self):
        for size in [(3840, 2160), (1440, 2560), (4096, 2160)]:
            w, h = size
            frame, original = read_frame(sample(w, h, bytes(w*h*3)))
            self.assertEqual(original, size)
            self.assertTrue(valid_size(*frame.size))
            if valid_size(*size):
                self.assertEqual(frame.size, size)
            else:
                self.assertLess(frame.width, w)
            self.assertAlmostEqual(frame.width/frame.height, w/h, places=2)

    def test_mask_before_downsampling(self):
        w, h = 5000, 4
        raw = ((bytes([255, 0, 0]) * (w//2)) + bytes(3*w//2)) * h
        frame, _ = read_frame(sample(w, h, raw), [(0, 0, .5, 1)])
        self.assertIsNone(frame.getbbox())

    def test_stream_clock(self):
        self.assertEqual(sample_time(sample(pts=Gst.SECOND), 2*Gst.SECOND, 5), 4)
        for pts in (Gst.CLOCK_TIME_NONE, 4*Gst.SECOND):
            self.assertIsNone(sample_time(sample(pts=pts), 2*Gst.SECOND, 5))

    def test_inflight_frame_and_late_error(self):
        stream = self.capture
        stream.invalidate()
        now = time.monotonic()
        stream.deliver(None, now, stream.epoch-1)
        stream.deliver("old", now-2, stream.epoch)
        stream.deliver("fresh", now, stream.epoch)
        stream.close()
        stream.close()
        stream.deliver("closed", now, stream.epoch)
        self.assertEqual(self.frames, ["fresh"])
        self.assertFalse(self.errors)

    def test_portal_owner_replacement(self):
        for old, new in [("", ":1.21"), (":1.21", ":1.24"), (":1.24", "")]:
            self.capture.owner_changed(None, None, None, None, None,
                                       GLib.Variant("(sss)", (BUS, old, new)))
        self.assertEqual(self.errors, ["Desktop portal restarted · share again"])

    def test_queued_before_hide_and_resize(self):
        stream = self.capture
        stream.pipeline = Mock()
        stream.pipeline.get_bus.return_value.pop_filtered.return_value = None
        stream.pipeline.get_current_running_time.return_value = Gst.SECOND
        stream.sink = Mock()
        stream.last_frame = time.monotonic()
        stream.invalidate()
        stream.sink.try_pull_sample.return_value = sample(pts=Gst.SECOND//2)
        self.assertTrue(stream.poll())
        self.assertFalse(stream.decoding)
        stream.sink.try_pull_sample.return_value = sample(width=4)
        self.assertFalse(stream.poll())
        self.assertTrue(stream.closed)
        self.assertEqual(self.errors, ["Source resized · share again"])

    def test_repeated_and_reordered_samples(self):
        stream = self.capture
        stream.pipeline = Mock()
        stream.pipeline.get_bus.return_value.pop_filtered.return_value = None
        stream.pipeline.get_current_running_time.return_value = Gst.SECOND
        stream.sink = Mock()
        stream.last_frame = time.monotonic()
        stream.last_pts = Gst.SECOND
        for pts in (Gst.SECOND, Gst.SECOND - 1):
            stream.sink.try_pull_sample.return_value = sample(pts=pts)
            self.assertTrue(stream.poll())
            self.assertFalse(stream.decoding)

    def test_stall_and_end_of_stream(self):
        for stalled in (True, False):
            stream = ScreenCast(self.fail, self.errors.append)
            stream.pipeline = Mock()
            stream.pipeline.get_bus.return_value.pop_filtered.return_value = None if stalled else object()
            stream.last_frame = time.monotonic() - (7 if stalled else 0)
            self.assertFalse(stream.poll())
            self.assertTrue(stream.closed)
            stream.close()
        self.assertEqual(self.errors, ["Screen stream interrupted"] * 2)


if __name__ == "__main__":
    unittest.main()
