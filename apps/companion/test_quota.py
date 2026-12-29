import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from nvidia_vision import DEFAULTS, NvidiaLocator
from quota import Usage


class QuotaTests(unittest.TestCase):
    @patch("quota.time.time")
    @patch("nvidia_vision.request")
    def test_workers_share_cooldown_and_meter(self, send, now):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            now.return_value = 1000
            payload = json.dumps({"usage": {"total_tokens": 45}}).encode()
            send.side_effect = [(429, b"32"), (200, payload), (200, b"{}")]
            def attempt(model):
                return NvidiaLocator(DEFAULTS, lambda: "", Usage(path)).send(model, "fixture", b"", 5)
            self.assertEqual(attempt(DEFAULTS[0])[0], 429)
            now.return_value = 1010
            self.assertEqual(attempt(DEFAULTS[0]), (429, b"22"))
            self.assertEqual(attempt("fixture-other")[0], 200)
            now.return_value = 1032
            self.assertEqual(attempt(DEFAULTS[0])[0], 200)
            self.assertEqual(send.call_count, 3)
            db = sqlite3.connect(path)
            try:
                self.assertEqual(db.execute("SELECT sum(attempts), sum(tokens), sum(limited) FROM usage").fetchone(),
                                 (3, 45, 1))
            finally:
                db.close()

    @patch("quota.time.time", return_value=1000)
    @patch("nvidia_vision.request", return_value=(503, b""))
    def test_busy_is_distinct_from_quota(self, send, now):
        with tempfile.TemporaryDirectory() as directory:
            locator = NvidiaLocator(DEFAULTS, lambda: "", Usage(Path(directory) / "usage.db"))
            for _ in range(2):
                self.assertEqual(locator.send(DEFAULTS[0], "fixture", b"", 5)[0], 503)
            send.assert_called_once()
