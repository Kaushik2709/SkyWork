"""Synthetic semantic scope, role matching and worker fallback tests."""
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from guide import Point
from locate_worker import run
from semantic import resolve, locate, paired_window
from vision import VisionError

AREA = (-800, 20, 800, 600)
BUTTON = ("Apply", "push button", (-600, 120, 150, 40))


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGB", (800, 600), "white")
        ImageDraw.Draw(self.frame).text((275, 120), "Apply", anchor="mm", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 22))

    def test_role_phrases(self):
        for request, name, role in [("search box", "Search", "entry"),
                                    ("Name input field", "Name", "entry"),
                                    ("Save menu item", "Save", "menu item"),
                                    ("Sync check box", "Sync", "check box")]:
            with self.subTest(request=request):
                match = resolve([(name, role, BUTTON[2])], self.frame, AREA, [], request, Mock())
                self.assertIsNotNone(match)

    def test_visible_button(self):
        self.assertEqual(resolve([BUTTON], self.frame, AREA, [], "Find Apply button"),
                         Point(275/800, 120/600))

    def test_search_request_matches_different_accessible_names(self):
        for label, role in [("Find files", "entry"), ("Filter extensions", "text"),
                            ("Search settings", "entry"), ("Look up items", "search box")]:
            with self.subTest(label=label, role=role):
                frame = Image.new("RGB", (800, 600), "white")
                ImageDraw.Draw(frame).text((275, 120), label, anchor="mm", fill="black",
                                          font=ImageFont.truetype("DejaVuSans.ttf", 16))
                self.assertEqual(resolve([(label, role, BUTTON[2])], frame, AREA, [], "search bar"),
                                 Point(275/800, 120/600))

    def test_search_request_requires_a_unique_appropriate_role(self):
        reader = Mock()
        self.assertIsNone(resolve([("Find files", "push button", BUTTON[2])], self.frame,
                                  AREA, [], "search field", reader))
        self.assertIsNone(resolve([("Find files", "entry", BUTTON[2]),
                                   ("Search folders", "search box", (-400, 220, 130, 40))],
                                  self.frame, AREA, [], "search field", reader))
        reader.locate.assert_not_called()

    def test_scope_mask_role_and_duplicate(self):
        for candidates, masks, question in [
            ([BUTTON], [(0.2, 0.1, .4, .3)], "Apply"),
            ([BUTTON], [], "Apply field"),
            ([BUTTON, ("Apply", "push button", (-400, 220, 100, 40))], [], "Apply"),
            ([("Apply", "push button", (1, 1, 100, 40))], [], "Apply"),
        ]:
            with self.subTest(question=question):
                reader = Mock()
                self.assertIsNone(resolve(candidates, self.frame, AREA, masks, question, reader))
                reader.locate.assert_not_called()

    def test_hidden_control_rejected(self):
        reader = Mock()
        reader.locate.side_effect = VisionError("No clear match")
        self.assertIsNone(resolve([BUTTON], self.frame, AREA, [], "Apply", reader))

    @patch("semantic.candidates_from_desktop")
    def test_scope_validation(self, scan):
        for scope in (None, {"area": [0,0,0,0], "masks": []},
                      {"area": list(AREA), "masks": [[0,0,2,1]]}):
            self.assertIsNone(locate(self.frame, "Apply", scope))
        scan.assert_not_called()

    @patch("semantic.candidates_from_desktop")
    def test_paired_window_requires_visible_title(self, scan):
        scope = {"title": "Orion Document", "masks": []}
        scan.return_value = [("Apply", "button", (200, 100, 150, 40))]
        self.assertIsNone(locate(self.frame, "Apply button", scope))
        scan.assert_not_called()
        ImageDraw.Draw(self.frame).text((200, 20), "Orion Document", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 22))
        self.assertIsNone(locate(self.frame, "Apply button", dict(scope, title="Orion")))
        scan.assert_not_called()
        self.assertEqual(locate(self.frame, "Apply button", scope), Point(275/800, 120/600))
        scan.assert_called_once_with((0, 0, 800, 600), [], "Apply button", "Orion Document")

    @patch("semantic.candidates_from_desktop")
    def test_scaled_window_pairing(self, scan):
        ImageDraw.Draw(self.frame).text((200, 20), "Orion Document", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 22))
        scan.return_value = [("Apply", "button", (100, 50, 75, 20))]
        scope = {"title": "Orion Document", "masks": [], "size": [400, 300]}
        self.assertEqual(locate(self.frame, "Apply button", scope), Point(275/800, 120/600))
        scan.assert_called_once_with((0, 0, 400, 300), [], "Apply button", "Orion Document")
        scan.reset_mock()
        self.assertIsNone(locate(self.frame, "Apply button", dict(scope, size=[400, 350])))
        scan.assert_not_called()

    @patch("semantic.candidates_from_desktop")
    def test_padded_window_keeps_stream_coordinates_and_masks(self, scan):
        ImageDraw.Draw(self.frame).text((200, 20), "Orion Document", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 22))
        canvas = Image.new("RGB", (1600, 1200))
        canvas.paste(self.frame)
        scope = {"title": "Orion Document", "size": [1600, 1200], "masks": [[0,0,.05,.1]]}
        button = ("Apply", "button", (200, 100, 150, 40))
        scan.side_effect = [[], [button]]
        self.assertEqual(locate(canvas, "Apply button", scope), Point(275/1600, 120/1200))
        scan.assert_called_with((0,0,800,600), [(0,0,.1,.2)], "Apply button", "Orion Document")
        scan.side_effect = [[], [button]]
        self.assertIsNone(locate(canvas, "Apply button", dict(scope, masks=[[.15,.08,.2,.12]])))
        scan.reset_mock()
        scan.side_effect = [[]]
        canvas.putpixel((1599,1199), (1,1,1))
        self.assertIsNone(locate(canvas, "Apply button", scope))
        self.assertEqual(scan.call_count, 1)

    def test_pairing_rejects_duplicate_or_resized_window(self):
        window = object()
        bounds = Mock(return_value=(0,0,800,600))
        area = (0,0,800,600)
        self.assertIsNone(paired_window([window, object()], area, bounds))
        bounds.assert_not_called()
        self.assertIsNone(paired_window([window], (0,0,801,600), bounds))
        self.assertIs(paired_window([window], area, bounds), window)

    def test_worker_routing(self):
        ticket = dict(version=1, session="a"*32, generation=1, revision=1, request=1)
        message = dict(ticket, kind="locate", size=self.frame.size, question="Apply",
                       model={"models": ["nvidia/nemotron-3.5-super-vl-120b-a12b"]},
                       semantic={"area": list(AREA), "masks": []})
        key = Mock(side_effect=AssertionError("Unexpected cloud key request"))
        result = run(message, io.BytesIO(self.frame.tobytes()), key, lambda *_: Point(.3,.2))
        self.assertEqual(result["engine"], "AT-SPI")
        key.assert_not_called()
        with patch("nvidia_vision.NvidiaLocator.locate", return_value=Point(.4,.5)) as visual:
            result = run(message, io.BytesIO(self.frame.tobytes()), key, lambda *_: None)
            visual.assert_called_once()
            self.assertEqual(result["points"], [[.4,.5]])
        with patch("nvidia_vision.NvidiaLocator.locate", return_value=Point(.4,.5)):
            probe = Mock()
            run(dict(message, semantic=None), io.BytesIO(self.frame.tobytes()), key, probe)
            probe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
