"""Read-only snapshots of controls in a confirmed Linux window."""

from dataclasses import dataclass
from time import monotonic

from desktop_targets import ForegroundTarget, _bounds, _children, inspect_foreground
from intent_planner import MAX_LIVE_CONTROLS, MAX_TARGET
from semantic import ROLES, control_match, covered, inside, normalized_box, query, resolve
from vision import SEARCH_INPUT_REQUESTS, VisionError, target_words

MAX_NODES = 400
MAX_DEPTH = 48
MAP_SECONDS = 0.8


@dataclass(frozen=True)
class MappedControl:
    name: str
    role: str
    bounds: tuple[int, int, int, int] | None
    states: frozenset[str]
    path: tuple[int, ...]
    window_bounds: tuple[int, int, int, int] | None = None
    object_path: str = ""


@dataclass(frozen=True)
class ApplicationMap:
    window: ForegroundTarget
    controls: tuple[MappedControl, ...]
    title: str = ""

    @property
    def has_screen_geometry(self):
        if not self.window.bounds:
            return False
        # Wayland clients can report a zero desktop origin for a child that
        # demonstrably has a nonzero offset inside the window.
        return not any(
            item.bounds and item.window_bounds and item.bounds[:2] == (0, 0)
            and item.window_bounds[:2] != (0, 0)
            for item in self.controls
        )

    def locate(self, frame, monitor, masks, question):
        """Return an OCR-corroborated point or let the caller try the window image."""
        words, roles = query(question)
        if not words or not self.has_screen_geometry:
            return None
        search_input = tuple(target_words(question)) in SEARCH_INPUT_REQUESTS
        matches = [
            control for control in self.controls
            if control_match(control.name, control.role, words, roles, search_input)
        ]
        if len(matches) > 1:
            raise VisionError(f"Multiple matches for {question} in the target window")
        if not matches:
            return None
        control = matches[0]
        if "sensitive" not in control.states:
            raise VisionError(f"{question} is unavailable in the target window")
        rect = control.bounds
        if not rect or not inside(rect, self.window.bounds) or not inside(rect, monitor):
            return None
        if covered(rect, monitor, masks):
            raise VisionError("Target overlaps a privacy mask")
        point = resolve([(control.name, control.role, rect)], frame, monitor, masks, question)
        return (point.x, point.y) if point else None

    def focused_editable_match(self, question):
        """Return True only when the query uniquely names the currently focused editable control."""
        words, roles = query(question)
        if not words:
            return False
        search_input = tuple(target_words(question)) in SEARCH_INPUT_REQUESTS
        matches = [
            control for control in self.controls
            if control_match(control.name, control.role, words, roles, search_input)
        ]
        return len(matches) == 1 and {"focused", "editable", "sensitive"} <= matches[0].states

    def planning_controls(self, monitor, masks):
        """Export a bounded view of visible controls with crop-relative positions."""
        if not self.window.bounds or not monitor:
            return []
        wx, wy, ww, wh = self.window.bounds
        if self.has_screen_geometry:
            mx, my, mw, mh = monitor
            left, top = max(wx, mx), max(wy, my)
            area = (left, top, min(wx + ww, mx + mw) - left, min(wy + wh, my + mh) - top)
            controls = [(item, item.bounds) for item in self.controls if item.bounds and inside(item.bounds, area)
                        and not covered(item.bounds, monitor, masks)]
        else:
            # Window-relative AT-SPI positions can describe a window whose controls
            # lack desktop coordinates. They cannot establish mask or monitor overlap.
            if masks or not inside(self.window.bounds, monitor):
                return []
            area = (0, 0, ww, wh)
            controls = [(item, item.window_bounds) for item in self.controls
                        if item.window_bounds and inside(item.window_bounds, area)]
        # Retain the focused field and current selection even in large documents.
        controls.sort(key=lambda pair: ("focused" not in pair[0].states, "selected" not in pair[0].states))
        return [
            {"name": item.name[:MAX_TARGET], "role": item.role, "states": sorted(item.states),
             "bounds": [round(100 * value) for value in normalized_box(rect, area)]}
            for item, rect in controls[:MAX_LIVE_CONTROLS]
        ]


def _collect(target, root, atspi):
    deadline = monotonic() + MAP_SECONDS
    states = atspi.StateType
    recorded = ("ENABLED", "SENSITIVE", "FOCUSED", "SELECTED", "CHECKED",
                "EXPANDED", "EDITABLE", "PRESSED")
    excluded = (atspi.Role.PASSWORD_TEXT, atspi.Role.TERMINAL)
    controls = []
    visited = 0

    def visit(node, path):
        nonlocal visited
        visited += 1
        if visited > MAX_NODES or len(path) > MAX_DEPTH or monotonic() >= deadline:
            raise TimeoutError
        node.clear_cache()
        status = node.get_state_set()
        if (status.contains(states.DEFUNCT) or not status.contains(states.SHOWING)
                or not status.contains(states.VISIBLE) or node.get_role() in excluded):
            return
        role = node.get_role_name()
        if role in ROLES or role in {"table cell", "list item"}:
            name = node.get_name() or ""
            if not name.isprintable() or len(name) > 160:
                name = ""
            flags = frozenset(flag.lower() for flag in recorded if status.contains(getattr(states, flag)))
            screen_rect = _bounds(node, atspi)
            local_rect = _bounds(node, atspi, atspi.CoordType.WINDOW)
            controls.append(MappedControl(name, role, screen_rect, flags, path, local_rect, node.path))
        for index, child in enumerate(_children(node, deadline)):
            visit(child, path + (index,))

    try:
        visit(root, ())
    except TimeoutError:
        return None
    root.clear_cache()
    if (monotonic() >= deadline or not root.get_state_set().contains(states.ACTIVE)
            or _bounds(root, atspi) != target.bounds):
        return None
    return ApplicationMap(target, tuple(controls), root.get_name() or "")


def snapshot(expected):
    """Read one window without matching by title or crawling other apps' controls."""
    def inspect(target, root, atspi):
        if (target.identity == expected.identity and target.bounds == expected.bounds
                and not target.protected):
            return _collect(target, root, atspi)
        return None

    return inspect_foreground(inspect)
