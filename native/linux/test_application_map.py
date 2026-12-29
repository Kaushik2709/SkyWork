import unittest
from unittest.mock import Mock, patch

import companion  # Add the shared companion modules to the import path.

from application_map import ApplicationMap, MappedControl, snapshot
from desktop_targets import ForegroundTarget
from guide import Point
from vision import VisionError


class ApplicationMapTests(unittest.TestCase):
    window = ForegroundTarget("Sample", 10, ":1.1", "/target", (0, 0, 200, 100))
    monitor = window.bounds
    search = MappedControl("Search", "button", (120, 5, 32, 20), frozenset({"sensitive"}), (0,))

    def test_unique_label_uses_visual_corroboration(self):
        app_map = ApplicationMap(self.window, (self.search,))
        frame = Mock()
        with patch("application_map.resolve", return_value=Point(.68, .15)) as resolve:
            self.assertEqual(app_map.locate(frame, self.monitor, (), "Search button"), (.68, .15))
        resolve.assert_called_once_with([("Search", "button", self.search.bounds)],
                                        frame, self.monitor, (), "Search button")

    def test_duplicate_controls_and_masked_controls_are_blocked(self):
        duplicate = MappedControl("Search", "button", (70, 5, 32, 20), self.search.states, (1,))
        with self.assertRaisesRegex(VisionError, "Multiple matches"):
            ApplicationMap(self.window, (self.search, duplicate)).locate(None, self.monitor, (), "Search button")
        with self.assertRaisesRegex(VisionError, "privacy mask"):
            ApplicationMap(self.window, (self.search,)).locate(
                None, self.monitor, ((.6, 0, .8, .3),), "Search button")

    def test_wayland_zero_screen_coordinates_are_not_used(self):
        button = MappedControl("Search", "button", (0, 0, 32, 20), self.search.states, (0,), self.search.bounds)
        mapped = ApplicationMap(self.window, (button,))
        self.assertFalse(mapped.has_screen_geometry)
        self.assertIsNone(mapped.locate(None, self.monitor, (), "Search button"))
        self.assertEqual(mapped.planning_controls(self.monitor, ()), [
            {"name": "Search", "role": "button", "states": ["sensitive"], "bounds": [60, 5, 76, 25]},
        ])
        self.assertEqual(mapped.planning_controls(self.monitor, ((0, 0, .5, .5),)), [])
        self.assertEqual(mapped.planning_controls((0, 0, 150, 100), ()), [])

    def test_planning_controls_omit_masked_and_off_monitor_labels_and_handles(self):
        private = MappedControl("Private label", "button", (10, 4, 30, 12), self.search.states, (1,))
        offscreen = MappedControl("Off-screen", "entry", (195, 1, 25, 20), self.search.states, (2,))
        visible = MappedControl("Search", "button", self.search.bounds, frozenset({"focused", "enabled"}),
                                (3,), object_path="/control")
        mapped = ApplicationMap(self.window, (private, offscreen, visible), title="Private title")
        self.assertEqual(mapped.planning_controls(self.monitor, ((0, 0, .25, 1),)), [
            {"name": "Search", "role": "button", "states": ["enabled", "focused"], "bounds": [60, 5, 76, 25]},
        ])

    def test_snapshot_does_not_inspect_same_app_different_window(self):
        different = ForegroundTarget("Sample", 10, ":1.1", "/other", self.window.bounds)
        with patch("application_map.inspect_foreground",
                   side_effect=lambda inspect: inspect(different, None, None)), patch("application_map._collect") as collect:
            self.assertIsNone(snapshot(self.window))
        collect.assert_not_called()

    def test_focused_editable_match_requires_unique_ready_control(self):
        focused = MappedControl("Find", "entry", (10, 10, 80, 20),
                                frozenset({"focused", "editable", "sensitive"}), (0,))
        unfocused = MappedControl("Search", "entry", (10, 40, 80, 20),
                                  frozenset({"editable", "sensitive"}), (1,))
        read_only = MappedControl("Title", "entry", (10, 70, 80, 20),
                                  frozenset({"focused", "sensitive"}), (2,))
        mapped = ApplicationMap(self.window, (focused, unfocused, read_only))
        self.assertTrue(mapped.focused_editable_match("Find"))
        self.assertFalse(mapped.focused_editable_match("Search"))
        self.assertFalse(mapped.focused_editable_match("Title"))
        duplicate = MappedControl("Find", "entry", (100, 10, 80, 20),
                                  frozenset({"editable", "sensitive"}), (3,))
        self.assertFalse(ApplicationMap(self.window, (focused, duplicate)).focused_editable_match("Find"))
