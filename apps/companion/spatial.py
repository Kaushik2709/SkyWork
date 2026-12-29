"""Resolve a visible phrase and optional spatial qualifier in OCR pixel space."""
from dataclasses import dataclass
from guide import Point


@dataclass(frozen=True)
class Box:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def x(self):
        return (self.left + self.right) / 2

    @property
    def y(self):
        return (self.top + self.bottom) / 2

    def point(self, size):
        return Point(self.x / size[0], self.y / size[1])


RELATIONS = (("to the right of", "right"), ("to the left of", "left"),
             ("right of", "right"), ("left of", "left"),
             ("above", "above"), ("below", "below"), ("under", "below"),
             ("next to", "near"), ("beside", "near"), ("near", "near"))
EXTREMES = {"leftmost": ("x", 1), "rightmost": ("x", -1),
            "topmost": ("y", 1), "bottommost": ("y", -1)}


def split_query(words):
    for phrase, direction in RELATIONS:
        tokens = phrase.split()
        for i in range(1, len(words) - len(tokens)):
            if words[i:i+len(tokens)] == tokens:
                anchor = words[i+len(tokens):]
                if anchor[0] == "the":
                    anchor = anchor[1:]
                if anchor:
                    return words[:i], direction, anchor
    if len(words) > 1 and words[0] in EXTREMES:
        return words[1:], words[0], []
    return words, None, []


def distance(box, ref, direction):
    if box == ref:
        return None
    if direction == "near":
        return (box.x-ref.x)**2 + (box.y-ref.y)**2
    vertical = direction in ("above", "below")
    if direction in ("above", "left"):
        box, ref = ref, box
    if vertical:
        gap = box.top-ref.bottom
        offset = max(box.left-ref.right, ref.left-box.right, 0)
        tolerance = max(16, ref.right-ref.left, box.right-box.left)
    else:
        gap = box.left-ref.right
        offset = max(box.top-ref.bottom, ref.top-box.bottom, 0)
        tolerance = max(8, ref.bottom-ref.top, box.bottom-box.top)
    if gap < 0 or offset > tolerance:
        return None
    return gap**2 + 4*offset**2


def narrow(matches, direction, anchors):
    if direction in EXTREMES:
        axis, sign = EXTREMES[direction]
        scores = {b: sign*getattr(b, axis) for b in matches}
        tolerance = 5
    elif direction:
        if len(anchors) != 1:
            return set()
        ref = next(iter(anchors))
        scores = {b: d for b in matches if (d := distance(b, ref, direction)) is not None}
        tolerance = max(25, min(scores.values(), default=0)*.15)
    else:
        return matches
    best = min(scores.values(), default=0)
    return {b for b, score in scores.items() if score <= best+tolerance}
