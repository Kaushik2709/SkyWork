"""Portable visual guidance. No native UI, credentials, networking or input dispatch."""
from dataclasses import dataclass
from math import isfinite
import re
from typing import Protocol


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    def __post_init__(self):
        if any(type(v) not in (float, int) or not 0 <= v < 1 or not isfinite(v)
               for v in (self.x, self.y)):
            raise ValueError("Expected a point inside the selected surface")


@dataclass(frozen=True)
class Guide:
    label: str
    points: tuple[Point, ...]

    def __post_init__(self):
        if not isinstance(self.label, str) or not 1 <= len(self.label) <= 32 or not self.label.isprintable():
            raise ValueError("Invalid guide label")
        if type(self.points) is not tuple or not 1 <= len(self.points) <= 8 or not all(
            isinstance(p, Point) for p in self.points
        ):
            raise ValueError("Expected one to eight points")


class GuideSource(Protocol):
    """Synchronous local source. Future remote workers must deliver results asynchronously."""
    def resolve(self, text: str) -> Guide: ...


class LocalGuide:
    locations = {
        "center": Point(.5, .5),
        "top": Point(.5, .25),
        "bottom": Point(.5, .85),
        "left": Point(.12, .5),
        "right": Point(.88, .5),
        "top left": Point(.12, .22),
        "top right": Point(.88, .22),
        "bottom left": Point(.12, .85),
        "bottom right": Point(.88, .85),
    }

    def resolve(self, text: str) -> Guide:
        key = " ".join(text.lower().split()).strip(".")
        key = re.sub(r"^(?:point|move)(?: the cursor)?(?: (?:to|at))? (?:the )?", "", key)
        key = key.removesuffix(" corner").replace("centre", "center")
        if key in ("tour", "corners"):
            return Guide("Corners", tuple(self.locations[name] for name in (
                "top left", "top right", "bottom right", "bottom left", "center"
            )))
        if key in self.locations:
            return Guide(key.title(), (self.locations[key],))
        match = re.fullmatch(r"([0-9]{1,2})%? *, *([0-9]{1,2})%?", key)
        if match:
            x, y = map(int, match.groups())
            return Guide(f"{x}%, {y}%", (Point(x / 100, y / 100),))
        raise ValueError("Try “top right”, “tour” or “35, 60”")


class Playback:
    """Use elapsed monotonic time so a stalled renderer skips frames without queuing."""
    def __init__(self, guide: Guide, started: float, reduced: bool):
        self.guide = guide
        self.started = started
        self.reduced = reduced

    def sample(self, now: float) -> Point | None:
        elapsed = max(0.0, now - self.started)
        points = self.guide.points
        step = 1.32
        if elapsed >= (len(points) - 1) * step + 3.0:
            return None
        index = min(int(elapsed / step), len(points) - 1)
        end = points[index]
        if self.reduced:
            return end
        start = points[index - 1] if index else Point(.5, .18)
        t = min(1.0, (elapsed - index * step) / .68)
        ease = t * t * (3 - 2 * t)
        return Point(start.x + (end.x - start.x) * ease, start.y + (end.y - start.y) * ease)


def pixel(point: Point, width: int, height: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        raise ValueError("Surface unavailable")
    return int(point.x * width), int(point.y * height)
