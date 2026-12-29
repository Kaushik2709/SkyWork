"""Review and run desktop tasks through a locally granted GNOME session."""
from collections import deque
from dataclasses import dataclass, replace
import io
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time

from gi.repository import GdkPixbuf, Gio, GLib, Gtk, Pango
from PIL.Image import Image

from desktop_actions import MAX_TYPE_LENGTH, SENSITIVE_WORDS, Step, command_parts, encode_text, plan
from desktop_eis import DesktopSession, KEYBOARD, POINTER
from desktop_targets import ForegroundTarget, InstalledApp
from guide import Point
from guide_wire import identity, pack, read, response
from grounding import TemporaryFailure
from layout import intersects
from observation import changed_region, overview
from mouse_lock import SessionLock
from search import WORKER, worker_env
from vision import VisionError, same_target, target_words

DESKTOP_LEASE_SECONDS = 600  # 10-minute renewable lease.
LOCATOR_WAIT_SECONDS = 3.0
TASK_SECONDS = 180
REVIEW_SECONDS = 25
POINTER_ACTIONS = {"click", "double_click", "right_click", "middle_click", "hover", "scroll", "drag"}
BROWSER_ACTIONS = {"new_tab", "search", "navigate"}
BROWSER_TAB_STRIP_HEIGHT = 60
SAFE_NAVIGATION_KEYS = {"ctrl+t", "ctrl+l", "ctrl+f", "ctrl+tab", "ctrl+shift+tab", "alt+left", "alt+right"}
_VOLATILE_TAB_MEMORY = re.compile(r" - (?:High )?[Mm]emory usage - \d+(?:\.\d+)?\s*[KMGT]?B$")
_UNRESOLVED_LAUNCH_CLAUSE = re.compile(
    r"[,;]|\b(?:and|or|then|with|using|go|visit|show|tell|check|find|search|read|open|click|type|press|scroll|wait)\b",
    re.IGNORECASE,
)


@dataclass
class Review:
    generation: int
    approved: threading.Event
    expires: float
    launch_context: object = None


@dataclass(frozen=True)
class LaunchOutcome:
    app: InstalledApp
    existing: ForegroundTarget | None = None


@dataclass(frozen=True)
class LiveWindow:
    focus: ForegroundTarget | None = None
    application: str = ""
    observation: dict | None = None
    image: Image | None = None


class TaskEnded(Exception):
    """The user or the session ended a task."""


class TargetChanged(VisionError):
    """The screen changed before the reviewed action was sent."""


class PositionUnavailable(VisionError):
    """The app's accessibility coordinates cannot establish a pointer target."""


class FocusUnavailable(RuntimeError):
    """The previously selected window cannot be confirmed."""


def _kill_process(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        pass
    try:
        proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        proc.wait(timeout=1.0)


class DesktopControl:
    def __init__(self, panel):
        self.panel = panel
        from intent_planner import MAX_INSTRUCTION
        panel.entry.set_max_length(MAX_INSTRUCTION)
        self.session: DesktopSession | None = None
        self.lock = SessionLock(self._lock_changed)
        self.latest_frame = None
        self.frame_time = 0.0
        self.frame_lock = threading.Lock()
        self.lease_until = 0.0
        self.granted_devices = 0
        self.worker = None
        self.run_thread = None
        self.stop_event = threading.Event()
        self.paused = threading.Event()
        self.dispatching = threading.Event()
        self.review = None
        self.queued_instruction = None
        self.current_instruction = ""
        self.context = deque(maxlen=4)
        self.task_deadline = 0.0
        self.cloud_model = None
        self.cloud_lookups = 0
        self.cursor_return = 0
        self.launch_context = None
        self.panel_focused = panel.has_toplevel_focus()
        panel.connect("notify::has-toplevel-focus", self._focus_changed)
        self.external_focus = None
        self.opened_window = None
        self.files_context = None
        self.files_cancel = None
        self.focus_thread = None
        self.focus_sample_due = 0.0
        self.generation = 0
        self.closed = False
        self.cursor = None
        if panel.marker:
            from agent_cursor import AgentCursor
            self.cursor = AgentCursor()

        # Compact dark-glass row matching Panel's sleek pill design.
        self.box = Gtk.Box(spacing=5, name="dc-bar")
        panel.box.add(self.box)
        self.enable_btn = Gtk.Button(label="Control")
        self.enable_btn.get_style_context().add_class("preset")
        self.enable_btn.set_tooltip_text("Grant pointer & keyboard access via GNOME picker")
        self.approve_btn = Gtk.Button(label="Approve", sensitive=False)
        self.approve_btn.get_style_context().add_class("preset")
        self.approve_btn.get_style_context().add_class("dc-approve")
        self.cancel_btn = Gtk.Button(label="Cancel", sensitive=False)
        self.cancel_btn.get_style_context().add_class("preset")
        self.pause_btn = Gtk.Button(label="Pause", sensitive=False)
        self.pause_btn.get_style_context().add_class("preset")
        self.stop_btn = Gtk.Button(label="Stop", sensitive=False)
        self.stop_btn.get_style_context().add_class("preset")
        self.stop_btn.get_style_context().add_class("dc-stop")
        self.mode = Gtk.ComboBoxText()
        for mode in ("Guide", "Review", "Auto"):
            self.mode.append(mode.lower(), mode)
        self.mode.set_active_id("review")
        self.mode.set_tooltip_text("Guide shows targets. Review asks before input. Auto runs ordinary steps.")
        self.mode.connect("changed", lambda *_: self.cancel_task() if self._busy() else None)
        self.speed = Gtk.ComboBoxText()
        for speed in ("Deliberate", "Balanced", "Fast"):
            self.speed.append(speed.lower(), speed)
        self.speed.set_active_id(panel.preferences.cursor_speed if panel.preferences else "balanced")
        self.speed.set_tooltip_text("Assistant cursor speed")
        self.speed.connect("changed", self._save_cursor_speed)
        for widget in (self.enable_btn, self.approve_btn, self.pause_btn, self.cancel_btn, self.stop_btn, self.mode):
            self.box.add(widget)
        if self.cursor:
            self.box.pack_end(self.speed, False, False, 0)

        self.status = Gtk.Label(label="Control off · click Control", xalign=0, name="dc-status")
        self.status.set_line_wrap(True)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_max_width_chars(62)
        self.status.connect("notify::label", lambda lbl, _: lbl.set_tooltip_text(lbl.get_text()))
        self.panel.box.pack_start(self.status, False, False, 0)
        self.status.show()
        self.box.connect("notify::visible", lambda box, _: self.status.set_visible(box.get_visible()))
        self.box.show_all()

        self.enable_btn.connect("clicked", lambda *_: self.enable())
        self.approve_btn.connect("clicked", lambda *_: self.approve())
        self.pause_btn.connect("clicked", lambda *_: self.toggle_pause())
        self.cancel_btn.connect("clicked", lambda *_: self.cancel_task())
        self.stop_btn.connect("clicked", lambda *_: self.stop("Stopped"))
        self.timer = GLib.timeout_add(250, self._tick)
        self._update_buttons()

    def _set_status(self, text: str, state: str = ""):
        self.status.set_text(text)
        ctx = self.status.get_style_context()
        for cls in ("active", "error"):
            ctx.remove_class(cls)
        if state:
            ctx.add_class(state)

    def _lock_changed(self, unlocked):
        if not unlocked and self.session is not None:
            self.stop("Desktop locked")
        self._update_buttons()

    def _focus_changed(self, panel, _):
        self.panel_focused = panel.has_toplevel_focus()

    def _save_cursor_speed(self, menu):
        if self.panel.preferences:
            self.panel.preferences.cursor_speed = menu.get_active_id()
            self.panel.preferences.save()

    def is_active(self) -> bool:
        return (
            self.session is not None
            and not self.session.closed
            and self.session.eis is not None
            and self.session.eis.ready
            and self.lock.unlocked
            and time.monotonic() < self.lease_until
        )

    def _monitor_rect(self):
        if not self.panel.marker or not self.session or not self.session.monitor:
            return None
        from gi.repository import Gdk
        area = Gdk.Rectangle()
        area.x, area.y, area.width, area.height = self.session.monitor
        return area

    def _hide_marker_now(self):
        if self.cursor:
            self.cursor.hide()

    def _cursor_origin(self, area):
        x, y, width, height = self.panel.panel_rect()
        return Point(max(0, min(1, (x + width / 2 - area.x) / area.width)),
                     max(0, min(1, (y + height + 23 - area.y) / area.height)))

    def _show_cursor(self, state, point=None, direction=None):
        area = self._monitor_rect()
        if self.cursor and area:
            if state in {"idle", "thinking", "listening"}:
                position = self._cursor_origin(area)
            else:
                position = Point(*point) if point else None
            self.cursor.show(area, state, position, reduced=self.panel.reduced, direction=direction)

    def _return_cursor(self, gen):
        self.cursor_return = 0
        area = self._monitor_rect()
        if self.cursor and area and gen == self.generation and self.is_active():
            self.cursor.move(area, self._cursor_origin(area), state="idle", speed=self.speed.get_active_id(),
                             reduced=self.panel.reduced)
        return False

    def enable(self):
        self.stop()
        if not self.lock.unlocked:
            self._set_status("Session locked or lock service unavailable", "error")
            return
        model = self.panel.model
        if isinstance(model, dict) and not self.panel.confirm_cloud(desktop=True):
            self._set_status("Cloud control cancelled")
            return
        self.cloud_model = self.panel.model
        self._set_status("Select your monitor in GNOME’s control picker…")
        self.session = DesktopSession(
            on_frame=self._on_frame,
            on_ready=self._on_ready,
            on_error=self._on_error,
            needs_frame=lambda: True,
            masks=self.panel.masks,
            cancelled=lambda: self.stop_event.is_set() or self.paused.is_set() or not self.lock.unlocked
            or time.monotonic() >= self.lease_until,
            keyboard_allowed=lambda: not self.panel_focused,
        )
        self.session.start()
        self._update_buttons()

    def _on_frame(self, frame, _properties):
        with self.frame_lock:
            self.latest_frame = frame
            self.frame_time = time.monotonic()

    def _on_ready(self, granted_devices):
        if self.closed or self.session is None or self.session.closed:
            return
        self.granted_devices = granted_devices
        self.lease_until = time.monotonic() + DESKTOP_LEASE_SECONDS
        caps = []
        if granted_devices & POINTER:
            caps.append("mouse")
        if granted_devices & KEYBOARD:
            caps.append("keys")
        self._set_status(f"Active ({'+'.join(caps) or 'none'}) · ready", "active")
        self._show_cursor("idle")
        self.panel.entry.grab_focus()
        self._update_buttons()

    def _on_error(self, message):
        self.stop(message or "Control unavailable", error=True)

    def _local_steps(self, text, parser=True, *, strict=False):
        # Route exact launch and in-app search commands locally, including in
        # Gemini mode. The normal planner still handles other requests.
        launch = re.fullmatch(
            r"(?:please +)?(launch|open) +(.{1,100}?)(?:,? +(?:and(?: +then)?|then) +search for +(.+))?",
            text.strip(), re.IGNORECASE)
        if (launch and (parser or not launch[3]) and len(command_parts(launch[2], strict=strict) or ()) == 1
                and len(command_parts(launch[3] or "", strict=strict) or ()) == 1):
            from desktop_targets import AmbiguousApp, resolve_app
            name = launch[2].rstrip(".?!").strip()
            try:
                app = resolve_app(name)
            except AmbiguousApp:
                return [Step("launch", target=name)] if not launch[3] else None
            except ValueError:
                if (parser and not strict and launch[1].casefold() == "launch" and name and not launch[3]
                        and not _UNRESOLVED_LAUNCH_CLAUSE.search(name)):
                    return [Step("launch", target=name)]
            else:
                if not launch[3]:
                    return [Step("launch", target=app.id)]
                if not app.browser:
                    if search := self._app_search(launch[3]):
                        return [Step("launch", target=app.id), search]
        if re.fullmatch(r"(?:please +)?open (?:the +)?first (?:matching +)?folder[.!?]?",
                        text.strip(), re.IGNORECASE):
            return [Step("open_first_folder", sensitive=True)]
        search = re.fullmatch(r"(?:please +)?search for +(.+)", text.strip(), re.IGNORECASE)
        if (parser and search and len(command_parts(search[1], strict=strict) or ()) == 1 and self.opened_window
                and not self._browser_focused(self.opened_window[1])):
            return [step] if (step := self._app_search(search[1])) else None
        return plan(text, strict=strict) if parser else None

    @staticmethod
    def _app_search(text):
        if text.strip() and len(text) <= MAX_TYPE_LENGTH and text.isprintable():
            return Step("app_search", target="search field", text=text, sensitive=True)
        return None

    def command(self, text: str) -> bool:
        """Handle typed and F8-reviewed instructions in a granted desktop session."""
        if not text.strip():
            return False
        if not self.is_active():
            if not self._local_steps(text):
                return False
            self._set_status("Click Control first to grant permission", "error")
            return True
        if self._busy():
            previous = self.current_instruction
            if previous and previous != text and not SENSITIVE_WORDS.search(previous):
                self.context.append(previous)
            self.cancel_task("Switching to your new instruction")
            self.queued_instruction = text
            return True
        model = self.cloud_model
        gemini = self._uses_gemini(model)
        steps = self._local_steps(text, parser=not gemini)
        if not gemini and not steps:
            self._set_status("Offline mode · use a supported command or Find", "error")
            return True

        if self.panel.search:
            self.panel.search.close()
            self.panel.search = None
            self.panel.update_follow_button()
        self.panel.clear_hint()
        self._clear_review()
        self.stop_event.clear()
        self.generation += 1
        gen = self.generation
        self.current_instruction = text if len(text) <= 600 and text.isprintable() else ""
        self.task_deadline = time.monotonic() + TASK_SECONDS
        self.cloud_lookups = 8
        self._set_status("Understanding your request…" if gemini else "Preparing your actions…", "active")
        self._show_cursor("thinking")
        self.run_thread = threading.Thread(
            target=self._run_task,
            args=(gen, text, steps, self.mode.get_active_id(), model, self.session.monitor, tuple(self.context)),
            daemon=True,
        )
        self.run_thread.start()
        self._update_buttons()
        return True

    def _busy(self):
        return bool(self.run_thread and self.run_thread.is_alive())

    @staticmethod
    def _uses_gemini(model):
        if isinstance(model, dict):
            from providers import provider_name
            return provider_name(model["models"]) == "Gemini"
        return False

    def _check_task(self, gen):
        while gen == self.generation and not self.stop_event.is_set() and self.is_active():
            if time.monotonic() >= self.task_deadline:
                raise RuntimeError("Task timed out")
            if not self.paused.is_set():
                return
            self.stop_event.wait(.04)
        raise TaskEnded

    def _on_gtk(self, gen, callback):
        done = threading.Event()
        result = []

        def invoke():
            if gen == self.generation and not self.closed and not done.is_set():
                try:
                    result.append(callback())
                finally:
                    done.set()
            return False

        GLib.idle_add(invoke)
        deadline = time.monotonic() + 1
        while not done.wait(.02) and not self.stop_event.is_set() and time.monotonic() < deadline:
            pass
        done.set()
        return result[0] if result else None

    def _capture_clean_frame(self, gen, keep_hidden=False):
        """Accept a fresh frame after the panel and marker have been concealed."""
        def hide():
            self._hide_marker_now()
            return self.panel.hide_for_capture()

        def invalidate():
            if self.session and self.panel.capture_is_clear():
                self.session.invalidate()
                return self.session.accept_after

        frame = None
        try:
            if not self._on_gtk(gen, hide) or self.stop_event.wait(.32):
                return None
            after = self._on_gtk(gen, invalidate)
            if after:
                frame = self._wait_fresh_frame(after=after)
            return frame
        finally:
            if frame is None or not keep_hidden:
                self._on_gtk(gen, self.panel.restore_after_capture)

    def _wait_fresh_frame(self, after: float = 0.0, timeout: float = LOCATOR_WAIT_SECONDS):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not self.stop_event.is_set():
            with self.frame_lock:
                if self.latest_frame is not None and self.frame_time >= after:
                    return self.latest_frame.copy()
            time.sleep(0.05)
        return None

    def _exchange(self, gen, fields, frame=None, timeout=24):
        ticket = dict(
            version=1, session=secrets.token_hex(16),
            generation=gen, revision=1, request=1,
        )
        request = dict(ticket, **fields)
        if frame is not None:
            request["size"] = frame.size
        payload = pack(request) + (frame.tobytes() if frame is not None else b"")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-E", "-s", "-B", str(WORKER)],
                env=worker_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, start_new_session=True,
            )
        except OSError:
            raise VisionError("Could not start the vision worker") from None
        self.worker = proc
        try:
            if self.stop_event.is_set():
                raise TaskEnded
            remaining = getattr(self, "task_deadline", 0) - time.monotonic()
            if remaining > 0:
                timeout = min(timeout, remaining)
            output, _ = proc.communicate(payload, timeout=timeout)
            if self.stop_event.is_set():
                raise TaskEnded
            if proc.returncode != 0:
                raise VisionError("Vision worker exited before returning a result")
            return ticket, io.BytesIO(output)
        except subprocess.TimeoutExpired:
            raise VisionError("Request timed out") from None
        except OSError:
            raise VisionError("Could not read the vision worker reply") from None
        finally:
            _kill_process(proc)
            if self.worker is proc:
                self.worker = None

    @staticmethod
    def _window_crop(frame, monitor, bounds):
        mx, my, mw, mh = monitor
        wx, wy, ww, wh = bounds
        width, height = frame.size
        left, top = max(0, wx - mx), max(0, wy - my)
        right, bottom = min(mw, wx + ww - mx), min(mh, wy + wh - my)
        x1, y1 = round(left * width / mw), round(top * height / mh)
        x2, y2 = round(right * width / mw), round(bottom * height / mh)
        if x2 <= x1 or y2 <= y1:
            raise VisionError("The target window is outside the shared monitor")
        rect = (x1, y1, x2, y2)
        return frame.crop(rect), rect

    def _locate(self, frame, query, gen, model, monitor, timeout=None, visual=False, bounds=None):
        if bounds is not None:
            crop, (x1, y1, x2, y2) = self._window_crop(frame, monitor, bounds)
            # Capture already applied privacy masks. Check again after remapping.
            point = self._locate(crop, query, gen, model, None, timeout=timeout, visual=visual)
            x = (x1 + point[0] * (x2 - x1)) / frame.width
            y = (y1 + point[1] * (y2 - y1)) / frame.height
            return self._unmasked_point(x, y)
        scope = {"area": monitor, "masks": self.panel.masks} if monitor else None
        cloud = isinstance(model, dict)
        if cloud and self.cloud_lookups <= 0:
            model, cloud = None, False
        if cloud:
            self.cloud_lookups -= 1
        allowed = tuple(model["models"]) + ("OCR",) if cloud else (None,)
        if scope:
            allowed += ("AT-SPI",)
        ticket, stream = self._exchange(gen, dict(kind="locate", question=query[:96], model=model,
                                                 semantic=scope, visual=visual),
                                        frame, timeout or (58 if cloud else 24))
        try:
            result = response(stream, ticket, allowed)
        except ValueError:
            raise VisionError("Could not read the vision worker reply") from None
        if "error" in result:
            if result["error"].startswith("Gemini unavailable"):
                raise VisionError(f"While locating the control · {result['error']}")
            raise VisionError(result["error"])
        x, y = result["x"], result["y"]
        return self._unmasked_point(x, y) if monitor is not None else (x, y)

    def _unmasked_point(self, x, y):
        if any(l <= x <= r and t <= y <= b for l, t, r, b in self.panel.masks):
            raise VisionError("Target is inside a privacy mask")
        return x, y

    def _proposal(self, gen, kind, model, question, frame=None, **fields):
        ticket, stream = self._exchange(gen, dict(kind=kind, model=model, question=question, **fields),
                                        frame, 46)
        result = read(stream)
        if identity(result) != ticket or stream.read(1):
            raise VisionError("Received an unrelated Gemini reply")
        keys = set(result) - set(ticket)
        if keys == {"kind", "error"}:
            message = result["error"]
            if not isinstance(message, str) or not 0 < len(message) <= 120 or not message.isprintable():
                message = "Gemini request failed"
            if result.get("kind") == "error":
                raise VisionError(message)
            if result.get("kind") == "unavailable":
                stage = {"intent": "Understanding the request", "next": "Choosing the next action",
                         "assess": "Checking the result", "plan": "Planning the task"}
                raise TemporaryFailure(f"{stage[kind]} · {message}")
        if result.get("kind") != kind or keys != {"kind", "proposal"}:
            raise VisionError("Could not read the Gemini reply")
        return result["proposal"]

    def _run_task(self, gen, instruction, steps, mode, model, monitor, context):
        from intent_planner import TaskPlan, parse_assessment, parse_intent

        session = self.session
        count = 0
        current_action = ""
        guided = False
        offline_fallback = ""
        task = TaskPlan(goal=instruction[:240], steps=tuple(steps or ()))
        try:
            self._check_task(gen)
            if steps is None:
                try:
                    proposal = self._proposal(gen, "intent", model, instruction, context=context)
                except TemporaryFailure as error:
                    fallback = self._local_steps(instruction, strict=True)
                    if not fallback:
                        raise VisionError(f"{error} · offline mode could not resolve the full request") from None
                    model = None
                    offline_fallback = f"{error} · offline fallback · "
                    task = TaskPlan(task.goal, steps=tuple(fallback))
                    mode = "review" if mode == "auto" else mode
                else:
                    intent = parse_intent(proposal)
                    self._check_task(gen)
                    if intent.question:
                        self._remember(gen, instruction)
                        self._post(gen, intent.question, "error", cursor_state="failed")
                        return
                    return self._run_live_task(gen, instruction, intent, mode, model, monitor, context)

            self._post(gen, offline_fallback + task.goal, "active")
            frame = None
            changed = False
            recovery_left = True
            previous = self.external_focus
            browser_task = any(step.kind in BROWSER_ACTIONS or self._is_tab_click(step) for step in task.steps)
            task_app = task.application or ("browser" if browser_task else "")
            focus = previous[0] if not task_app and previous and time.monotonic() - previous[1] < 30 else None
            if self.opened_window:
                app_id, opened = self.opened_window
                if not task.application or self._matches_application(opened, task.application):
                    task_app, focus = app_id, opened
            last_effect = ""
            pending = list(task.steps)
            for index, step in enumerate(pending, start=1):
                self._check_task(gen)
                current_action = step.describe()
                self._post(gen, f"{index}/{len(pending)} · {current_action}", "active")
                application = task_app
                scoped_focus = None
                if application and step.kind != "launch":
                    focus = self._focus_application(gen, application, focus)
                    scoped_focus = focus
                bounds = scoped_focus.bounds if scoped_focus else None
                if step.kind == "wait":
                    frame = self._wait_for_screen(gen, frame, step, monitor, bounds=bounds)
                    continue
                if mode == "guide" or step.kind == "guide":
                    target = step.target
                    if not target or step.kind == "launch":
                        self._post(gen, step.describe(), "active")
                        continue
                    frame = self._capture_clean_frame(gen)
                    if frame is None:
                        raise VisionError("No fresh frame is available")
                    if scoped_focus:
                        self._require_window_bounds(scoped_focus)
                        self._query_focus(scoped_focus, application, required=True)
                    point = self._locate_control(frame, target, gen, model, monitor, scoped_focus, bounds)
                    self._present_target(gen, frame, point, "hover")
                    self._on_gtk(gen, lambda: self._set_status(f"Pointing to {target}", "active"))
                    guided = True
                    break

                if step.kind in {"app_search", "open_first_folder"}:
                    from files_search import APP_ID as FILES_APP
                    in_files = scoped_focus is not None and (
                        application == FILES_APP or
                        self._matches_application(scoped_focus, FILES_APP)
                    )
                    if step.kind == "open_first_folder" and not in_files:
                        raise RuntimeError("Open Files and run a verified search first")
                    if in_files:
                        focus, status = self._run_files_action(gen, step, scoped_focus)
                        task_app = FILES_APP
                        count += 1
                        self._remember(gen, instruction)
                        if index == len(pending):
                            self._post(gen, offline_fallback + status, "active", cursor_state="completed")
                            return
                        continue
                if step.kind == "click" and scoped_focus and not self._is_tab_click(step):
                    activated = self._try_semantic_click(gen, step, scoped_focus, application)
                    if activated is not None:
                        count += 1
                        self._remember(gen, instruction)
                        if index == len(pending) or not activated:
                            status = ("Verified · control state changed" if activated
                                      else "Control activated · outcome unverified")
                            self._post(gen, offline_fallback + status, "active", cursor_state="completed")
                            return
                        continue

                try:
                    before, point, destination, dispatch_step = self._prepare_step(
                        gen, step, model, monitor, application, scoped_focus)
                except VisionError as miss:
                    if step.kind == "app_search" and str(miss).startswith("No clear match"):
                        self._check_task(gen)
                        pending.insert(index, replace(step, kind="type"))
                        step = Step("click", target="Search button", sensitive=True)
                        before, point, destination, dispatch_step = self._prepare_step(
                            gen, step, model, monitor, application, scoped_focus)
                    elif (scoped_focus or not self._uses_gemini(model) or not recovery_left or not step.target
                          or not str(miss).startswith(("No clear match", "Multiple matches"))):
                        raise
                    else:
                        recovery_left = False
                        frame = self._capture_clean_frame(gen)
                        if frame is None:
                            raise miss
                        recovery = parse_assessment(self._proposal(gen, "assess", model, instruction, frame,
                                                                   goal=task.goal, action=step.describe()[:240],
                                                                   recovery=True), recovery=True)
                        if recovery.status != "retry":
                            raise VisionError(recovery.message) from None
                        self._post(gen, "Rechecking the proposed target…", "active")
                        before, point, destination, dispatch_step = self._prepare_step(
                            gen, replace(step, target=recovery.target), model, monitor, application, scoped_focus)
                        mode = "review"
                try:
                    focus = self._execute_reviewed(gen, session, dispatch_step, before, point, destination,
                                                   mode, instruction, focus, application)
                except TargetChanged:
                    self._post(gen, "The target moved · finding it again for review…", "active")
                    if application:
                        scoped_focus = self._focus_application(gen, application, focus)
                        focus = scoped_focus
                    before, point, destination, dispatch_step = self._prepare_step(
                        gen, step, model, monitor, application, scoped_focus)
                    focus = self._execute_reviewed(gen, session, dispatch_step, before, point, destination,
                                                   "review", instruction, focus, application)
                count += 1
                last_effect = step.describe()
                self._check_task(gen)
                if step.kind == "launch":
                    from application_map import snapshot
                    app, existing = focus.app, focus.existing
                    focus = self._focus_application(gen, app.id, existing)
                    task_app = app.id
                    mapped = snapshot(focus)
                    self._check_task(gen)
                    self._bind_window(gen, app.id, focus)
                    if index == len(pending):
                        status = f"Opened {app.name} · window confirmed"
                        if mapped and not mapped.has_screen_geometry:
                            status += " · desktop positions unavailable"
                        self._remember(gen, instruction)
                        self._post(gen, offline_fallback + status, "active", cursor_state="completed")
                        return
                    continue
                if self.stop_event.wait(.38 if step.kind == "double_click" else .23):
                    raise TaskEnded
                frame = self._capture_clean_frame(gen)
                if frame is None:
                    raise VisionError("Input sent · the screen could not be read afterward")
                after_bounds = None
                if scoped_focus:
                    from application_map import snapshot
                    live = self._query_focus(scoped_focus, application, required=True)
                    if live.bounds != bounds:
                        raise RuntimeError("The window moved after input · check its result")
                    observed = snapshot(live)
                    if observed is None or observed.has_screen_geometry:
                        after_bounds = live.bounds
                changed = self._screen_changed(before, frame, monitor, after_bounds)
                if index < len(pending) and step.kind in {"new_tab", "navigate"} and not changed:
                    frame = self._wait_for_screen(gen, before, Step("wait", steps=3), monitor, bounds=after_bounds)
                    changed = self._screen_changed(before, frame, monitor, after_bounds)
                    if not changed:
                        raise VisionError("No screen change confirmed · continuing could affect the wrong window")

            if guided:
                self._remember(gen, instruction)
                return
            if not count:
                self._post(gen, "Guide complete" if mode == "guide" else "Finished observing", "active",
                           cursor_state="completed")
                return
            status = f"Sent {count} action{'s' if count != 1 else ''} · outcome unverified"
            if self._uses_gemini(model) and changed and frame is not None:
                self._post(gen, "Checking what happened…", "active")
                try:
                    if application and not after_bounds:
                        raise VisionError("The window position is unavailable for verification")
                    evidence = self._window_crop(frame, monitor, after_bounds)[0] if after_bounds else frame
                    check = parse_assessment(self._proposal(gen, "assess", model, instruction, evidence,
                                                           goal=task.goal, action=last_effect[:240],
                                                           recovery=False))
                    status = ("Verified on screen · " if check.status == "verified" else "Check the result · ") + check.message
                except (OSError, ValueError, VisionError):
                    pass
            self._remember(gen, instruction)
            self._check_task(gen)
            self._post(gen, offline_fallback + status, "active", cursor_state="completed")
        except TaskEnded:
            return
        except (OSError, RuntimeError, ValueError, VisionError) as exc:
            prefix = f"After {count} completed action{'s' if count != 1 else ''} · " if count else ""
            prefix = offline_fallback + prefix
            detail = f"{current_action}\n{exc}" if current_action else str(exc)
            if gen == self.generation:
                self.paused.clear()
            self._post(gen, prefix + detail, "error", cursor_state="failed")
        finally:
            if session and session.eis:
                session.release_all()
            self._on_gtk(gen, self.panel.restore_after_capture)
            if self.review and self.review.generation == gen:
                self._on_gtk(gen, self._clear_review)

    def _live_window(self, gen, monitor, focus=None, application=""):
        from application_map import snapshot
        from intent_planner import MAX_TARGET

        self._check_task(gen)
        if focus:
            observed = (self._focus_application(gen, application, focus) if self.panel_focused
                        else self._query_focus(focus, application, required=True))
        else:
            # A protected or differently scoped window is not context for an app launch.
            if self.panel_focused:
                self._relinquish_focus(gen)
            try:
                observed = self._query_focus(None, application, required=False)
            except RuntimeError:
                observed = None
        if observed is None:
            return LiveWindow(application=application)

        application = application or observed.application
        name = " ".join(observed.application.split())[:MAX_TARGET] or "Active application"
        image, controls = None, []
        masks = self.panel.masks
        if monitor and observed.bounds:
            mapped = snapshot(observed)
            if mapped:
                controls = mapped.planning_controls(monitor, masks)
            if mapped is None or mapped.has_screen_geometry:
                frame = self._capture_clean_frame(gen)
                if frame is not None:
                    if masks:
                        from screencast import mask_regions
                        mask_regions(frame, masks)
                    image = self._window_crop(frame, monitor, observed.bounds)[0]
                    if masks and image.getbbox() is None:
                        image = None
            current = self._query_focus(observed, application, required=True)
            if current.bounds != observed.bounds or current.editable != observed.editable:
                raise TargetChanged("The window changed while its controls were being read")
        self._check_task(gen)
        observation = {"application": name, "editable": None if masks else observed.editable, "controls": controls}
        return LiveWindow(observed, application, observation, image)

    @staticmethod
    def _stable_observation(observation):
        if not observation:
            return observation
        controls = [
            {**item, "name": _VOLATILE_TAB_MEMORY.sub("", item["name"])}
            if item.get("role") == "page tab" and item.get("name") else item
            for item in observation["controls"]
        ]
        return {**observation, "controls": controls}

    def _same_live_window(self, before, after, monitor):
        if before.focus is None or after.focus is None:
            return before.focus is after.focus
        if (before.focus.identity != after.focus.identity or before.focus.bounds != after.focus.bounds
                or before.focus.editable != after.focus.editable
                or self._stable_observation(before.observation) != self._stable_observation(after.observation)
                or (before.image is None) != (after.image is None)):
            return False
        return not self._screen_changed(before.image, after.image, monitor)

    def _require_fresh_live_window(self, gen, monitor, window, *, screen_answer=False):
        current = self._live_window(gen, monitor, window.focus, window.application)
        # A read-only answer based on identical pixels survives an accessibility
        # tree refresh. Input still requires both observations to match.
        if (screen_answer and window.image is not None and current.image is not None
                and window.focus.identity == current.focus.identity and window.focus.bounds == current.focus.bounds
                and window.image == current.image):
            return
        if not self._same_live_window(window, current, monitor):
            raise TargetChanged("The window changed before the action could run")

    def _run_live_task(self, gen, instruction, intent, mode, model, monitor, context):
        from intent_planner import MAX_ACTION_DESCRIPTION, MAX_LIVE_TURNS, live_evidence_sources, parse_decision

        session = self.session
        binding = self.opened_window
        if binding and intent.application and not self._matches_application(binding[1], intent.application):
            binding = None
        if not binding and self.external_focus and time.monotonic() - self.external_focus[1] < 30:
            previous = self.external_focus[0]
            if not intent.application or self._matches_application(previous, intent.application):
                binding = (intent.application or previous.application, previous)
        application, focus = binding or (intent.application, None)
        criteria = {"goal": intent.goal, "constraints": intent.constraints, "success": intent.success}
        if intent.application:
            criteria["application"] = intent.application
        history = []
        last_step = last_window = None
        position_unavailable = False
        effects = 0
        self._post(gen, intent.goal, "active")
        try:
            for turn in range(1, MAX_LIVE_TURNS + 1):
                self._check_task(gen)
                try:
                    window = self._live_window(gen, monitor, focus, application)
                except TargetChanged:
                    continue
                except FocusUnavailable:
                    if turn != 1 or focus is None:
                        raise
                    self._check_task(gen)
                    # A previous task's window may have closed since we bound it.
                    # Start with no observation. The planner can request a reviewed
                    # launch, or ask the user which window to use.
                    window = LiveWindow(application=application)
                focus, application = window.focus, window.application
                self._post(gen, "Reading the current app and deciding what to do next…", "active",
                           cursor_state="thinking")
                proposal = self._proposal(gen, "next", model, instruction, window.image, context=context,
                                          intent=criteria, observation=window.observation, history=list(history),
                                          mode=mode)
                self._check_task(gen)
                sources = live_evidence_sources(window.observation, history, window.image is not None)
                decision = parse_decision(proposal, instruction, context, sources)
                if decision.status in {"clarify", "blocked"}:
                    if decision.status == "clarify":
                        self._remember(gen, instruction)
                    self._post(gen, decision.message, "error", cursor_state="failed")
                    return
                if decision.status == "done":
                    try:
                        self._require_fresh_live_window(gen, monitor, window, screen_answer=proposal["source"] == "screen")
                    except TargetChanged:
                        continue
                    if focus and (not self.opened_window or self.opened_window[1].identity != focus.identity):
                        self._bind_window(gen, application, focus)
                    self._remember(gen, instruction)
                    message = decision.message
                    if decision.evidence.casefold().rstrip(".") != message.casefold().rstrip("."):
                        message += f"\n{decision.evidence}"
                    self._post(gen, message, "active", cursor_state="completed")
                    return

                step = decision.step
                if mode == "guide" and step.kind not in {"guide", "wait"}:
                    raise VisionError("Guide can point out controls · choose Review to carry out the request")
                if step.kind != "launch" and not focus:
                    raise VisionError("Focus the requested app or ask the companion to open it")
                if step.kind == "guide":
                    self._require_window_bounds(focus)
                    frame = self._capture_clean_frame(gen)
                    if frame is None:
                        raise VisionError("No fresh frame is available")
                    point = self._locate_control(frame, step.target, gen, model, monitor, focus, focus.bounds)
                    self._present_target(gen, frame, point, "hover")
                    self._remember(gen, instruction)
                    self._on_gtk(gen, lambda: self._set_status(f"Pointing to {step.target}", "active"))
                    return
                if step.kind != "wait" and step == last_step and self._same_live_window(last_window, window, monitor):
                    if position_unavailable and step.target:
                        raise VisionError(f"Open or focus “{step.target}” in {focus.application}, "
                                          "then ask SkyDive what to check next")
                    raise VisionError(f"Could not verify the last action · {step.describe()} · check the result")
                last_step, last_window = step, window
                position_unavailable = False
                label = step.describe()[:MAX_ACTION_DESCRIPTION]
                self._post(gen, f"{turn} · {label}", "active")
                if step.kind == "wait":
                    if self.stop_event.wait(step.steps):
                        raise TaskEnded
                    effect = "Waited for the app; inspect the fresh observation"
                else:
                    try:
                        focus, application, effect = self._live_action(
                            gen, session, instruction, decision, window, model, monitor, mode)
                    except (TargetChanged, PositionUnavailable) as change:
                        position_unavailable = isinstance(change, PositionUnavailable)
                        effect = f"No input sent · {change}"
                    else:
                        effects += 1
                history.append({"action": label[:100], "expect": decision.expect[:80],
                                "effect": effect[:100]})
            raise VisionError("The task reached its live decision limit before completion was verified")
        except (OSError, RuntimeError, ValueError, VisionError) as error:
            if effects:
                raise VisionError(f"After {effects} action{'s' if effects != 1 else ''} · {error}") from None
            raise

    def _live_action(self, gen, session, instruction, decision, window, model, monitor, mode):
        step = decision.step
        focus, application = window.focus, window.application

        def recheck():
            self._require_fresh_live_window(gen, monitor, window)

        if step.kind == "launch":
            outcome = self._execute_reviewed(gen, session, step, None, None, None, mode, instruction, None, "")
            app = outcome.app
            focus = self._focus_application(gen, app.id, outcome.existing)
            self._bind_window(gen, app.id, focus)
            return focus, app.id, f"Verified · opened {app.name} and confirmed its foreground window"

        if not monitor or not focus.bounds:
            raise VisionError("The active window could not be placed in the shared monitor")
        recheck()
        if step.kind in {"app_search", "open_first_folder"}:
            from files_search import APP_ID
            if application == APP_ID or self._matches_application(focus, APP_ID):
                focus, effect = self._run_files_action(gen, step, focus)
                if self.panel.masks and step.kind == "open_first_folder":
                    effect = "Verified · opened the first matching folder in Files"
                return focus, APP_ID, effect
            if step.kind == "open_first_folder":
                raise VisionError("Open Files and run a verified search first")
        if step.kind == "click" and not self._is_tab_click(step) and not decision.opens_window:
            activated = self._try_semantic_click(gen, step, focus, application)
            if activated is not None:
                effect = ("Verified · control state changed" if activated
                          else "Control activated; outcome needs verification")
                return self._confirm_live_effect(gen, decision, focus, application, effect)

        try:
            before, point, destination, action = self._prepare_step(gen, step, model, monitor, application, focus)
        except VisionError as error:
            if str(error).startswith(("No clear match", "Multiple matches")):
                raise TargetChanged(str(error)) from None
            raise
        self._execute_reviewed(gen, session, action, before, point, destination, mode, instruction,
                               focus, application, verify=recheck)
        if self.stop_event.wait(.25):
            raise TaskEnded
        return self._confirm_live_effect(gen, decision, focus, application,
                                         "Input sent; verify the expected effect in the current window")

    def _confirm_live_effect(self, gen, decision, focus, application, effect):
        self._check_task(gen)
        if not decision.opens_window:
            try:
                current = self._query_focus(None, application, required=True)
            except RuntimeError as error:
                raise VisionError(f"Input sent · {error}") from None
            if current.identity == focus.identity:
                return current, application, effect
            if (decision.step.kind not in {"click", "double_click", "key"} or not current.dialog
                    or not current.bounds or current.pid != focus.pid or current.bus != focus.bus):
                raise VisionError("Input sent · Focus changed · no more input was sent")
            label = f"Continue this task in the {current.application} dialog"
        else:
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                self._check_task(gen)
                current = self._query_focus(None)
                if current and current.identity != focus.identity:
                    break
                if self.stop_event.wait(.15):
                    raise TaskEnded
            else:
                self._query_focus(focus, application, required=True)
                return focus, application, "Input sent; a different foreground window was not observed"
            application = current.application
            label = f"Continue this task in {application}"
        self._await_review(gen, label)
        current = self._focus_application(gen, application, current)
        self._bind_window(gen, application, current)
        return current, application, "Verified · the approved new foreground window is active"

    def _try_semantic_click(self, gen, step, focus, application):
        from application_control import activate, available, candidate, verified
        from application_map import snapshot

        mapped = snapshot(focus)
        if mapped is None or mapped.has_screen_geometry or self.panel.masks:
            return None
        control = candidate(mapped, step.target)
        if control is None or not available(focus, control):
            return None
        if not self.granted_devices & POINTER:
            raise RuntimeError("Pointer permission was not granted")

        self._await_review(gen, f"Activate “{control.name}” in {focus.application}")
        focus = self._focus_application(gen, application, focus)
        self._check_task(gen)
        self.dispatching.set()
        try:
            activate(focus, control, lambda: self._check_task(gen))
        finally:
            self.dispatching.clear()
        if self.stop_event.wait(.16):
            raise TaskEnded
        self._check_task(gen)
        return verified(focus, control)

    def _run_files_action(self, gen, step, focus):
        from application_map import snapshot
        from files_search import APP_ID, FilesSearch

        def check():
            self._check_task(gen)
            if self.panel_focused:
                raise RuntimeError("Focus returned to the companion")

        searching = step.kind == "app_search"
        if searching:
            text = step.text
        else:
            context = self.files_context
            if context is None or context[0] != focus.identity:
                raise RuntimeError("Open Files and run a verified search first")
            text = context[1]

        cancellable = Gio.Cancellable()
        self.files_cancel = cancellable
        try:
            files = FilesSearch(focus, text, check, cancellable)
            if searching:
                label = "Search indexed locations in Files · opens a search window"
            else:
                mapped = snapshot(focus)
                if mapped is None:
                    raise RuntimeError("Could not read the Files search results")
                offer = files.first_folder(mapped, files.results(check))
                label = f"Open folder “{offer.name}” in Files"

            self._await_review(gen, label)
            focus = self._focus_application(gen, APP_ID, focus)
            results = files.results(check)
            if not searching:
                mapped = snapshot(focus)
                if mapped is None or files.first_folder(mapped, results) != offer:
                    raise RuntimeError("The first matching folder changed · review it again")
            prior = files.existing_windows(focus)

            def claim():
                check()
                self._query_focus(focus, APP_ID, required=True)
                check()

            self._on_gtk(gen, lambda: setattr(self, "files_context", None))
            self.dispatching.set()
            try:
                if searching:
                    files.launch(claim)
                else:
                    files.open_folder(offer, claim)
            finally:
                self.dispatching.clear()

            deadline = time.monotonic() + 6
            while time.monotonic() < deadline:
                self._check_task(gen)
                try:
                    current = self._query_focus(None, APP_ID, required=True) if not self.panel_focused else None
                except RuntimeError:
                    current = None
                if current:
                    verified = (files.search_view(current, results, prior) if searching
                                else files.folder_view(current, offer, prior, check))
                    if verified:
                        self._check_task(gen)
                        self._bind_window(gen, APP_ID, current, text if searching else None)
                        if searching:
                            status = ("Verified · search results are visible in Files" if results
                                      else "Verified · no matching results in Files")
                            return current, status
                        return current, f"Verified · opened “{offer.name}” in Files"
                self.stop_event.wait(.16)
            raise RuntimeError("Files accepted the request · the new window could not be verified")
        except GLib.Error:
            self._check_task(gen)
            raise RuntimeError("The Files search service did not confirm the operation") from None
        finally:
            if self.files_cancel is cancellable:
                self.files_cancel = None

    def _bind_window(self, gen, app_id, focus, files_term=None):
        def bind():
            self.opened_window = (app_id, focus)
            self.files_context = (focus.identity, files_term) if files_term is not None else None
            return True

        if not self._on_gtk(gen, bind):
            self._check_task(gen)
            raise RuntimeError("The companion could not retain the confirmed window")

    def _remember(self, gen, instruction):
        if len(instruction) <= 600 and instruction.isprintable() and not SENSITIVE_WORDS.search(instruction):
            self._on_gtk(gen, lambda: self.context.append(instruction))

    def _screen_changed(self, before, after, monitor, bounds=None):
        if before is None or after is None:
            return False
        if bounds:
            before = self._window_crop(before, monitor, bounds)[0]
            after = self._window_crop(after, monitor, bounds)[0]
        return changed_region(overview(before), overview(after)) is not None

    def _wait_for_screen(self, gen, before, step, monitor, bounds=None):
        deadline = time.monotonic() + step.steps
        if before is None:
            before = self._capture_clean_frame(gen)
        frame = before
        while time.monotonic() < deadline:
            self._check_task(gen)
            frame = self._capture_clean_frame(gen)
            if frame is None:
                break
            if step.target:
                try:
                    self._locate(frame, step.target, gen, None, monitor,
                                 timeout=max(.1, deadline - time.monotonic()), bounds=bounds)
                except VisionError:
                    continue
                return frame
            if self._screen_changed(before, frame, monitor, bounds):
                return frame
        if step.target:
            raise VisionError(f"Could not verify that {step.target} appeared")
        return frame

    def _locate_control(self, frame, target, gen, model, monitor, focus, bounds, visual=False):
        if focus:
            from application_map import snapshot
            mapped = snapshot(focus)
            live = self._query_focus(focus, required=True)
            if live.bounds != focus.bounds:
                raise TargetChanged("The selected window changed position")
            if mapped:
                if not mapped.has_screen_geometry:
                    raise PositionUnavailable("The app's desktop positions are unavailable")
                point = None if visual else mapped.locate(frame, monitor, self.panel.masks, target)
                self._check_task(gen)
                if point is not None:
                    return self._unmasked_point(*point)
        return self._locate(frame, target, gen, model, monitor, bounds=bounds, visual=visual)

    def _prepare_step(self, gen, step, model, monitor, application="", focus=None):
        if step.kind == "app_search":
            if not focus:
                raise RuntimeError("Open the target application before searching")
            encode_text(step.text)
            step = replace(step, kind="type")
        if focus:
            self._query_focus(focus, application, required=True)
        browser = focus and self._browser_focused(focus) if step.kind in BROWSER_ACTIONS or self._is_tab_click(step) else False
        if step.kind in BROWSER_ACTIONS and not browser:
            raise VisionError("This step requires a confirmed browser window")
        frame = self._capture_clean_frame(gen)
        if frame is None:
            raise VisionError("No fresh frame is available")
        point = destination = None
        target = step.target
        if step.kind in {"search", "navigate"} and browser:
            # Browser searches and navigation have a verified keyboard route even
            # when the new-tab page contains a second editable search widget.
            return frame, None, None, replace(step, target="")
        if step.kind == "type" and target and focus and focus.editable:
            from application_map import snapshot
            mapped = snapshot(focus)
            if mapped and mapped.focused_editable_match(target):
                return frame, None, None, replace(step, target="")
        if step.kind != "launch" and target:
            if focus:
                if not focus.bounds and step.kind == "new_tab" and browser:
                    return frame, None, None, Step("key", shortcut="ctrl+t", sensitive=step.sensitive)
                self._require_window_bounds(focus)
            self._post(gen, f"Looking for {target}…", "active", cursor_state="searching")
            try:
                visual = self._is_tab_click(step)
                bounds = focus.bounds if focus else None
                if visual and browser:
                    bounds = self._tab_strip(bounds)
                point = self._locate_control(frame, target, gen, model, monitor, focus, bounds, visual)
            except VisionError as error:
                if (step.kind not in BROWSER_ACTIONS or not str(error).startswith("No clear match")
                        or not browser):
                    raise
                # Use a typed browser action only when the focused app can be identified.
                if step.kind == "new_tab":
                    step = Step("key", shortcut="ctrl+t", sensitive=step.sensitive)
            if step.target2:
                destination = self._locate_control(frame, step.target2, gen, model, monitor, focus, bounds)
            if focus:
                self._query_focus(focus, application, required=True)
        return frame, point, destination, step

    def _present_target(self, gen, frame, point, state, label=""):
        arrived = threading.Event()

        def show():
            area = self._monitor_rect()
            if self.cursor and area:
                self.cursor.move(area, Point(*point), state=state, speed=self.speed.get_active_id(),
                                 label=label, reduced=self.panel.reduced, on_done=arrived.set)
            else:
                self._show_preview(frame, point)
                arrived.set()

        self._on_gtk(gen, show)
        deadline = time.monotonic() + 3
        while not arrived.wait(.04):
            self._check_task(gen)
            if time.monotonic() > deadline:
                raise RuntimeError("The target preview could not be displayed")

    def _await_review(self, gen, label):
        review = Review(gen, threading.Event(), time.monotonic() + REVIEW_SECONDS)

        def show():
            self.review = review
            self._set_status(f"Approve · {label}", "active")
            self._update_buttons()

        self._on_gtk(gen, show)
        while not review.approved.wait(.04):
            self._check_task(gen)
            if time.monotonic() >= review.expires:
                self._on_gtk(gen, self._clear_review)
                raise RuntimeError("Approval expired · submit the request again")
        self._check_task(gen)
        self.launch_context = review.launch_context

    @staticmethod
    def _requires_review(step, instruction, mode, point):
        if mode != "auto" or step.sensitive or SENSITIVE_WORDS.search(instruction):
            return True
        if step.kind == "launch":
            return True
        if step.kind == "key":
            return step.shortcut not in SAFE_NAVIGATION_KEYS
        return step.kind in {"scroll", "type"} and point is None

    @staticmethod
    def _resolve_launch(step):
        if step.kind == "launch":
            from desktop_targets import resolve_app
            return resolve_app(step.target)
        return None

    def _execute_reviewed(self, gen, session, step, before, point, destination, mode, instruction,
                          focus, application, *, verify=None):
        if point:
            self._present_target(gen, before, point, "review", step.describe())
        app = self._resolve_launch(step)
        if self._requires_review(step, instruction, mode, point):
            self._await_review(gen, f"Open {app.name}" if app else step.describe())
        elif point:
            self.stop_event.wait(.22)
        self._check_task(gen)
        if verify:
            verify()
        self.dispatching.set()
        try:
            return self._perform_step(gen, session, step, before, point, destination, app, focus, application)
        finally:
            self.dispatching.clear()
            self._on_gtk(gen, self.panel.restore_after_capture)

    def _show_preview(self, frame, point):
        thumb = frame.copy()
        thumb.thumbnail((420, 220))
        pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(thumb.tobytes()), GdkPixbuf.Colorspace.RGB, False, 8,
            thumb.width, thumb.height, thumb.width * 3,
        )
        self.panel.preview_image.set_from_pixbuf(pixbuf)
        px = 20 + int(point[0] * max(1, thumb.width - 1)) - 20
        py = 20 + int(point[1] * max(1, thumb.height - 1)) - 20
        self.panel.preview.set_size_request(thumb.width + 44, thumb.height + 44)
        self.panel.preview.move(self.panel.preview_image, 20, 20)
        self.panel.preview.move(self.panel.preview_icon, max(0, px), max(0, py))
        self.panel.preview.show()
        self.panel.preview_image.show()
        self.panel.preview_icon.show()

    def approve(self):
        review = self.review
        if (review and self.is_active() and not self.paused.is_set() and review.generation == self.generation
                and time.monotonic() < review.expires):
            self.review = None
            review.launch_context = self.panel.get_display().get_app_launch_context()
            review.launch_context.set_timestamp(Gtk.get_current_event_time())
            review.approved.set()
            self._update_buttons()

    @staticmethod
    def _browser_focused(focus=None):
        from desktop_targets import foreground, is_browser
        return is_browser(focus or foreground())

    def _query_focus(self, expected, application="", required=False):
        from desktop_targets import foreground
        focus = foreground()
        if focus is None or focus.pid == os.getpid():
            if required or expected is not None:
                raise FocusUnavailable(f"Could not confirm {application or 'the target app'} has focus")
            return None
        if focus.protected:
            raise RuntimeError("Input is unavailable in this protected window")
        if focus.bounds and self.session and self.session.monitor and not intersects(focus.bounds, self.session.monitor):
            raise RuntimeError("The focused window is outside the shared monitor")
        if expected and focus.identity != expected.identity:
            raise FocusUnavailable("Focus changed · no more input was sent")
        if application and not self._matches_application(focus, application):
            raise RuntimeError(f"Focus {application} before continuing")
        return focus

    def _matches_application(self, focus, application):
        from desktop_targets import matches_app, resolve_app

        wanted = application.casefold()
        if wanted in {"browser", "web browser"}:
            return self._browser_focused(focus)
        try:
            return matches_app(focus, resolve_app(application))
        except ValueError:
            return focus.application.casefold() == wanted

    def _focus_application(self, gen, application, expected=None):
        # A previous foreground sample can be from another app before this task.
        # Once the requested app is observed, retain its window identity.
        if self.panel_focused:
            self._relinquish_focus(gen)
        self._post(gen, f"Checking {application} · switch to it if needed", "active")
        deadline = time.monotonic() + 12
        while True:
            self._check_task(gen)
            if not self.panel_focused:
                try:
                    return self._query_focus(expected, application, required=True)
                except RuntimeError:
                    pass
            if time.monotonic() >= deadline:
                raise FocusUnavailable(f"Could not confirm {application} has focus · bring it to the front and retry")
            self.stop_event.wait(.18)

    @staticmethod
    def _require_window_bounds(focus):
        if not focus.bounds:
            raise RuntimeError("Window position unavailable · use a keyboard action or try another window")

    @staticmethod
    def _is_tab_click(step):
        return step.kind == "new_tab" or (
            step.kind == "click" and target_words(step.target) == ["new", "tab", "button"])

    @staticmethod
    def _tab_strip(bounds):
        x, y, width, height = bounds
        return x, y, width, min(height, BROWSER_TAB_STRIP_HEIGHT)

    def _check_window_points(self, bounds, *points):
        mx, my, mw, mh = self.session.monitor
        wx, wy, ww, wh = bounds
        for point in points:
            if point is not None:
                x, y = mx + point[0] * (mw - 1), my + point[1] * (mh - 1)
                if not (wx <= x < wx + ww and wy <= y < wy + wh):
                    raise TargetChanged("The target moved outside the selected window")

    def _perform_step(self, gen, session, step, before, point, destination, app, focus, application):
        eis = session.eis
        scope = session.pointer_scope()
        positional = point is not None
        keyboard = step.kind in {"type", "key", "search", "navigate"}
        if keyboard and not self.granted_devices & KEYBOARD:
            raise RuntimeError("Keyboard permission was not granted")
        if (positional or step.kind in POINTER_ACTIONS) and not self.granted_devices & POINTER:
            raise RuntimeError("Pointer permission was not granted")
        if application and not app and self.panel_focused:
            self._relinquish_focus(gen)
            if not self._wait_for_handoff(gen):
                raise TaskEnded
        if positional:
            current = self._capture_clean_frame(gen, keep_hidden=True)
            if current is None:
                raise RuntimeError("Could not recheck the target before input")
            if not same_target(before, current, Point(*point)) or (
                    destination and not same_target(before, current, Point(*destination))):
                raise TargetChanged("Target changed after preview · submit the instruction again")
        self._check_task(gen)
        if app:
            from desktop_targets import foreground, launch_app, matches_app
            context, self.launch_context = self.launch_context, None
            observed = foreground()
            if observed and not observed.protected and matches_app(observed, app):
                self._check_task(gen)
                self._on_gtk(gen, lambda: setattr(self, "files_context", None))
                return LaunchOutcome(app, observed)

            def launch():
                self._check_task(gen)
                self.opened_window = None
                self.files_context = None
                return self._launch(gen, launch_app, app, context)

            result = self._on_gtk(gen, launch)
            if isinstance(result, Exception):
                raise result
            if not result:
                raise RuntimeError(f"Could not open {app.name}")
            return LaunchOutcome(app)

        if (keyboard or step.kind == "scroll") and not positional and self.panel_focused:
            if focus:
                self._relinquish_focus(gen)
            if not self._wait_for_handoff(gen):
                raise TaskEnded
        self._check_task(gen)
        if keyboard and not positional:
            focus = self._query_focus(focus, application,
                                      required=bool(application) or step.kind in {"search", "navigate"})
        elif positional:
            if application:
                current_focus = self._query_focus(focus, application, required=True)
                if focus and focus.bounds != current_focus.bounds:
                    raise TargetChanged("The selected window changed position")
                self._require_window_bounds(current_focus)
                bounds = current_focus.bounds
                if self._is_tab_click(step) and self._browser_focused(current_focus):
                    bounds = self._tab_strip(bounds)
                self._check_window_points(bounds, point, destination)
                focus = current_focus
            else:
                self._query_focus(None)
        elif step.kind == "scroll" and application:
            current_focus = self._query_focus(focus, application, required=True)
            self._require_window_bounds(current_focus)
            from application_map import snapshot
            observed = snapshot(current_focus)
            if observed and not observed.has_screen_geometry:
                raise RuntimeError("The window's desktop position could not be confirmed")
            wx, wy, ww, wh = current_focus.bounds
            mx, my, mw, mh = session.monitor
            left, top = max(wx, mx), max(wy, my)
            right, bottom = min(wx + ww, mx + mw), min(wy + wh, my + mh)
            point = ((left + right - 1 - 2 * mx) / (2 * max(1, mw - 1)),
                     (top + bottom - 1 - 2 * my) / (2 * max(1, mh - 1)))

        if application and step.kind == "type" and not positional and not focus.editable:
            raise RuntimeError("Could not confirm an editable field in the target window")

        state = "typing" if step.kind in {"type", "search", "navigate"} else step.kind
        if state in {"typing", "scroll", "drag", "hover"}:
            self._on_gtk(gen, lambda: self._show_cursor(state, point, step.direction))
        if step.kind in {"type", "search", "navigate"}:
            if positional:
                eis.click(*point, **scope)
                self._pulse(gen, point)
                if self.stop_event.wait(.22):
                    raise TaskEnded
                focus = self._query_focus(focus if application else None, application, required=bool(application))
                if focus and (focus.editable is False or application and step.kind == "type" and not focus.editable):
                    raise RuntimeError("The clicked control did not receive editable focus")
            if step.kind != "type":
                if not positional:
                    if not self._browser_focused(focus):
                        raise RuntimeError("Focus the browser before continuing")
                    self._post(gen, "Focusing browser search" if step.kind == "search" else "Focusing the address bar",
                               "active")
                    eis.shortcut("ctrl+k" if step.kind == "search" else "ctrl+l")
                elif focus and self._browser_focused(focus):
                    eis.shortcut("ctrl+k" if step.kind == "search" else "ctrl+l")
                elif step.kind == "search" and "." in step.text.split()[0]:
                    raise RuntimeError("Could not confirm browser search mode for this domain")
            self._check_task(gen)
            self._post(gen, f"Typing · {step.text[:40]}", "active", cursor_state="typing", point=point)
            eis.type_text(step.text, should_stop=self.stop_event.is_set)
            if step.kind != "type":
                self._check_task(gen)
                self._query_focus(focus, application, required=focus is not None)
                self._post(gen, "Pressing Enter…", "active", cursor_state="typing", point=point)
                eis.shortcut("enter")
        elif step.kind == "new_tab":
            eis.click(*point, **scope)
            self._pulse(gen, point)
        else:
            self._dispatch(eis, step, point, destination, scope, gen)
            if step.kind in {"click", "double_click", "right_click", "middle_click"}:
                self._pulse(gen, point, count=2 if step.kind == "double_click" else 1)
                if not application:
                    focus = self._query_focus(None)
            if step.kind == "drag":
                self._on_gtk(gen, lambda: self._show_cursor("drag", destination))
        return focus

    def _launch(self, gen, launch, app, context):
        try:
            self._check_task(gen)
            return launch(app, context)
        except (OSError, RuntimeError, ValueError, TaskEnded) as error:
            return error

    def _pulse(self, gen, point, count=1):
        def show():
            self._show_cursor("click", point)
            if self.cursor:
                self.cursor.pulse("click", count=count)
        self._on_gtk(gen, show)

    def _relinquish_focus(self, gen):
        """Give a previously observed window a chance to regain keyboard focus."""
        if self._on_gtk(gen, lambda: self.panel.hide_for_capture(relinquish_focus=True)):
            self.stop_event.wait(.32)
            self._on_gtk(gen, self.panel.restore_after_capture)

    def _observe_external_focus(self):
        now = time.monotonic()
        if (self.panel_focused or not self.is_active() or self._busy() or now < self.focus_sample_due
                or (self.focus_thread and self.focus_thread.is_alive())):
            return
        self.focus_sample_due = now + 1.2
        session = self.session

        def observe():
            from desktop_targets import foreground
            target = foreground()

            def remember():
                if self.session is session and not self.panel_focused:
                    if target and target.pid != os.getpid() and not target.protected:
                        self.external_focus = (target, now)
                    else:
                        self.external_focus = None
                return False

            GLib.idle_add(remember)

        self.focus_thread = threading.Thread(target=observe, daemon=True)
        self.focus_thread.start()

    def _wait_for_handoff(self, gen):
        self._post(gen, "Alt+Tab to the target app · 15 seconds", "active")
        deadline = time.monotonic() + 15
        unfocused_since = None
        while gen == self.generation and self.is_active() and not self.stop_event.is_set():
            now = time.monotonic()
            if self.panel_focused:
                unfocused_since = None
            elif unfocused_since is None:
                unfocused_since = now
            elif now - unfocused_since >= .25:
                return True
            if now >= deadline:
                self._post(gen, "Focus timed out · use Alt+Tab after submitting", "error")
                return False
            self.stop_event.wait(.04)
        return False

    def _dispatch(self, eis, step, point, destination, scope, gen):
        if step.kind == "hover":
            eis.move_to(*point, **scope)
        elif step.kind == "double_click":
            eis.double_click(*point, **scope)
        elif step.kind in ("click", "right_click", "middle_click"):
            button = {"click": "left", "right_click": "right", "middle_click": "middle"}[step.kind]
            eis.click(*point, button=button, **scope)
        elif step.kind == "drag":
            eis.drag(*point, *destination, **scope, progress=lambda x, y: self._drag_frame(gen, x, y))
        elif step.kind == "scroll":
            if not point and self.panel_focused:
                raise RuntimeError("Focus the target app before scrolling")
            nx, ny = point or (None, None)
            eis.scroll(step.direction, steps=step.steps, nx=nx, ny=ny, **scope)
        elif step.kind == "key":
            eis.shortcut(step.shortcut)

    def _drag_frame(self, gen, x, y):
        def apply():
            if gen == self.generation and self.is_active() and not self.stop_event.is_set():
                self._show_cursor("drag", (x, y))
            return False
        GLib.idle_add(apply)

    def _post(self, gen: int, message: str, state: str = "", cursor_state=None, point=None):
        def apply():
            if self.closed or gen != self.generation or self.paused.is_set():
                return False
            self._set_status(message, state)
            if cursor_state:
                self._show_cursor(cursor_state, point)
                if cursor_state in {"completed", "failed"} and self.cursor:
                    if self.cursor_return:
                        GLib.source_remove(self.cursor_return)
                    self.cursor_return = GLib.timeout_add(850, self._return_cursor, gen)
            self._update_buttons()
            return False
        GLib.idle_add(apply)

    def show_voice_state(self, phase):
        if self.is_active() and not self._busy():
            self._show_cursor({"recording": "listening", "decoding": "thinking"}.get(phase, "idle"))

    def toggle_pause(self):
        if not self._busy():
            return
        if self.paused.is_set():
            self.paused.clear()
            self._set_status("Review the marked target" if self.review else "Resuming…", "active")
        elif self.dispatching.is_set():
            self.cancel_task("Interrupted during input · check the last action")
        else:
            self.paused.set()
            self._set_status("Paused · click Resume to continue")
        self._update_buttons()

    def _clear_review(self):
        self.review = None
        if not self.panel.marker:
            self.panel.preview.hide()
        self._update_buttons()

    def cancel_task(self, reason="Task cancelled"):
        self.generation += 1
        self.stop_event.set()
        files_cancel = self.files_cancel
        if files_cancel is not None:
            files_cancel.cancel()
        self.paused.clear()
        self.queued_instruction = None
        self.current_instruction = ""
        self.launch_context = None
        self._clear_review()
        if self.cursor_return:
            GLib.source_remove(self.cursor_return)
            self.cursor_return = 0
        if self.cursor:
            self.cursor.cancel()
            self._show_cursor("interrupted")
        worker = self.worker
        if worker is not None:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.panel.restore_after_capture()
        if self.session is not None:
            self.session.release_all()
        self._set_status(reason)

    def stop(self, reason: str = "", error: bool = False):
        self.cancel_task()
        if self.cursor:
            self.cursor.cancel()
        self.context.clear()
        self.external_focus = None
        self.opened_window = None
        self.files_context = None
        self.cloud_model = None
        if self.session is not None:
            try:
                self.session.close()
            finally:
                self.session = None
        self.lease_until = 0.0
        self.granted_devices = 0
        with self.frame_lock:
            self.latest_frame = None
            self.frame_time = 0.0
        self._set_status(reason or "Control off · click Control", "error" if error else "")
        self._update_buttons()

    def _tick(self):
        if self.closed:
            return False
        if self.session is not None and self.lease_until and time.monotonic() >= self.lease_until:
            self.stop("Lease expired")
        if self.queued_instruction and not self._busy() and self.is_active():
            instruction, self.queued_instruction = self.queued_instruction, None
            self.command(instruction)
        self._observe_external_focus()
        self._update_buttons()
        return True

    def _update_buttons(self):
        active = self.is_active()
        has_pending = self.review is not None
        if active:
            left = max(0, int(self.lease_until - time.monotonic()))
            self.enable_btn.set_label(f"{left // 60}:{left % 60:02d}")
        else:
            self.enable_btn.set_label("Control")
        self.enable_btn.set_sensitive(self.lock.unlocked)
        self.approve_btn.set_sensitive(active and has_pending and not self.paused.is_set())
        self.pause_btn.set_sensitive(active and self._busy())
        self.pause_btn.set_label("Resume" if self.paused.is_set() else "Pause")
        self.cancel_btn.set_sensitive(has_pending or self._busy())
        self.stop_btn.set_sensitive(self.session is not None or has_pending)

    def close(self):
        self.closed = True
        self.stop()
        self.lock.close()
        if self.cursor:
            self.cursor.close()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
