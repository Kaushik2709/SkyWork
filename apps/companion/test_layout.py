import unittest

from layout import avoid_target, clamp_panel, intersects, restore_position


class LayoutTests(unittest.TestCase):
    def test_other_monitor_and_negative_positions(self):
        monitors = [(-1280, 0, 1280, 720), (0, 0, 1920, 1080)]
        panel = (-700, 15, 372, 95)
        target = (-680, 40, 70, 70)
        moved = avoid_target(panel, target, monitors)
        self.assertFalse(intersects(moved, target))
        self.assertIn(moved, [clamp_panel(moved, area) for area in monitors])

    def test_restores_position_inside_available_monitor(self):
        self.assertEqual(restore_position((-900, -300, 372, 95), [(0, 24, 800, 600)]),
                         (0, 24, 372, 95))
        self.assertEqual(restore_position((900, 650, 372, 95), [(0, 24, 800, 600)]),
                         (428, 529, 372, 95))

    def test_shortest_clear_move(self):
        panel = (700, 43, 380, 96)
        target = (850, 55, 72, 72)
        self.assertEqual(avoid_target(panel, target, [(0, 0, 1920, 1080)]),
                         (700, 127, 380, 96))

    def test_no_move_when_unobstructed_or_no_space(self):
        panel = (40, 40, 100, 100)
        self.assertEqual(avoid_target(panel, (300, 300, 30, 30), [(0, 0, 500, 500)]), panel)
        self.assertEqual(avoid_target(panel, (0, 0, 100, 100), [(0, 0, 100, 100)]), panel)
