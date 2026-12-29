"""Guide-only adapter contracts for native shells. Coordinates are source-relative."""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, TypeAlias

from PIL import Image
from guide import Point

# Keep the wire limits in sync with guide-coordinator.
MAX_EDGE = 4096
MAX_PIXELS = 3840 * 2160


def valid_size(width, height):
    return (type(width) is int and type(height) is int
            and 0 < width <= MAX_EDGE and 0 < height <= MAX_EDGE
            and width * height <= MAX_PIXELS)


def window_scope_size(properties, source_size, frame_size):
    """Return a logical window size only if the stream scales proportionally."""
    if properties.get("source_type") != 2:
        return None
    size = properties.get("size", source_size or frame_size)
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(value) is not int or not 0 < value <= 8192 for value in size)):
        return None
    if abs(size[0]/size[1] - frame_size[0]/frame_size[1]) >= .01:
        return None
    return tuple(size)


MonitorArea: TypeAlias = tuple[int, int, int, int]
PrivacyRegion: TypeAlias = tuple[float, float, float, float]
FrameProperties: TypeAlias = Mapping[str, object]


@dataclass(frozen=True)
class CaptureCapabilities:
    version: int
    monitor: bool
    window: bool


class CaptureAdapter(Protocol):
    """Request capture locally, discard outdated frames and revoke capture."""

    capabilities: CaptureCapabilities | None
    dimensions: tuple[int, int] | None

    def start(self, window_only: bool = False) -> None: ...
    def invalidate(self) -> None: ...
    def close(self) -> None: ...


class GuideSurface(Protocol):
    """Match a shared source to an overlay when its geometry can be established."""

    engine: str | None
    masks: Sequence[PrivacyRegion]

    def match_monitor(self, props: FrameProperties, size: tuple[int, int]) -> MonitorArea | None: ...
    def needs_concealment(self, area: MonitorArea | None, size: tuple[int, int],
                          point: Point | None = None) -> bool: ...
    def hide_for_capture(self) -> bool: ...
    def capture_is_clear(self) -> bool: ...
    def restore_after_capture(self) -> None: ...
    def mask_panel(self, frame: Image.Image, area: MonitorArea | None) -> list[PrivacyRegion]: ...
    def offer_retry(self, question: str) -> None: ...
    def sharing(self, message: str) -> None: ...
    def clear_hint(self) -> None: ...
    def found(self, frame: Image.Image, point: Point, area: MonitorArea | None) -> None: ...
    def stop(self, message: str | None = None) -> None: ...
