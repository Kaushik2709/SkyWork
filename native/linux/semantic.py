"""Read-only AT-SPI guidance for a matched monitor or explicitly paired window.

Window pairing is a separate user grant with visible title and size checks. A visible label in the masked image
must corroborate the accessible control before returning a point.
"""
import math
import os
import re
import time

from guide import Point
from spatial import split_query
from vision import SEARCH_INPUT_REQUESTS, TextLocator, VisionError, target_words

ENGINE = "AT-SPI"
ROLE_WORDS = {
    "button": {"button", "push button", "toggle button", "push button menu"},
    "switch": {"toggle button", "switch"},
    "slider": {"slider"},
    "tab": {"page tab"},
    "menu": {"menu", "menu item", "check menu item", "radio menu item"},
    "checkbox": {"check box", "check menu item"},
    "field": {"entry", "text", "search box", "spin button"},
    "dropdown": {"combo box"},
    "link": {"link"},
    "label": {"label", "static", "heading"},
    "text": {"label", "static", "heading", "text"},
}
ROLES = set().union(*ROLE_WORDS.values())


def query(question):
    words = target_words(question)
    if tuple(words) in SEARCH_INPUT_REQUESTS:
        return ["search"], ROLE_WORDS["field"]
    for suffix, role in ((["search", "box"], "field"), (["input", "field"], "field"),
                         (["text", "box"], "field"), (["check", "box"], "checkbox"),
                         (["drop", "down"], "dropdown"), (["menu", "item"], "menu")):
        if words[-2:] == suffix:
            words = words[:-2] + (["search"] if suffix[0] == "search" else []) + [role]
            break
    kind = None
    if len(words) > 1 and words[-1] in ROLE_WORDS:
        kind = words.pop()
    elif len(words) > 1 and words[0] in {"label", "text"}:
        kind = words.pop(0)
    return words, ROLE_WORDS.get(kind, ROLES)


def control_match(name, role, words, roles, search_input):
    if role not in roles:
        return False
    label = re.findall(r"\w+", name.casefold())
    if search_input:
        if not label:
            return False
        if role == "search box":
            return True
        if role in {"entry", "text"} and label[0] in {"search", "find", "filter"}:
            return True
    if label == words:
        return True
    # Some toolkits include the control type in the accessible name.
    label_words, label_roles = query(name)
    return label_words == words and role in label_roles


def inside(inner, outer):
    x, y, w, h = inner
    left, top, width, height = outer
    return w > 0 and h > 0 and left <= x and top <= y and x+w <= left+width and y+h <= top+height


def intersects(a, b):
    x, y, w, h = a
    l, t, u, v = b
    return x < l+u and l < x+w and y < t+v and t < y+h


def normalized_box(rect, area):
    x, y, w, h = rect
    left, top, width, height = area
    return ((x-left)/width, (y-top)/height, (x+w-left)/width, (y+h-top)/height)


def covered(rect, area, masks):
    l,t,r,b = normalized_box(rect, area)
    return any(l < mr and ml < r and t < mb and mt < b for ml,mt,mr,mb in masks)


def resolve(candidates, frame, area, masks, question, locator=None):
    requested = target_words(question)
    _, direction, _ = split_query(requested)
    words, roles = query(question)
    if not words or direction:
        return None
    search_input = tuple(requested) in SEARCH_INPUT_REQUESTS
    matches = [(name, rect) for name, role, rect in candidates
               if control_match(name, role, words, roles, search_input)
               and inside(rect, area) and not covered(rect, area, masks)]
    if len(matches) != 1:
        return None
    name, rect = matches.pop()
    l,t,r,b = normalized_box(rect, area)
    crop = frame.crop((math.floor(l*frame.width), math.floor(t*frame.height),
                       math.ceil(r*frame.width), math.ceil(b*frame.height)))
    try:
        # A control that tightly encloses the glyphs needs an OCR margin.
        from PIL import ImageOps
        crop = ImageOps.expand(crop, border=8, fill=crop.getpixel((0, 0)))
        (locator or TextLocator(timeout=2)).locate(crop, name)
    except VisionError:
        return None
    return Point((l+r)/2, (t+b)/2)


def paired_window(windows, area, bounds):
    # Never inspect descendants to break a tie between top-level titles.
    if len(windows) != 1 or bounds(windows[0]) != area:
        return None
    return windows[0]


def candidates_from_desktop(area, masks, question, title=None):
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    Atspi.set_timeout(180, 180)
    deadline = time.monotonic() + 2.5
    remaining = 600
    words, roles = query(question)
    search_input = tuple(target_words(question)) in SEARCH_INPUT_REQUESTS

    def children(node, application=False):
        nonlocal remaining
        count = node.get_child_count()
        if count < 0 and application:
            return
        if count < 0 or count > remaining:
            raise TimeoutError
        for index in range(count):
            if time.monotonic() > deadline or remaining <= 0:
                raise TimeoutError
            remaining -= 1
            child = node.get_child_at_index(index)
            if child is not None:
                yield child

    def showing(node):
        states = node.get_state_set()
        return states.contains(Atspi.StateType.SHOWING) and states.contains(Atspi.StateType.VISIBLE)

    def bounds(node):
        component = node.get_component_iface()
        if component is None:
            return None
        rect = component.get_extents(Atspi.CoordType.WINDOW if title else Atspi.CoordType.SCREEN)
        return (rect.x, rect.y, rect.width, rect.height)

    windows = []
    for app in children(Atspi.get_desktop(0)):
        if app.get_process_id() == os.getppid():
            continue
        for window in children(app, application=True):
            if window.get_role() not in (Atspi.Role.FRAME, Atspi.Role.DIALOG, Atspi.Role.WINDOW):
                continue
            if showing(window):
                if title:
                    if window.get_name() == title:
                        windows.append(window)
                    continue
                rect = bounds(window)
                if rect and rect[2] > 0 and rect[3] > 0 and intersects(rect, area):
                    windows.append((window, rect, window.get_state_set().contains(Atspi.StateType.ACTIVE)))

    if title:
        selected = paired_window(windows, area, bounds)
        if selected is None:
            return []
        windows = [(selected, area, True)]

    def visit(node, window_rect, others, depth=0):
        if depth > 24 or time.monotonic() > deadline:
            raise TimeoutError
        if not showing(node) or node.get_role() == Atspi.Role.PASSWORD_TEXT:
            return
        role = node.get_role_name()
        if role in roles:
            rect = bounds(node)
            if (rect and inside(rect, window_rect) and inside(rect, area)
                    and not covered(rect, area, masks)
                    and not any(intersects(rect, other) for other in others)):
                name = node.get_name()
                if name and len(name) <= 160 and control_match(name, role, words, roles, search_input):
                    yield name, role, rect
        for child in children(node):
            yield from visit(child, window_rect, others, depth+1)

    result = []
    for index, (window, rect, active) in enumerate(windows):
        if inside(rect, area):
            others = [other for i, (_, other, _) in enumerate(windows) if i != index] if not active else []
            result.extend(visit(window, rect, others))
    if title and (selected.get_name() != title or bounds(selected) != area or not showing(selected)):
        return []
    return result


def padded_window(frame, area):
    """Recognize top-left 1x content only when the rest of the canvas is black.

    This is only a geometry proposal. The accessible window must independently
    match the exact title and dimensions before we enumerate any controls.
    """
    if area != [0, 0, *frame.size]:
        return None
    bounds = frame.getbbox()
    if not bounds or bounds[:2] != (0, 0):
        return None
    width, height = bounds[2:]
    if width < 100 or height < 80 or (width, height) == frame.size:
        return None
    return bounds


def locate(frame, question, scope):
    if not isinstance(scope, dict) or set(scope) not in ({"area", "masks"}, {"title", "masks"}, {"title", "masks", "size"}):
        return None
    title = scope.get("title")
    if "title" in scope and (not isinstance(title, str) or not 4 <= len(title) <= 120
                             or not title.isprintable() or not re.search(r"\w{3}", title)):
        return None
    logical = scope.get("size", list(frame.size))
    if not isinstance(logical, list) or len(logical) != 2:
        return None
    area, masks = scope.get("area", [0, 0, *logical]), scope["masks"]
    if (not isinstance(area, list) or len(area) != 4
            or any(type(v) is not int or abs(v) > 65536 for v in area)
            or min(area[2:]) <= 0 or abs(frame.width/frame.height - area[2]/area[3]) >= .01
            or not isinstance(masks, list) or len(masks) > 128):
        return None
    if any(not isinstance(mask, list) or len(mask) != 4
           or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in mask)
           or mask[0] >= mask[2] or mask[1] >= mask[3] for mask in masks):
        return None
    try:
        if title:
            # Match the complete title literally before walking any child controls.
            header = frame.crop((0, 0, frame.width, min(round(100*frame.height/area[3]), frame.height//4)))
            TextLocator(timeout=2).locate(header, title, literal=True)
            candidates = candidates_from_desktop(tuple(area), masks, question, title)
            if not candidates:
                content = padded_window(frame, area)
                if content:
                    # Keep masks and output normalized to the original canvas.
                    # Only the traversal scope is reduced to the validated window.
                    sx, sy = content[2]/frame.width, content[3]/frame.height
                    local_masks = [(l/sx, t/sy, min(r/sx, 1), min(b/sy, 1))
                                   for l,t,r,b in masks if l < sx and t < sy]
                    candidates = candidates_from_desktop(content, local_masks, question, title)
        else:
            candidates = candidates_from_desktop(area, masks, question)
        return resolve(candidates, frame, area, masks, question)
    except Exception:
        # Bus unavailable, toolkit unsupported or bounded traversal exhausted.
        return None
