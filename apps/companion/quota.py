"""Cross-worker cloud request counts and per-model cooldowns. No content or keys."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import time

from vision import VisionError


class Usage:
    def __init__(self, path=None, *, automatic=False):
        self.automatic = automatic
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        self.path = path or base / "desktop-assistant" / "usage.sqlite3"

    def update(self, model, status=None, raw=b"", retry_after=0):
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=.5)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE IF NOT EXISTS usage (
                    model TEXT PRIMARY KEY, attempts INTEGER DEFAULT 0,
                    tokens INTEGER DEFAULT 0, limited INTEGER DEFAULT 0,
                    resume INTEGER DEFAULT 0)""")
                db.execute("INSERT OR IGNORE INTO usage(model) VALUES (?)", (model,))
                now = int(time.time())
                if status is None:
                    resume, = db.execute("SELECT resume FROM usage WHERE model=?", (model,)).fetchone()
                    # Positive deadlines indicate quota, negative ones service backoff.
                    if now < abs(resume):
                        return resume - now if resume > 0 else resume + now
                    if self.automatic:
                        # Serialize reservations across simultaneous workers and model changes.
                        db.execute("CREATE TABLE IF NOT EXISTS follow_calls (started REAL NOT NULL)")
                        stamp = time.time()
                        db.execute("DELETE FROM follow_calls WHERE started <= ?", (stamp - 60,))
                        if db.execute("SELECT count(*) FROM follow_calls").fetchone()[0] >= 2:
                            raise VisionError("Follow limit · use Enter or wait for changes")
                        db.execute("INSERT INTO follow_calls VALUES (?)", (stamp,))
                    db.execute("UPDATE usage SET attempts=attempts+1 WHERE model=?", (model,))
                    return 0
                tokens = 0
                if status == 200:
                    try:
                        payload = json.loads(raw)
                        count = (payload["usageMetadata"]["totalTokenCount"] if "usageMetadata" in payload
                                 else payload["usage"]["total_tokens"])
                        if type(count) is int and 0 <= count <= 100000000:
                            tokens = count
                    except (KeyError, TypeError, ValueError, RecursionError):
                        pass
                delay = 0
                if status in (429, 503):
                    delay = min(86400, retry_after or (60 if status == 429 else 5))
                db.execute("""UPDATE usage SET tokens=tokens+?, limited=limited+?,
                           resume=CASE WHEN abs(resume) < ? THEN ? ELSE resume END WHERE model=?""",
                           (tokens, int(status == 429), now+delay, -(now+delay) if status == 503 else now+delay, model))
        except (OSError, sqlite3.Error):
            raise VisionError("cloud usage storage unavailable") from None


if __name__ == "__main__":
    usage = Usage()
    if usage.path.exists():
        with closing(sqlite3.connect(usage.path)) as db:
            for model, attempts, tokens, limited, resume in db.execute("SELECT * FROM usage"):
                print(model, attempts, "attempts,", tokens, "reported tokens,", limited,
                      "quota responses,", max(0, abs(resume)-int(time.time())), "seconds remaining")
    else:
        print("No recorded cloud requests")
