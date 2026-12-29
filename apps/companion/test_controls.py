"""Geometry and ambiguity tests without a provider or OCR executable."""
import io
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
from controls import field_center, locate_local
from guide import Point
from locate_worker import run
from vision import MissingLabel, VisionError, match_tsv


def rows(*labels):
    return "header\n" + "".join(
        f"5\t1\t1\t1\t{i}\t1\t{x}\t{y}\t40\t14\t94\t{name}\n"
        for i, (name, x, y) in enumerate(labels))


class RelativeTests(unittest.TestCase):
    def setUp(self):
        self.labels = rows(("Edit", 10, 50), ("Music", 100, 50), ("Edit", 200, 50),
                           ("Edit", 100, 10), ("Edit", 100, 90))

    def test_anchor_directions(self):
        for relation, x, y in (("to the left of", 30, 57), ("right of", 220, 57),
                               ("above", 120, 17), ("under", 120, 97)):
            point = match_tsv(self.labels, f"Find the Edit button {relation} Music", (300, 120))
            self.assertEqual(point, Point(x/300, y/120))

    def test_extreme_and_tie(self):
        self.assertEqual(match_tsv(self.labels, "leftmost Edit", (300, 120)), Point(.1, 57/120))
        with self.assertRaisesRegex(VisionError, "Multiple"):
            match_tsv(self.labels, "Edit near Music", (300, 120))

    def test_missing_duplicate_and_wrong_side_reference(self):
        for data, query in [(self.labels, "Edit under Store"),
                            (self.labels, "Music above Edit"),
                            (rows(("Edit", 10, 20), ("Save", 70, 20)), "Edit right of Save")]:
            with self.assertRaises(VisionError):
                match_tsv(data, query, (300, 120))

    def test_literal_corroboration_never_applies_spatial_parsing(self):
        with self.assertRaises(MissingLabel):
            match_tsv(self.labels, "Edit below Music", (300, 120), literal=True)

    def test_outside_frame_is_not_a_hit(self):
        with self.assertRaises(MissingLabel):
            match_tsv(rows(("Save", 280, 20)), "Save", (300, 120))


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGB", (400, 200), "white")
        self.draw = ImageDraw.Draw(self.frame)

    def cross(self, x):
        self.draw.line((x-12, 88, x+12, 112), "black", 4)
        self.draw.line((x-12, 112, x+12, 88), "black", 4)

    def test_no_field_guess_from_label_alone(self):
        with self.assertRaises(MissingLabel):
            field_center(self.frame, Point(.25, .5))

    def test_placeholder_and_stacked_input(self):
        self.draw.rounded_rectangle((50, 80, 310, 120), 8, outline="gray", width=2)
        for y in (.5, .3):
            result = field_center(self.frame, Point(.25, y))
            self.assertAlmostEqual(result.x, .45, delta=.01)
            self.assertAlmostEqual(result.y, .5, delta=.01)

    @patch("controls.TextLocator.locate", side_effect=MissingLabel())
    def test_unlabelled_search_requires_enclosing_field(self, _):
        self.draw.ellipse((72, 88, 90, 106), outline="#455566", width=3)
        self.draw.line((87, 103, 97, 113), fill="#455566", width=3)
        with self.assertRaises(MissingLabel):
            locate_local(self.frame, "Find the search field")
        self.draw.rounded_rectangle((50, 70, 350, 130), 12, outline="#8695ad")
        point = locate_local(self.frame, "Find the search field")
        self.assertAlmostEqual(point.x, .5, delta=.01)
        self.assertAlmostEqual(point.y, .5, delta=.01)

    def test_duplicate_icon_requires_qualifier(self):
        self.cross(60)
        self.cross(330)
        with self.assertRaisesRegex(VisionError, "Multiple"):
            locate_local(self.frame, "Find cross button")
        point = locate_local(self.frame, "Find the rightmost close icon")
        self.assertAlmostEqual(point.x*400, 330, delta=2)
        with patch("controls.TextLocator.locate", return_value=Point(.5, .5)):
            point = locate_local(self.frame, "cross button left of Header")
            self.assertAlmostEqual(point.x*400, 60, delta=2)

    def test_offline_and_follow_icon_need_no_key(self):
        self.cross(330)
        for model in (None, {"models": ["nvidia/nemotron-3.5-super-vl-120b-a12b"]}, {"models": ["nvidia/nemotron-3.5-super-vl-120b-a12b"], "automatic": True}):
            msg = dict(version=1, request=1, generation=1, revision=1, session="a"*32,
                       size=self.frame.size, kind="locate", model=model, question="Find me the cross button on my screen")
            response = run(msg, io.BytesIO(self.frame.tobytes()), lambda: self.fail("cloud used"))
            self.assertAlmostEqual(response["points"][0][0]*400, 330, delta=2)

    def test_manual_nvidia_recovery_only_for_temporary_failure(self):
        from nvidia_vision import DEFAULTS, TemporaryFailure
        self.cross(330)
        msg = dict(version=1, request=1, generation=1, revision=1, session="a"*32,
                   size=self.frame.size, kind="locate", model={"models": list(DEFAULTS)},
                   question="Settings")
        with patch("nvidia_vision.NvidiaLocator.locate", side_effect=TemporaryFailure("busy")), \
                patch("locate_worker.locate_local", return_value=Point(.5, .5)):
            result = run(msg, io.BytesIO(self.frame.tobytes()), lambda: "fixture")
            self.assertEqual(result["engine"], "OCR")
        with patch("nvidia_vision.NvidiaLocator.locate", side_effect=VisionError("blocked")):
            with self.assertRaisesRegex(VisionError, "blocked"):
                run(msg, io.BytesIO(self.frame.tobytes()), lambda: "fixture")
