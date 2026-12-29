import unittest
from guide import Guide, LocalGuide, Playback, Point, pixel


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.source = LocalGuide()

    def test_local_intents(self):
        for command in ("top right", "Point to the top right corner.", "move the cursor to top right"):
            self.assertEqual(self.source.resolve(command).points, (Point(.88, .22),))
        self.assertEqual(self.source.resolve("35%, 60%").points, (Point(.35, .60),))

    def test_invalid_proposals(self):
        for x in (-.1, 1, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                Point(x, .2)
        for cmd in ("100,10", "click", "open a browser", "-1, 50", "center; run"):
            with self.assertRaises(ValueError):
                self.source.resolve(cmd)
        for points in ((), (Point(.1, .1),) * 9, ("wrong type",)):
            with self.assertRaises(ValueError):
                Guide("Invalid", points)

    def test_motion_and_stalled_clock(self):
        tour = Playback(self.source.resolve("tour"), 10, False)
        self.assertEqual(tour.sample(10), Point(.5, .18))
        self.assertEqual(tour.sample(11), Point(.12, .22))
        self.assertEqual(tour.sample(17), Point(.5, .5))
        self.assertIsNone(tour.sample(24))

    def test_reduced_motion(self):
        playback = Playback(self.source.resolve("left"), 3, True)
        self.assertEqual(playback.sample(3), Point(.12, .5))
        self.assertIsNone(playback.sample(6))

    def test_geometry(self):
        self.assertEqual(pixel(Point(.5, .5), 1600, 900), (800, 450))
        self.assertEqual(pixel(Point(.999, .999), 100, 50), (99, 49))
        with self.assertRaises(ValueError):
            pixel(Point(.2, .2), 0, 500)
