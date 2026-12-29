"""Window-scoped semantic operations for GNOME Text Editor."""
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from os import readlink
from re import compile, escape
from threading import Lock
from time import monotonic, sleep

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib

EDITOR = "/usr/bin/gnome-text-editor"
VISIBLE = (Atspi.StateType.SENSITIVE, Atspi.StateType.VISIBLE, Atspi.StateType.SHOWING)
MAX_TEXT = 65536
MAX_NODES = 384
STEP = 48
WORD = compile(r"(?:select (?:the word )?|double[- ]click (?:the word )?)([^\W_][\w'-]{0,47})[.]?",
               flags=2)
SCROLL = compile(r"scroll (up|down)(?: a little)?[.]?", flags=2)
PROPERTIES = "Document Properties"
CLICK_TARGETS = {"document properties": PROPERTIES, "main menu": "Main Menu"}
CLICK = compile(r"(?:click (?:the )?|open |show )(document properties|main menu)(?: button)?[.]?",
                flags=2)
ERRORS = (GLib.Error, OSError, RuntimeError, ValueError, AttributeError)


def parse(text):
    text = " ".join(text.split())
    if match := WORD.fullmatch(text):
        return "word", match[1]
    if match := CLICK.fullmatch(text):
        return "click", CLICK_TARGETS[match[1].lower()]
    if match := SCROLL.fullmatch(text):
        return "scroll", match[1].lower()
    return None


@dataclass(frozen=True)
class Window:
    bus: str
    path: str
    pid: int
    title: str


@dataclass(frozen=True)
class Proposal:
    window: Window
    command: tuple
    path: str
    size: tuple
    target: tuple
    current: object
    desired: object
    revision: bytes | None
    caret: int | None


class LocalApproval:
    def __init__(self, expires):
        self.lock = Lock()
        self.expires = expires
        self.revoked = self.committed = False

    def waiting(self):
        with self.lock:
            return not self.revoked and not self.committed and monotonic() < self.expires

    def claim(self):
        with self.lock:
            if self.revoked or self.committed or monotonic() >= self.expires:
                return False
            self.committed = True
            return True

    def cancel(self):
        with self.lock:
            self.revoked = True
            return self.committed


def children(node):
    count = node.get_child_count()
    if not 0 <= count <= 128:
        raise RuntimeError("Unexpected accessibility tree")
    for index in range(count):
        child = node.get_child_at_index(index)
        if child is None:
            raise RuntimeError("Accessibility tree changed")
        yield child


def visible(node):
    node.clear_cache()
    states = node.get_state_set()
    return all(states.contains(flag) for flag in VISIBLE) and not states.contains(Atspi.StateType.DEFUNCT)


def editors():
    for app in children(Atspi.get_desktop(0)):
        try:
            pid = app.get_process_id()
            bus = app.app.bus_name
            if pid > 0 and bus.startswith(":") and readlink(f"/proc/{pid}/exe") == EDITOR:
                yield app, bus, pid
        except ERRORS:
            continue


def windows():
    Atspi.set_timeout(150, 150)
    result = []
    started = monotonic()
    for app, bus, pid in editors():
        for window in children(app):
            if monotonic() - started > 1.5:
                raise RuntimeError("Window discovery timed out")
            if window.get_role() == Atspi.Role.FRAME and visible(window):
                title = " ".join(window.get_name().split())[:120]
                result.append(Window(bus, window.path, pid, title or "Text Editor"))
    return result


def window_for(selected):
    for app, bus, pid in editors():
        if (bus, pid) != (selected.bus, selected.pid):
            continue
        frames = []
        for window in children(app):
            if not visible(window):
                continue
            role = window.get_role()
            if role in (Atspi.Role.DIALOG, Atspi.Role.ALERT):
                raise RuntimeError("Editor has an open dialog")
            if role == Atspi.Role.FRAME:
                frames.append(window)
        for window in frames:
            if window.path == selected.path and window.get_process_id() == pid:
                return window
    raise RuntimeError("Selected editor window unavailable")


def nodes(window):
    pending = [window]
    started = monotonic()
    for _ in range(MAX_NODES):
        if not pending:
            return
        if monotonic() - started > 1:
            break
        node = pending.pop()
        if node is not window and not visible(node):
            continue
        role = node.get_role()
        if role in (Atspi.Role.DIALOG, Atspi.Role.ALERT, Atspi.Role.PASSWORD_TEXT):
            raise RuntimeError("Unsupported editor surface")
        yield node, role
        # The editor and scrollbar are leaves for this operation.
        if role not in (Atspi.Role.TEXT, Atspi.Role.SCROLL_BAR):
            pending.extend(children(node))
    raise RuntimeError("Editor tree exceeds inspection limit")


def rect(node):
    box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    return box.x, box.y, box.width, box.height


def inside(inner, outer):
    x, y, w, h = inner
    left, top, width, height = outer
    return (w > 0 and h > 0 and left <= x and top <= y
            and x + w <= left + width and y + h <= top + height)


def inspect(selected, command):
    window = window_for(selected)
    frame = rect(window)
    if not all(0 < size <= 16384 for size in frame[2:]):
        raise RuntimeError("Invalid editor geometry")
    operation, value = command
    candidates = []
    for node, role in nodes(window):
        if operation == "word" and role == Atspi.Role.TEXT:
            states = node.get_state_set()
            if states.contains(Atspi.StateType.MULTI_LINE) and node.get_text_iface() is not None:
                candidates.append(node)
        if operation == "click" and role == Atspi.Role.TOGGLE_BUTTON and node.get_name() == value:
            if click_action(node):
                candidates.append(node)
        if operation == "scroll" and role == Atspi.Role.SCROLL_BAR:
            if node.get_state_set().contains(Atspi.StateType.VERTICAL) and node.get_value_iface() is not None:
                candidates.append(node)
    if len(candidates) != 1:
        raise RuntimeError("Target unavailable or ambiguous")
    node = candidates[0]
    if node.get_process_id() != selected.pid or node.app.bus_name != selected.bus:
        raise RuntimeError("Editor control identity changed")
    target = rect(node)
    if not inside(target, frame):
        raise RuntimeError("Editor control outside the selected window")
    revision = None
    caret = None
    if operation == "word":
        count = node.get_character_count()
        if not 0 < count <= MAX_TEXT:
            raise RuntimeError("Editor text exceeds the supported size")
        content = Atspi.Text.get_text(node, 0, count)
        pattern = compile(r"(?<![\w'-])" + escape(value) + r"(?![\w'-])", flags=2)
        matches = iter(pattern.finditer(content))
        match = next(matches, None)
        if match is None or next(matches, None) is not None:
            raise RuntimeError("Word missing or occurs more than once")
        desired = match.span()
        coords = Atspi.CoordType.WINDOW
        boxes = [Atspi.Text.get_character_extents(node, i, coords) for i in range(*desired)]
        for offset, box in zip(range(*desired), boxes):
            if not inside((box.x, box.y, box.width, box.height), target):
                raise RuntimeError("Word outside the visible editor")
            inset = min(1, box.width - 1)
            y = box.y + box.height // 2
            # The editor reports a caret offset, which can advance to the
            # next character at the midpoint of a glyph.
            if all(Atspi.Text.get_offset_at_point(node, x, y, coords) != offset
                   for x in (box.x + inset, box.x + box.width - 1 - inset)):
                raise RuntimeError("Word geometry could not be confirmed")
        left, top = min(b.x for b in boxes), min(b.y for b in boxes)
        target = (left, top, max(b.x + b.width for b in boxes) - left,
                  max(b.y + b.height for b in boxes) - top)
        if len({b.y for b in boxes}) != 1:
            raise RuntimeError("Word crosses a visual line")
        current = read(node, operation)
        revision = sha256(content.encode()).digest()
        caret = node.get_caret_offset()
    elif operation == "click":
        current = read(node, operation)
        desired = True
    else:
        adjustment = node.get_value_iface()
        current = adjustment.get_current_value()
        low, high = adjustment.get_minimum_value(), adjustment.get_maximum_value()
        if not all(map(isfinite, (current, low, high))) or not low <= current <= high:
            raise RuntimeError("Invalid scrollbar limits")
        desired = min(high, current + STEP) if value == "down" else max(low, current - STEP)
    target = (target[0] - frame[0], target[1] - frame[1], *target[2:])
    return Proposal(selected, command, node.path, frame[2:], target, current, desired, revision, caret), node


def click_action(node):
    actions = node.get_action_iface()
    return actions if actions and actions.get_n_actions() == 1 and actions.get_action_name(0) == "click" else None


def read(node, operation):
    node.clear_cache()
    if operation == "scroll":
        return node.get_value_iface().get_current_value()
    if operation == "click":
        return node.get_state_set().contains(Atspi.StateType.PRESSED)
    count = node.get_n_selections()
    if count == 0:
        return None
    if count != 1:
        raise RuntimeError("Multiple text selections")
    selection = Atspi.Text.get_selection(node, 0)
    return selection.start_offset, selection.end_offset


def execute(review, claim, waiting):
    """Revalidate before consuming approval. The caller may cancel during reads."""
    try:
        while waiting():
            window = window_for(review.window)
            if window.get_state_set().contains(Atspi.StateType.ACTIVE):
                break
            sleep(.05)
        else:
            return "Cancelled · focus handoff expired or revoked"
        fresh, node = inspect(review.window, review.command)
        if not window_for(review.window).get_state_set().contains(Atspi.StateType.ACTIVE):
            return "Blocked · selected editor lost focus"
        if review.command[0] == "word" and not node.get_state_set().contains(Atspi.StateType.FOCUSED):
            return "Blocked · focus the reviewed text view"
    except ERRORS:
        return "Blocked · target no longer available"
    if fresh != review:
        return "Blocked · editor or target changed. Review again."
    if not claim():
        return "Cancelled · approval expired or revoked"
    operation, value = review.command
    if review.current == review.desired:
        return {"word": "Already selected", "scroll": "Already at scroll limit",
                "click": f"Already open · {value}"}[operation]
    try:
        if operation == "scroll":
            accepted = node.get_value_iface().set_current_value(review.desired)
        elif operation == "click":
            action = click_action(node)
            accepted = action is not None and action.do_action(0)
        elif review.current is not None:
            accepted = Atspi.Text.set_selection(node, 0, *review.desired)
        else:
            accepted = Atspi.Text.add_selection(node, *review.desired)
        if accepted:
            deadline = monotonic() + .25
            while True:
                if visible(node) and read(node, operation) == review.desired:
                    return {"word": "Verified · word selected", "scroll": "Verified · scrolled",
                            "click": f"Verified · {value} opened"}[operation]
                if monotonic() >= deadline:
                    break
                sleep(.025)
    except ERRORS:
        pass
    return "Outcome unknown · editor did not confirm the action"
