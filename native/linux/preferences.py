"""Persist only local presentation preferences. Never store questions or secrets."""
from dataclasses import dataclass
from contextlib import suppress
import json
import os
from pathlib import Path
import tempfile


@dataclass
class Preferences:
    path: Path
    reduced_motion: bool | None = None
    position: tuple[int, int] | None = None
    cursor_speed: str = "balanced"

    @classmethod
    def load(cls, path=None):
        if path is None:
            config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
            path = config / "desktop-assistant" / "interface.json"
        result = cls(Path(path))
        try:
            with result.path.open("rb") as stream:
                raw = stream.read(4097)
            if len(raw) > 4096:
                return result
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("version") != 1:
                return result
            motion, pos = data.get("reduced_motion"), data.get("position")
            if data.get("cursor_speed") in ("deliberate", "balanced", "fast"):
                result.cursor_speed = data["cursor_speed"]
            if type(motion) is bool:
                result.reduced_motion = motion
            if (isinstance(pos, list) and len(pos) == 2 and
                    all(type(v) is int and -100000 <= v <= 100000 for v in pos)):
                result.position = tuple(pos)
        except (OSError, ValueError, RecursionError):
            pass
        return result

    def save(self):
        temp = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as stream:
                temp = Path(stream.name)
                json.dump({"version": 1, "reduced_motion": self.reduced_motion,
                           "position": self.position, "cursor_speed": self.cursor_speed}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(self.path)
        except OSError:
            if temp:
                with suppress(OSError):
                    temp.unlink(missing_ok=True)
            return False
        return True
