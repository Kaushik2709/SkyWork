"""Local change detection for one explicitly followed target on a masked source."""
from enum import Enum, auto

from PIL import Image, ImageChops

from vision import target_patch


class Update(Enum):
    QUIET = auto()
    REFRESH = auto()
    LOST = auto()
    SEARCH = auto()


def overview(frame):
    # Preserve aspect ratio and cap the retained scene at 320 by 320.
    factor = max(1, (max(frame.size) + 319) // 320)
    return frame.reduce(factor)


def changed_region(before, after):
    """Return significant changed pixels' bounds in overview coordinates."""
    if before.size != after.size:
        return (0, 0, *after.size)
    diff = ImageChops.difference(before, after)
    red, green, blue = diff.split()
    peak = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    mask = peak.point(lambda value: 255 if value >= 22 else 0)
    return mask.getbbox() if mask.histogram()[255] >= 6 else None


def scene_changed(before, after):
    if before.size != after.size:
        return True
    diff = ImageChops.difference(before, after).convert("L")
    return sum(diff.histogram()[30:]) > .15 * diff.width * diff.height


class Observation:
    """Keep one overview and one full-resolution target patch. Times are monotonic."""
    def __init__(self):
        self.scene = None
        self.patch = None
        self.point = None
        self.dirty_since = None
        self.next_sample = 0
        self.next_lookup = 0

    def remember(self, frame, point=None):
        self.scene = overview(frame)
        self.point = point
        self.patch = frame.crop(target_patch(frame.size, point)) if point else None
        self.dirty_since = None

    def invalidate(self, frame, now):
        self.remember(frame)
        self.dirty_since = now
        self.next_sample = now

    def observe(self, frame, now):
        current = overview(frame)
        region = changed_region(self.scene, current) if self.scene else None
        self.next_sample = now + (.22 if not region and self.dirty_since is None else .10)
        if self.point:
            patch = frame.crop(target_patch(frame.size, self.point))
            if changed_region(self.patch, patch) or (region and scene_changed(self.scene, current)):
                self.invalidate(frame, now)
                return Update.LOST
            if region:
                self.scene = current
                return Update.REFRESH
            return Update.QUIET
        if self.scene is None or region:
            self.scene = current
            self.dirty_since = now
        if (self.dirty_since is not None and now - self.dirty_since >= .22
                and now >= self.next_lookup):
            self.dirty_since = None
            self.next_lookup = now + 1.0
            return Update.SEARCH
        return Update.QUIET
