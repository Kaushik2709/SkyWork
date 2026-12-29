"""Platform-neutral layout for logical desktop rectangles."""
from typing import TypeAlias

Rect: TypeAlias = tuple[int, int, int, int]


def intersects(a: Rect, b: Rect) -> bool:
    x, y, w, h = a
    u, v, p, q = b
    return x < u+p and u < x+w and y < v+q and v < y+h


def clamp_panel(panel: Rect, workarea: Rect) -> Rect:
    x, y, w, h = panel
    left, top, width, height = workarea
    return (min(max(x, left), left+max(0, width-w)),
            min(max(y, top), top+max(0, height-h)), w, h)


def restore_position(panel: Rect, workareas: list[Rect]) -> Rect:
    if not workareas:
        return panel
    x, y, _, _ = panel
    choices = [clamp_panel(panel, area) for area in workareas]
    return min(choices, key=lambda p: (p[0]-x)**2+(p[1]-y)**2)


def avoid_target(panel: Rect, target: Rect, workareas: list[Rect]) -> Rect:
    if not intersects(panel, target):
        return panel
    x, y, w, h = panel
    choices = []
    for left, top, width, height in workareas:
        if w > width or h > height:
            continue
        tx, ty, tw, th = target
        # Prefer the shortest move that clears the target. Corner positions
        # remain candidates when a small screen cannot fit the panel nearby.
        for cx, cy in ((tx-w, y), (tx+tw, y), (x, ty-h), (x, ty+th),
                       (left, top), (left+width-w, top),
                       (left, top+height-h), (left+width-w, top+height-h)):
            candidate = clamp_panel((cx, cy, w, h), (left, top, width, height))
            if not intersects(candidate, target):
                choices.append(candidate)
    return min(choices, key=lambda p: (p[0]-x)**2+(p[1]-y)**2, default=panel)
