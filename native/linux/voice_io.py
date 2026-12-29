"""Linux voice adapters. Device selection and all UI callbacks stay on GTK."""
import array
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import threading
import time

from gi.repository import GLib
from voice import LIMIT, MAX_BYTES, RATE, Turn, VoiceError
from voice_worker import installed

# 40 ms of mono S16LE at 16 kHz. Cold codec resume starts with a clipped DC transient.
BLOCK = RATE // 25 * 2
CLEAN_BLOCKS = 2
WARMUP_TIMEOUT = 6.0
TAIL_FLUSH = 0.12
DRAIN_LIMIT = 64
UNLOAD_OPTIONS = (120, 300, 600)
DEFAULT_UNLOAD = 120


def devices():
    raw = subprocess.check_output(["pactl", "-f", "json", "list", "sources"],
                                  stderr=subprocess.DEVNULL, timeout=2)
    return [(item["name"], item["description"]) for item in json.loads(raw)
            if item.get("name") and not item["name"].endswith(".monitor")
            and item.get("monitor_of_sink") in (None, "n/a", 4294967295)
            and item.get("properties", {}).get("device.class") != "monitor"
            and not item.get("mute")]


def pipeline_for(device):
    from screencast import Gst
    Gst.init(None)
    pipe = Gst.parse_launch(
        "pulsesrc name=mic buffer-time=40000 latency-time=10000 ! audioconvert ! audioresample ! "
        f"audio/x-raw,format=S16LE,rate={RATE},channels=1 ! "
        "appsink name=audio sync=false max-buffers=64 drop=false")
    pipe.get_by_name("mic").set_property("device", device)
    return pipe


def block_stats(chunk):
    samples = array.array("h")
    samples.frombytes(chunk)
    if sys.byteorder != "little":
        samples.byteswap()
    clipped = sum(1 for value in samples if value >= 32000 or value <= -32000)
    return clipped / len(samples), sum(samples) / len(samples)


def decoder(server=False):
    env = {key: os.environ[key] for key in ("HOME", "XDG_DATA_HOME") if key in os.environ}
    env["MALLOC_ARENA_MAX"] = "2"
    cmd = [sys.executable, "-I", str(Path(__file__).with_name("voice_worker.py"))]
    if server:
        cmd.append("--server")
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env)


def _read_exact_timeout(stream, size, deadline):
    fd = stream.fileno()
    data = bytearray()
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("worker", 25)
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            raise subprocess.TimeoutExpired("worker", 25)
        chunk = os.read(fd, size - len(data))
        if not chunk:
            raise OSError("Worker closed")
        data.extend(chunk)
    return bytes(data)


def _stop_process(process):
    if process is None:
        return
    for stream in (process.stdin, process.stdout):
        try:
            if stream:
                stream.close()
        except OSError:
            pass
    try:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        pass


class Listener:
    def __init__(self, report, review, unload_timeout=DEFAULT_UNLOAD):
        self.report, self.review = report, review
        self.turn = self.pipe = self.process = None
        self.paused_pipe = None
        self.timer = self.unload_timer = 0
        self.unload_timeout = unload_timeout if unload_timeout in UNLOAD_OPTIONS else DEFAULT_UNLOAD
        self._worker = None
        self._worker_gen = 0
        self._worker_lock = threading.Lock()
        self.reset_gate()

    def _clear_unload_timer(self):
        if self.unload_timer:
            GLib.source_remove(self.unload_timer)
            self.unload_timer = 0

    def _schedule_unload(self):
        self._clear_unload_timer()
        if self.paused_pipe or (self._worker is not None and self._worker.poll() is None):
            self.unload_timer = GLib.timeout_add_seconds(self.unload_timeout, self.unload_model)

    def set_unload_timeout(self, seconds):
        if seconds not in UNLOAD_OPTIONS:
            raise ValueError("Unsupported unload timeout")
        self.unload_timeout = seconds
        if not self.turn:
            self._schedule_unload()

    def unload_model(self):
        self._clear_unload_timer()
        if self.turn:
            return False
        self.close_paused()
        self._worker_gen += 1
        worker = self._worker
        self._worker = None
        self.process = None
        if worker is not None:
            threading.Thread(target=_stop_process, args=(worker,), daemon=True).start()
        return False

    def _ensure_worker(self):
        if self._worker is None or self._worker.poll() is not None:
            _stop_process(self._worker)
            self._worker = decoder(server=True)
        return self._worker

    def _warm_worker(self, worker, generation):
        with self._worker_lock:
            if generation != self._worker_gen or worker.poll() is not None:
                return
            try:
                worker.stdin.write(struct.pack(">I", 0))
                worker.stdin.flush()
                header = _read_exact_timeout(worker.stdout, 5, time.monotonic() + 15)
                if header[0] != 0:
                    raise OSError("Warmup failed")
            except (OSError, subprocess.TimeoutExpired):
                if generation == self._worker_gen:
                    _stop_process(worker)

    def warm(self):
        self._clear_unload_timer()
        if not installed():
            return
        if self._worker is not None and self._worker.poll() is None:
            return
        try:
            worker = self._ensure_worker()
        except OSError:
            return
        gen = self._worker_gen
        threading.Thread(target=self._warm_worker, args=(worker, gen), daemon=True).start()

    def shutdown(self):
        self.cancel()
        self._clear_unload_timer()
        self.close_paused()
        self._worker_gen += 1
        worker = self._worker
        self._worker = None
        self.process = None
        _stop_process(worker)

    def reset_gate(self):
        self.gate = bytearray()
        self.recording = self.cold = False
        self.clean = bytearray()
        self.started = self.gate_start = 0

    def start(self, device):
        from screencast import Gst
        self.cancel()
        if not installed():
            self.report("Run native/linux/setup_voice.py first")
            return
        if self.paused_pipe and self.device != device:
            self.close_paused()
        self.device = device
        self.turn = Turn()
        self.warm()
        try:
            self.pipe, self.paused_pipe = self.paused_pipe, None
            if self.pipe:
                flags = Gst.MessageType
                if self.pipe.get_bus().pop_filtered(flags.ERROR | flags.EOS):
                    self.stop_capture()
            if not self.pipe:
                self.pipe = pipeline_for(device)
            if self.pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise VoiceError
        except (GLib.Error, VoiceError, RuntimeError):
            self.cancel()
            self.report("Microphone unavailable or denied")
            return
        self.reset_gate()
        self.gate_start = self.last = time.monotonic()
        self.timer = GLib.timeout_add(10, self.poll)
        self.report("Opening microphone…")

    def accept(self, chunk):
        turn = self.turn
        if not turn or turn.phase != "recording":
            return
        if self.recording:
            self.append(chunk)
            return
        self.gate.extend(chunk)
        while len(self.gate) >= BLOCK and not self.recording:
            block = bytes(self.gate[:BLOCK])
            del self.gate[:BLOCK]
            clipped, mean = block_stats(block)
            if not self.cold:
                if clipped >= 0.02 or abs(mean) >= 500:
                    self.cold = True
                    self.report("Microphone warming up… keep holding")
                else:
                    self.record(block)
                    continue
            elif clipped < 0.01 and abs(mean) < 300:
                self.clean.extend(block)
                if len(self.clean) >= CLEAN_BLOCKS * BLOCK:
                    self.record(self.clean)
                    self.clean.clear()
            else:
                self.clean.clear()
        if self.recording and self.gate:
            rest = bytes(self.gate)
            self.gate.clear()
            self.append(rest)

    def append(self, chunk):
        turn = self.turn
        if not turn or turn.phase != "recording" or not chunk:
            return
        remaining = MAX_BYTES - len(turn.audio)
        if remaining <= 0:
            return
        if len(chunk) > remaining:
            chunk = chunk[:remaining]
        if chunk:
            turn.append(chunk)

    def record(self, chunk):
        self.recording = True
        self.started = time.monotonic()
        if chunk:
            self.append(chunk)
        self.report("● Listening · release to review")

    def drain(self):
        from screencast import Gst
        flags = Gst.MessageType
        message = self.pipe.get_bus().pop_filtered(flags.ERROR | flags.EOS)
        if message:
            raise VoiceError("Microphone disconnected or denied")
        mic = self.pipe.get_by_name("mic")
        sink = self.pipe.get_by_name("audio")
        for _ in range(DRAIN_LIMIT):
            sample = sink.try_pull_sample(0)
            if not sample:
                break
            if mic.get_property("current-device") != self.device or mic.get_property("mute"):
                raise VoiceError("Microphone changed or muted")
            buf = sample.get_buffer()
            self.accept(buf.extract_dup(0, buf.get_size()))
            self.last = time.monotonic()

    def poll(self):
        try:
            if time.monotonic()-self.last > 1.5:
                raise VoiceError("Microphone stalled or denied")
            if self.recording and time.monotonic() - self.started >= LIMIT:
                self.timer = 0
                self.release()
                return False
            self.drain()
            if not self.recording and self.cold and time.monotonic()-self.gate_start >= WARMUP_TIMEOUT:
                raise VoiceError("Microphone warming up · try again")
            if self.recording and time.monotonic() - self.started >= LIMIT:
                self.timer = 0
                self.release()
                return False
            return True
        except VoiceError as error:
            self.timer = 0
            self.cancel()
            self.report(str(error))
            return False

    def close_paused(self):
        if self.paused_pipe:
            from screencast import Gst
            self.paused_pipe.set_state(Gst.State.NULL)
            self.paused_pipe = None

    def stop_capture(self, reuse=False):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.pipe:
            from screencast import Gst
            pipe, self.pipe = self.pipe, None
            # pulsesrc is live. PAUSED corks the stream. Flush queued buffers
            # and reset running time so no previous audio enters the next turn.
            if (reuse and pipe.set_state(Gst.State.PAUSED) == Gst.StateChangeReturn.NO_PREROLL
                    and pipe.send_event(Gst.Event.new_flush_start())
                    and pipe.send_event(Gst.Event.new_flush_stop(True))):
                self.paused_pipe = pipe
            else:
                pipe.set_state(Gst.State.NULL)

    def cancel(self):
        if not self.turn and not self.pipe and not self.process:
            return
        self.close_paused()
        decoding = self.turn is not None and self.turn.phase == "decoding"
        if self.turn:
            self.turn.cancel()
            self.turn = None
        self.stop_capture()
        self.reset_gate()
        if self.process:
            self._worker_gen += 1
            proc = self.process
            self.process = None
            if proc is self._worker:
                self._worker = None
            _stop_process(proc)
        elif decoding:
            self._worker_gen += 1
            if self._worker is not None:
                _stop_process(self._worker)
                self._worker = None
        else:
            self._schedule_unload()

    def release(self):
        turn = self.turn
        if not turn or turn.phase != "recording":
            return
        if not self.recording:
            cold = self.cold
            self.cancel()
            self.report("Microphone warming up · hold a little longer" if cold
                        else "Hold to speak a little longer")
            return
        try:
            if time.monotonic()-self.last > 1.5:
                raise VoiceError("Microphone stalled or denied")
            self.drain()
            deadline = time.monotonic() + TAIL_FLUSH
            while time.monotonic() < deadline:
                time.sleep(0.004)
                self.drain()
            pcm = turn.release()
            self.stop_capture(reuse=True)
            self._clear_unload_timer()
            if self._worker is None or self._worker.poll() is not None:
                self._worker = decoder(server=True)
            self.process = self._worker
            generation = self._worker_gen
        except (VoiceError, OSError) as error:
            self.cancel()
            self.report(str(error) if isinstance(error, VoiceError) else "Decoder unavailable")
            return
        self.reset_gate()
        self.report("Transcribing locally…")
        threading.Thread(target=self.decode, args=(turn, self.process, pcm, generation),
                         daemon=True).start()

    def decode(self, turn, process, pcm, generation=None):
        text = None
        try:
            with self._worker_lock:
                if generation is not None and generation != self._worker_gen:
                    return
                if hasattr(process, "communicate") and generation is None:
                    output, _ = process.communicate(pcm, timeout=25)
                    if process.returncode == 0:
                        text = output.decode("utf8")
                else:
                    process.stdin.write(struct.pack(">I", len(pcm)) + pcm)
                    process.stdin.flush()
                    deadline = time.monotonic() + 25
                    status, length = struct.unpack(">BI", _read_exact_timeout(process.stdout, 5, deadline))
                    payload = _read_exact_timeout(process.stdout, length, deadline) if length else b""
                    if status == 0:
                        text = payload.decode("utf8")
        except (OSError, UnicodeError, struct.error, subprocess.TimeoutExpired):
            _stop_process(process)
            if process is self._worker:
                self._worker = None
            if generation is None:
                try:
                    process.communicate()
                except Exception:
                    pass
        GLib.idle_add(self.complete, turn, text)

    def complete(self, turn, text):
        if turn is not self.turn:
            return False
        self.process = self.turn = None
        self._schedule_unload()
        if text is None:
            turn.cancel()
            self.report("Local transcription failed")
            return False
        try:
            self.review(turn.finish(text))
        except VoiceError as error:
            self.report(str(error))
        return False


class Narrator:
    """Optional desktop accessibility readout. Cancel only this client's queue."""
    def __init__(self, report):
        self.report = report
        self.pending = None
        self.lock = threading.Lock()

    def cancel(self):
        if self.pending:
            self.pending.set()
            self.pending = None

    def read(self, text):
        self.cancel()
        self.pending = threading.Event()
        threading.Thread(target=self.run, args=(self.pending, text), daemon=True).start()

    def run(self, done, text):
        failed = False
        try:
            import speechd
            with self.lock:
                if done.is_set():
                    return
                socket = Path(os.environ["XDG_RUNTIME_DIR"])/"speech-dispatcher/speechd.sock"
                client = speechd.SSIPClient("desktop-assistant", address=f"unix_socket:{socket}")
                try:
                    if not done.is_set():
                        client.speak(text, callback=lambda *a, **kw: done.set(),
                                     event_types=(speechd.CallbackType.END, speechd.CallbackType.CANCEL))
                        done.wait(60)
                        client.cancel()
                finally:
                    client.close()
        except Exception:
            failed = True
        GLib.idle_add(self.finished, done, failed)

    def finished(self, done, failed):
        if done is self.pending:
            self.pending = None
            if failed:
                self.report("Read aloud unavailable")
        return False
