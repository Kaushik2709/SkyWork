"""Geometry checks for the click-through desktop cursor."""

import unittest

import companion  # Initialize the GTK and portable module imports.
from agent_cursor import CursorPath, hotspot
from guide import Point


class CursorPathTests(unittest.TestCase):
    def test_motion_uses_exact_hotspots_and_curves_between_them(self):
        start = hotspot(Point(0, .2), 800, 600)
        end = hotspot(Point(.999, .2), 800, 600)
        path = CursorPath.between(start, end, 800, 600, "balanced")
        first, first_heading = path.sample(0)
        middle, _ = path.sample(.5)
        last, last_heading = path.sample(1)
        self.assertEqual(first, start)
        self.assertEqual(last, end)
        self.assertGreater(middle[1], start[1])
        self.assertGreater(first_heading, 0)
        self.assertLess(last_heading, 0)
        early, _ = path.sample(.1)
        accelerating, _ = path.sample(.2)
        decelerating, _ = path.sample(.8)
        late, _ = path.sample(.9)
        self.assertGreater(accelerating[0] - early[0], early[0] - first[0])
        self.assertGreater(late[0] - decelerating[0], last[0] - late[0])

    def test_edge_paths_stay_on_the_monitor(self):
        path = CursorPath.between((0, 10), (95, 99), 100, 100, "balanced")
        for frame in range(21):
            (x, y), _ = path.sample(frame / 20)
            self.assertTrue(0 <= x < 100 and 0 <= y < 100)

    def test_pacing_changes_with_distance_and_speed(self):
        durations = [CursorPath.between((0, 0), (300, 0), 800, 600, speed).duration
                     for speed in ("fast", "balanced", "deliberate")]
        fast, balanced, deliberate = durations
        self.assertLess(fast, balanced)
        self.assertLess(balanced, deliberate)
        short = CursorPath.between((0, 0), (20, 0), 800, 600, "balanced")
        stationary = CursorPath.between((0, 0), (0, 0), 800, 600, "balanced")
        self.assertLess(short.duration, balanced)
        self.assertEqual(stationary.duration, 0)
