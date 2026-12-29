from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "native/linux"))
from preferences import Preferences


class PreferencesTests(unittest.TestCase):
    def test_roundtrip_and_corrupt_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config" / "interface.json"
            prefs = Preferences.load(path)
            self.assertIsNone(prefs.position)
            self.assertIsNone(prefs.reduced_motion)
            prefs.position = (-1280, 44)
            prefs.reduced_motion = True
            self.assertTrue(prefs.save())
            self.assertEqual(Preferences.load(path), prefs)
            path.write_text('{"version":1,"position":[false,1],"reduced_motion":"no"}')
            invalid = Preferences.load(path)
            self.assertIsNone(invalid.position)
            self.assertIsNone(invalid.reduced_motion)
            path.write_text("{")
            self.assertIsNone(Preferences.load(path).position)
            path.write_text(' ' * 4097)
            self.assertIsNone(Preferences.load(path).position)
