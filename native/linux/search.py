"""Find and Follow sessions with bounded inference and late-result rejection."""
import io
import secrets
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

from gi.repository import GLib
from concurrent.futures import TimeoutError as FutureTimeout
from coordinator import Coordinator
from conversation import Conversation, ContextError
from guide import Point
from observation import Observation, Update, changed_region, overview, scene_changed
from guide_wire import pack, response
from platform_contract import CaptureAdapter, GuideSurface, window_scope_size
from vision import same_target, target_patch, VisionError
from screencast import ScreenCast

WORKER = Path(__file__).with_name("worker.py")


def worker_env():
    allowed = ("HOME", "LANG", "LC_ALL", "LC_CTYPE", "XDG_RUNTIME_DIR",
               "XDG_STATE_HOME", "DBUS_SESSION_BUS_ADDRESS", "AT_SPI_BUS_ADDRESS")
    return {key: os.environ[key] for key in allowed if key in os.environ} | {"PATH": os.defpath}


class Search:
    def __init__(self, panel: GuideSurface, model, *, follow=False):
        self.conversation = Conversation()
        self.reference = None
        self.explaining = False
        self.explanation_anchor = None
        self.pending_answer = None
        self.follow = follow
        self.paused = False
        self.target = ""
        self.automatic = False
        self.observation = Observation() if follow else None
        self.session = secrets.token_hex(16)
        self.coordinator = Coordinator()
        self.ticket = None
        self.generation = 1
        self.revision = 0
        self.request = 0
        self.panel = panel
        self.model = model
        self.cloud = isinstance(model, dict)
        self.capture: CaptureAdapter = ScreenCast(self.frame, self.end, self.needs_frame, panel.masks)
        self.closed = False
        self.worker = None
        self.question = ""
        self.window_title = ""
        self.pending = None
        self.expiry = 0
        self.attempts = 0
        self.started = 0
        self.area = None
        self.mapped = False
        self.visibility_timer = 0
        self.visibility_timeout = 0
        self.clean_ready = False

    def needs_frame(self):
        if self.closed or self.paused or self.worker:
            return False
        return bool(self.question or (self.follow and self.target
                                     and time.monotonic() >= self.observation.next_sample))

    def clear_conversation(self):
        self.conversation.clear()
        self.reference = None
        self.pending_answer = None
        self.explanation_anchor = None
        self.explaining = False

    def reference_visible(self, frame, regions):
        size, point, patch = self.reference
        return (frame.size == size and
                not any(l <= point.x <= r and t <= point.y <= b for l, t, r, b in regions)
                and not changed_region(patch, frame.crop(target_patch(size, point))))

    def interrupt(self):
        """Retire a superseded request while preserving the verified reference."""
        self.cancel_lookup()
        self.restore_panel()
        self.capture.invalidate()
        self.revision += 1
        self.pending = None
        self.abort_answer()
        self.panel.clear_hint()

    def pause(self):
        if self.closed or not self.follow or self.paused:
            return
        self.paused = True
        self.clear_conversation()
        self.cancel_lookup()
        self.restore_panel()
        self.capture.invalidate()
        self.pending = None
        self.question = self.window_title = ""
        self.observation = Observation()
        self.panel.clear_hint()
        self.panel.sharing("Paused · source still shared")

    def resume(self):
        if self.closed or not self.paused:
            return
        self.paused = False
        self.capture.invalidate()
        self.panel.sharing("Following · checking source")

    def observe(self, frame, regions):
        now = time.monotonic()
        watch = self.observation
        if watch.point and any(l <= watch.point.x <= r and t <= watch.point.y <= b
                               for l, t, r, b in regions):
            self.panel.clear_hint()
            watch.invalidate(frame, now)
            self.panel.sharing("Target covered · following")
            return
        update = watch.observe(frame, now)
        if update == Update.LOST:
            self.panel.clear_hint()
            self.panel.sharing("Target changed · following")
        elif update == Update.REFRESH and self.area is None:
            self.panel.found(frame, watch.point, None)
        elif update == Update.SEARCH:
            if all(low == high for low, high in frame.getextrema()):
                self.panel.sharing("Blank source · following")
                return
            self.revision += 1
            self.automatic = True
            self.started = now
            self.question = self.target
            self.attempts = 1
            self.panel.engine = None
            self.panel.sharing("Following · locating…")
            self.lookup(frame)

    def start(self, question, title="", *, window_only=False):
        if not self.ask(question):
            return
        self.window_title = title
        self.capture.start(window_only=window_only or bool(title))

    def ask(self, question):
        if self.closed or self.paused:
            return False
        explanation = None
        try:
            explanation = self.conversation.explanation(question)
            if explanation:
                from providers import provider_name
                if not self.cloud or provider_name(self.model["models"]) != "Gemini":
                    raise ContextError("Choose Gemini to explain shared content")
                question, relative = explanation
                if relative and not self.reference:
                    raise ContextError("Find the target again first")
                reply = None
            else:
                question, reply = self.conversation.resolve(question)
        except ContextError as error:
            self.panel.sharing(str(error))
            return False
        if reply:
            self.panel.sharing(reply)
            return True
        self.panel.clear_hint()
        self.explaining = explanation is not None
        self.explanation_anchor = self.reference[1] if explanation and relative else None
        self.pending_answer = None
        if self.follow and not self.explaining:
            self.target = question
            self.observation = Observation()
        self.automatic = False
        self.cancel_lookup()
        self.restore_panel()
        self.capture.invalidate()
        self.revision += 1
        self.window_title = ""
        self.question = question
        self.pending = None
        self.attempts = 0
        self.started = time.monotonic()
        self.panel.engine = None
        self.panel.sharing(("Explaining…" if self.explaining else "Looking…") if self.expiry else "Choose a screen or window")
        return True

    def frame(self, frame, properties):
        if self.closed or self.paused:
            return
        if not self.expiry:
            duration = 900 if (self.cloud and not self.follow and
                               getattr(self.panel, "find_share_seconds", 90) == 900) else 90
            self.expiry = GLib.timeout_add_seconds(duration, self.expire)
            self.started = time.monotonic()
            self.panel.engine = None
            self.panel.sharing("Looking…")
        area = self.panel.match_monitor(properties, frame.size)
        if self.mapped and area != self.area:
            self.end("Display changed")
            return
        self.area = area
        self.mapped = True
        if self.worker:
            return
        if self.follow and area is None and properties.get("source_type") != 2:
            self.end("Follow needs a window or mapped monitor")
            return
        if not self.question:
            if self.follow and self.target:
                regions = self.panel.mask_panel(frame, area)
                self.observe(frame, regions)
            return
        elapsed = time.monotonic() - self.started
        if elapsed > (60 if self.cloud else 30):
            if self.explaining:
                self.abort_answer("Explanation timed out")
            elif self.follow:
                self.end("Search timed out")
            else:
                self.retry_find("Search timed out")
            return
        # The first portal frame can still contain the picker or old cursor.
        if (self.cloud or self.window_title) and not self.pending and not self.pending_answer and elapsed < .4:
            return
        if not self.follow and properties.get("source_type") != 2:
            point = self.pending[1] if self.pending else None
            if (self.visibility_timer or self.clean_ready
                    or self.panel.needs_concealment(area, frame.size, point)):
                if not self.clean_observation():
                    return
        try:
            regions = self.panel.mask_panel(frame, area)
        finally:
            self.restore_panel()
        if (self.explaining and self.explanation_anchor
                and not self.reference_visible(frame, regions)):
            self.reference = None
            self.conversation.clear()
            self.abort_answer("Target changed · find it again")
            return
        if self.pending_answer:
            previous, answer, engine = self.pending_answer
            current = overview(frame)
            changed = (scene_changed(previous, current) if self.explanation_anchor
                       else changed_region(previous, current))
            if changed:
                self.abort_answer("Screen changed · ask again")
            else:
                self.abort_answer()
                self.panel.engine = engine
                self.panel.show_answer(answer)
            return
        if not self.pending and all(low == high for low, high in frame.getextrema()):
            if self.explaining:
                self.abort_answer("Blank or masked source · try again")
            elif self.follow:
                self.question = self.window_title = ""
                self.observation.remember(frame)
                self.panel.sharing("Blank source · following")
            elif elapsed >= 3:
                self.end("Blank or masked source · check selection")
            return
        if self.pending:
            previous, point = self.pending
            self.pending = None
            if any(l <= point.x <= r and t <= point.y <= b for l, t, r, b in regions):
                self.end("Target is masked")
                return
            valid = same_target(previous, frame, point)
            if self.follow and (not valid or scene_changed(overview(previous), overview(frame))):
                self.question = ""
                self.observation.invalidate(frame, time.monotonic())
                self.panel.sharing("Screen changed · following")
                return
            if self.follow:
                self.observation.remember(frame, point)
            if valid:
                self.conversation.confirm(self.question)
                box = target_patch(frame.size, point)
                self.reference = (frame.size, point, frame.crop(box))
                self.question = ""
                self.panel.found(frame, point, area)
                return
            if self.cloud or self.attempts >= 3:
                self.retry_find("Screen changed")
                return
            self.panel.sharing("Rechecking…")
        self.attempts += 1
        title, self.window_title = self.window_title, ""
        logical = window_scope_size(properties, self.capture.dimensions, frame.size) if title else None
        if logical:
            self.lookup(frame, title, logical)
        else:
            self.lookup(frame)

    def clean_observation(self):
        """Conceal the panel and accept only a subsequently received frame."""
        if self.clean_ready:
            if not self.panel.capture_is_clear():
                self.end("Panel became visible · retry Find")
                return False
            return True
        if not self.visibility_timer:
            if not self.panel.hide_for_capture():
                self.end("Cannot prepare clean screen")
                return False
            self.capture.invalidate()
            self.visibility_timer = GLib.timeout_add(320, self.clean_settled)
            self.visibility_timeout = GLib.timeout_add(1800, self.clean_timeout)
        return False

    def clean_settled(self):
        self.visibility_timer = 0
        if not self.closed:
            self.capture.invalidate()
            self.clean_ready = True
        return False

    def clean_timeout(self):
        self.visibility_timeout = 0
        self.restore_panel()
        self.end("Screen did not refresh · try again")
        return False

    def restore_panel(self):
        for name in ("visibility_timer", "visibility_timeout"):
            timer = getattr(self, name)
            if timer:
                GLib.source_remove(timer)
                setattr(self, name, 0)
        self.clean_ready = False
        self.panel.restore_after_capture()

    def abort_answer(self, message=None):
        self.explaining = False
        self.pending_answer = None
        self.explanation_anchor = None
        self.question = self.window_title = ""
        if message:
            self.panel.sharing(message)

    def lookup(self, frame, title="", logical=None):
        self.request += 1
        ticket = dict(version=1, session=self.session, generation=self.generation,
                      revision=self.revision, request=self.request)
        scope = {"area": self.area, "masks": self.panel.masks} if self.area else None
        if title and self.area is None:
            scope = {"title": title, "masks": self.panel.masks, "size": logical or frame.size}
        model = self.model
        explaining = self.explaining
        if self.follow and self.cloud and not explaining:
            model = dict(model, automatic=self.automatic)
        if explaining:
            point = self.explanation_anchor
            header = pack(dict(ticket, kind="explain", size=frame.size, question=self.question,
                               model=model, anchor=[point.x, point.y] if point else None))
        else:
            header = pack(dict(ticket, kind="locate", size=frame.size, question=self.question,
                               model=model, semantic=scope))
        allowed = tuple(self.model["models"]) if self.cloud else (None,)
        if self.cloud:
            allowed += ("OCR",)
        if scope:
            allowed += ("AT-SPI",)
        try:
            process = subprocess.Popen(
                [sys.executable, "-E", "-s", "-B", str(WORKER)], env=worker_env(), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            self.end("Vision worker unavailable · retry Find")
            return
        self.worker = process
        self.ticket = None if explaining else ticket
        started = None if explaining else self.coordinator.begin(ticket, frame.size)

        def communicate():
            result = {"error": "Vision worker failed"}
            try:
                if started is not None:
                    started.result(timeout=4)
                data = header + frame.tobytes()
                output, _ = process.communicate(data, timeout=58 if self.cloud else 24)
                if process.returncode == 0:
                    engines = tuple(model["models"]) if explaining else allowed
                    result = response(io.BytesIO(output), ticket, engines, explain=explaining)
                    if not explaining and "error" not in result:
                        point = self.coordinator.confirm(ticket, Point(result["x"], result["y"])).result(timeout=4)
                        result.update(x=point.x, y=point.y)
            except subprocess.TimeoutExpired:
                self.terminate(process)
                process.communicate()
                result = {"error": "Search timed out"}
            except (VisionError, FutureTimeout) as error:
                self.terminate(process)
                process.communicate()
                result = {"error": str(error) if isinstance(error, VisionError)
                          else "Guide coordinator timed out"}
            except (OSError, ValueError, RecursionError):
                self.terminate(process)
                process.wait()
            GLib.idle_add(self.finished, process, frame, result)

        threading.Thread(target=communicate, daemon=True).start()

    def retry_find(self, message):
        """Release the failed request, retaining only the current live grant."""
        self.cancel_lookup()
        self.pending = None
        self.restore_panel()
        self.capture.invalidate()
        self.panel.offer_retry(self.question)
        self.question = self.window_title = ""
        self.panel.sharing(message + " · Enter to retry")

    def finished(self, process, frame, result):
        if self.closed or self.worker is not process:
            return False
        self.worker = None
        # Consume any pre-result frame before rechecking on a subsequent sample.
        self.capture.invalidate()
        if self.explaining:
            if "answer" in result:
                self.pending_answer = (overview(frame), result["answer"], result["engine"])
            else:
                self.abort_answer(result.get("error", "Invalid explanation"))
            return False
        if "error" in result:
            message = result["error"]
            recoverable = message.startswith((
                "No clear match", "Multiple matches", "Follow limit", "NVIDIA quota", "Groq quota",
                "Gemini network", "Gemini service", "Gemini unavailable", "Gemini quota",
                "Groq service", "Groq network", "Groq unavailable",
                "NVIDIA service", "NVIDIA screening", "NVIDIA network", "NVIDIA DNS",
                "NVIDIA response timed out", "Detail unclear", "Target ambiguous",
                "OCR timed out", "Search timed out"))
            if recoverable and self.follow:
                self.question = ""
                self.observation.remember(frame)
                self.panel.sharing("Following · " + message)
                return False
            if recoverable and self.expiry:
                self.retry_find(message)
                return False
            self.end(message)
        else:
            try:
                self.panel.engine = result.get("engine")
                self.pending = (frame, Point(result["x"], result["y"]))
            except (KeyError, TypeError, ValueError):
                self.end("Invalid location")
        return False

    @staticmethod
    def terminate(process):
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def cancel_lookup(self):
        self.coordinator.cancel(self.ticket)
        self.ticket = None
        if self.worker:
            self.terminate(self.worker)
            self.worker = None

    def expire(self):
        self.expiry = 0
        self.end("Sharing expired")
        return False

    def end(self, message):
        if not self.closed:
            if self.question and message in ("Screen stream interrupted", "Source resized · share again",
                                              "Desktop portal restarted · share again",
                                              "Screen did not refresh · try again"):
                self.panel.offer_retry(self.question)
            self.panel.stop(message)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.clear_conversation()
        self.target = ""
        self.observation = None
        self.restore_panel()
        self.generation += 1
        self.cancel_lookup()
        self.coordinator.close()
        self.pending = None
        self.question = ""
        self.window_title = ""
        if self.expiry:
            GLib.source_remove(self.expiry)
            self.expiry = 0
        self.capture.close()
