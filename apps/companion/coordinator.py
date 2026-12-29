"""Supervise one Rust guide process per selected capture session."""
from concurrent.futures import Future
from contextlib import suppress
from pathlib import Path
from queue import Queue, Empty
import struct
import subprocess
import threading

from guide import Point
from vision import VisionError

BINARY = Path(__file__).resolve().parents[2] / "target/release/guide-coordinator"
ERRORS = {1: "Stale guide proposal", 2: "Guide expired", 3: "Invalid guide location",
          4: "Guide session stopped"}


def identifier(message):
    return struct.pack(">16sQQQ", bytes.fromhex(message["session"]), message["generation"],
                       message["revision"], message["request"])


class Coordinator:
    """Serialize small local commands independently of capture and inference."""

    def __init__(self, binary=BINARY):
        self.binary = binary
        self.available = binary.is_file()
        self.closed = False
        self.process = None
        self.last_begin = None
        self.admission = threading.Lock()
        self.commands = Queue(maxsize=33)
        self.thread = None
        if self.available:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def _submit(self, kind, payload=b"", fallback=None):
        future = Future()
        with self.admission:
            if self.closed:
                future.set_exception(VisionError("Guide session stopped"))
            elif not self.available:
                future.set_result(fallback)
            elif self.commands.qsize() >= 32:
                future.set_exception(VisionError("Guide coordinator busy · retry Find"))
            else:
                self.commands.put_nowait((kind, payload, future))
        return future

    def begin(self, message, size):
        return self._submit(1, identifier(message) + struct.pack(">II", *size))

    def confirm(self, message, point):
        return self._submit(2, identifier(message) + struct.pack(">dd", point.x, point.y), point)

    def cancel(self, message):
        if message is not None and not self.closed:
            self._submit(3, identifier(message))

    def close(self):
        with self.admission:
            if self.closed:
                return
            self.closed = True
            if self.available:
                # Admission reserves the final slot for Stop.
                self.commands.put_nowait((4, b"", Future()))

    def _start(self):
        self.process = subprocess.Popen([str(self.binary)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        process = self.process
        self.replies = Queue()

        # Bind this reader to its own queue across process restarts.
        replies = self.replies

        def reader():
            try:
                while True:
                    packet = process.stdout.read(17)
                    if len(packet) != 17:
                        break
                    replies.put(packet)
            except OSError:
                pass
            finally:
                replies.put(None)

        threading.Thread(target=reader, daemon=True).start()

    def _dispose(self):
        process, self.process = self.process, None
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            with suppress(OSError):
                process.stdin.close()
            process.stdout.close()

    def _exchange(self, kind, payload):
        if kind == 1:
            session, generation, revision, request = struct.unpack(">16sQQQ", payload[:40])
            if self.last_begin is not None:
                old_session, old_generation, old_revision, old_request = self.last_begin
                if (session != old_session or generation < old_generation
                        or revision < old_revision or request <= old_request):
                    raise VisionError("Stale guide proposal")
            self.last_begin = (session, generation, revision, request)
            if self.process is not None and self.process.poll() is not None:
                self._dispose()
        if self.process is None:
            if kind != 1:
                raise VisionError("Guide coordinator disconnected")
            self._start()
        packet = struct.pack(">4sBH", b"DAG2", kind, len(payload)) + payload
        try:
            self.process.stdin.write(packet)
            self.process.stdin.flush()
            reply = self.replies.get(timeout=2)
            if reply is None:
                raise OSError("Coordinator disconnected")
        except (OSError, Empty):
            self._dispose()
            raise VisionError("Guide coordinator disconnected · retry Find") from None
        if reply[0]:
            raise VisionError(ERRORS.get(reply[0], "Guide coordinator rejected request"))
        if kind == 2:
            return Point(*struct.unpack(">dd", reply[1:]))
        return None

    def _run(self):
        try:
            while True:
                kind, payload, future = self.commands.get()
                if kind == 4:
                    if self.process is not None:
                        try:
                            self._exchange(kind, payload)
                        except VisionError:
                            pass
                    return
                if self.closed:
                    future.set_exception(VisionError("Guide session stopped"))
                    continue
                try:
                    future.set_result(self._exchange(kind, payload))
                except (VisionError, OSError, ValueError) as error:
                    future.set_exception(error if isinstance(error, VisionError)
                                         else VisionError("Guide coordinator unavailable"))
        finally:
            self._dispose()
