import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"apps/companion"))
from voice import RATE, Turn
from voice_io import (BLOCK, CLEAN_BLOCKS, DEFAULT_UNLOAD, UNLOAD_OPTIONS,
                      Listener, Narrator, devices, decoder, installed)
from voice_worker import Whisper, normalize
import array
import struct


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.report = Mock()
        self.review = Mock()
        self.listener = Listener(self.report, self.review)
        self.addCleanup(self.listener.shutdown)

    def test_filter_monitors_and_mute(self):
        rows = [dict(name="a.monitor", description="a"), dict(name="b", description="b", mute=True),
                dict(name="c", description="c", properties={"device.class": "monitor"}),
                dict(name="d", description="Headset")]
        with patch("subprocess.check_output", return_value=json.dumps(rows)):
            self.assertEqual(devices(), [("d", "Headset")])

    def test_denied(self):
        with patch("voice_io.installed", return_value=True), patch("voice_io.pipeline_for",
                                                                  side_effect=RuntimeError):
            self.listener.start("fixture")
        self.assertFalse(self.listener.turn)
        self.assertIn("denied", self.report.call_args.args[0])

    def test_retired_decoder(self):
        old = self.listener.turn = Turn()
        old.append(bytes(RATE))
        old.release()
        self.listener.cancel()
        current = self.listener.turn = Turn()
        self.listener.complete(old, "center")
        self.assertIs(self.listener.turn, current)
        self.review.assert_not_called()

    def test_timeout(self):
        process = Mock()
        process.poll.return_value = None
        process.communicate.side_effect = [subprocess.TimeoutExpired("worker", 15), (b"", None)]
        turn = self.listener.turn = Turn()
        with patch("voice_io.GLib.idle_add", side_effect=lambda f, *a: f(*a)):
            self.listener.decode(turn, process, b"")
        process.kill.assert_called_once()
        self.assertFalse(self.listener.turn)
        self.review.assert_not_called()

    def test_stall(self):
        self.listener.turn = Turn()
        self.listener.last = time.monotonic()-2
        self.assertFalse(self.listener.poll())
        self.assertFalse(self.listener.turn)

    def test_silence(self):
        if not installed():
            self.skipTest("Optional Whisper voice data missing")
        process = decoder()
        try:
            output, _ = process.communicate(bytes(RATE*2), timeout=15)
            self.assertEqual(process.returncode, 0)
            self.assertEqual(output, b"")
        finally:
            process.kill()
            process.wait()

    def test_short_phrase_retry(self):
        pcm = array.array("h", [1000, -1000] * (RATE // 2)).tobytes()
        for audio, first, second, expected, calls in [
                (pcm, ("uncertain", .15), ("to quote", .4), "to quote", 2),
                (pcm, ("uncertain", .15), ("guess", .21), "uncertain", 2),
                (pcm, ("to code", .5), None, "to code", 1),
                (pcm, ("", .01), None, "", 1),
                (pcm * 3, ("long command", .1), None, "long command", 1)]:
            engine = Whisper()
            with patch.object(engine, "load", return_value=(Mock(), Mock())), \
                    patch.object(engine, "_decode", side_effect=[first, second]) as decode:
                self.assertEqual(engine.transcribe(audio), expected)
                self.assertEqual(decode.call_count, calls)

    def test_normalize_unit_range(self):
        self.assertIsNone(normalize(bytes(RATE)))
        dc = array.array("h", [1200] * 1000).tobytes()
        self.assertIsNone(normalize(dc))
        wave = array.array("h", [1000, -1000] * 500).tobytes()
        values = normalize(wave)
        self.assertAlmostEqual(max(values), 0.9, places=5)
        self.assertAlmostEqual(min(values), -0.9, places=5)
        self.assertTrue(all(-1.0 <= value <= 1.0 for value in values))

    def test_cold_codec_gate(self):
        self.listener.turn = Turn()
        clipped = array.array("h", [32767] * (BLOCK // 2)).tobytes()
        clean = array.array("h", [850, -850] * (BLOCK // 4)).tobytes()
        self.listener.accept(clipped)
        self.assertTrue(self.listener.cold)
        self.assertFalse(self.listener.recording)
        for _ in range(CLEAN_BLOCKS - 1):
            self.listener.accept(clean)
            self.assertFalse(self.listener.recording)
        self.listener.accept(clean)
        self.assertTrue(self.listener.recording)
        self.assertEqual(self.listener.turn.audio, clean * CLEAN_BLOCKS)
        self.listener.accept(clean)
        self.assertEqual(self.listener.turn.audio, clean * (CLEAN_BLOCKS + 1))

    def test_startup_noise_resets_pending_audio(self):
        self.listener.turn = Turn()
        bad = array.array("h", [32767] * (BLOCK // 2)).tobytes()
        first = array.array("h", [100] * (BLOCK // 2)).tobytes()
        self.listener.accept(bad + first + bad + bytes(BLOCK * CLEAN_BLOCKS))
        self.assertEqual(self.listener.turn.audio, bytes(BLOCK * CLEAN_BLOCKS))

    def test_idle_expiry_and_edits(self):
        from screencast import Gst
        for seconds in UNLOAD_OPTIONS:
            pipe = self.listener.paused_pipe = Mock()
            with patch("voice_io.GLib.timeout_add_seconds", return_value=123) as add, \
                    patch("voice_io.GLib.source_remove"):
                self.listener.set_unload_timeout(seconds)
                self.listener.cancel()  # entry changes while idle
                add.assert_called_once_with(seconds, self.listener.unload_model)
                self.listener.unload_model()
                self.assertIsNone(self.listener.paused_pipe)
                pipe.set_state.assert_called_once_with(Gst.State.NULL)

    def test_short_tap_rearms_idle_timer(self):
        self.listener.turn = Turn()
        self.listener._worker = Mock()
        self.listener._worker.poll.return_value = None
        self.listener.release()
        self.assertTrue(self.listener.unload_timer)
        self.assertIsNone(self.listener.turn)

    def test_device_switch_discards_paused_stream(self):
        from screencast import Gst
        old = self.listener.paused_pipe = Mock()
        self.listener.device = "old"
        with patch("voice_io.installed", return_value=True), patch.object(self.listener, "warm"), \
                patch("voice_io.pipeline_for") as create:
            self.listener.start("new")
            old.set_state.assert_called_once_with(Gst.State.NULL)
            create.assert_called_once_with("new")
            self.assertIs(self.listener.pipe, create.return_value)

    def test_unload_timeout_options(self):
        self.assertEqual(DEFAULT_UNLOAD, 120)
        self.assertEqual(UNLOAD_OPTIONS, (120, 300, 600))
        self.assertEqual(self.listener.unload_timeout, 120)
        with self.assertRaises(ValueError):
            self.listener.set_unload_timeout(45)
        fake_worker = Mock()
        fake_worker.poll.return_value = None
        self.listener._worker = fake_worker
        with patch("voice_io.GLib.timeout_add_seconds", side_effect=[11, 22]) as add, \
                patch("voice_io.GLib.source_remove") as remove:
            self.listener.set_unload_timeout(300)
            self.assertEqual(self.listener.unload_timeout, 300)
            add.assert_called_with(300, self.listener.unload_model)
            self.listener.set_unload_timeout(600)
            remove.assert_called_with(11)
            add.assert_called_with(600, self.listener.unload_model)
        self.listener._worker = None
        self.listener.unload_timer = 0

    def test_server_warmup_and_reuse(self):
        if not installed():
            self.skipTest("Optional Whisper voice data missing")
        process = decoder(server=True)
        try:
            # Warmup frame
            process.stdin.write(struct.pack(">I", 0))
            process.stdin.flush()
            header = process.stdout.read(5)
            self.assertEqual(header, b"\x00\x00\x00\x00\x00")
            # Two consecutive silence turns reuse the same worker
            pcm = bytes(RATE * 2)
            for _ in range(2):
                process.stdin.write(struct.pack(">I", len(pcm)) + pcm)
                process.stdin.flush()
                reply = process.stdout.read(5)
                self.assertEqual(reply, b"\x00\x00\x00\x00\x00")
            self.assertIsNone(process.poll())
            process.stdin.close()
            self.assertEqual(process.wait(timeout=5), 0)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def test_readout_interrupt(self):
        spoken = threading.Event()
        fake = Mock()
        client = fake.SSIPClient.return_value
        client.speak.side_effect = lambda *a, **kw: spoken.set()
        narrator = Narrator(self.report)
        with patch.dict(sys.modules, speechd=fake), patch.dict("os.environ", XDG_RUNTIME_DIR="/tmp"):
            narrator.read("Sample answer")
            self.assertTrue(spoken.wait(2))
            narrator.cancel()
            self.assertTrue(narrator.lock.acquire(timeout=1))
            narrator.lock.release()
            fake.SSIPClient.assert_called_once_with("desktop-assistant",
                address="unix_socket:/tmp/speech-dispatcher/speechd.sock")
            client.cancel.assert_called_once_with()
            client.close.assert_called_once()
        self.assertIsNone(narrator.pending)

    def test_offline_voice_filter(self):
        subprocess.run([sys.executable, "-c", """
from pathlib import Path
import socket
from worker_limits import restrict
restrict(True, voice_data=Path.cwd())
for family in (socket.AF_UNIX, socket.AF_INET, socket.AF_INET6):
    try:
        socket.socket(family)
    except PermissionError:
        continue
    raise AssertionError
"""], cwd=Path(__file__).parent, check=True, timeout=5)
