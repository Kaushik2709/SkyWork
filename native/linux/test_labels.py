"""Offline synthetic recognition checks with the installed Tesseract."""
import io
from pathlib import Path
import subprocess
import sys
import unittest

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from vision import TextLocator, VisionError
from guide_wire import pack, response


class LabelTests(unittest.TestCase):
    def test_small_button_and_label(self):
        for background, button, ink in [("#20242c", "#44536c", "white"),
                                        ("white", "#d4deec", "black")]:
            for size in (10, 12, 14):
                frame = Image.new("RGB", (960, 540), background)
                draw = ImageDraw.Draw(frame)
                font = ImageFont.truetype("DejaVuSans.ttf", size)
                draw.rounded_rectangle((250, 100, 410, 140), 6, fill=button)
                for cx, cy, label in [(330, 120, "Reconcile totals"), (680, 360, "Hidden Orion")]:
                    draw.text((cx, cy), label, anchor="mm", font=font, fill=ink)
                for cx, cy, query in [(330, 120, "Find the Reconcile totals button"),
                                      (680, 360, "Where is the Hidden Orion text?")]:
                    with self.subTest(background=background, size=size, query=query):
                        point = TextLocator().locate(frame, query)
                        self.assertAlmostEqual(point.x*960, cx, delta=4)
                        self.assertAlmostEqual(point.y*540, cy, delta=4)

    def test_portrait_worker(self):
        frame = Image.new("RGB", (2160, 3840), "white")
        ImageDraw.Draw(frame).text((1500, 3200), "Hidden Orion", anchor="mm",
                                  font=ImageFont.truetype("DejaVuSans.ttf", 20), fill="black")
        ticket = dict(version=1, session="b"*32, generation=1, revision=1, request=1)
        header = pack(dict(ticket, kind="locate", model=None, size=frame.size,
                           question="Find the text Hidden Orion"))
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("worker.py"))],
                                input=header+frame.tobytes(), capture_output=True, timeout=24, check=True)
        point = response(io.BytesIO(result.stdout), ticket, (None,))
        self.assertAlmostEqual(point["x"] * frame.width, 1500, delta=4)
        self.assertAlmostEqual(point["y"] * frame.height, 3200, delta=4)

    def test_compound_control_qualifiers(self):
        frame = Image.new("RGB", (640, 360), "white")
        ImageDraw.Draw(frame).text((320, 180), "Orion", anchor="mm", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 24))
        for role in ("check box", "input field", "menu item", "radio button", "drop down"):
            with self.subTest(role=role):
                point = TextLocator().locate(frame, f"Find the Orion {role}")
                self.assertAlmostEqual(point.x, .5, delta=.02)

    def test_literal_button_label(self):
        frame = Image.new("RGB", (640, 360), "white")
        d = ImageDraw.Draw(frame)
        font = ImageFont.truetype("DejaVuSans.ttf", 24)
        d.text((320, 180), "Search field", anchor="mm", fill="black", font=font)
        d.text((320, 260), "Search", anchor="mm", fill="black", font=font)
        point = TextLocator().locate(frame, "Find Search field")
        self.assertAlmostEqual(point.y, .5, delta=.02)

    def test_duplicate_buttons(self):
        frame = Image.new("RGB", (960, 540), "#20242c")
        draw = ImageDraw.Draw(frame)
        for y in (100, 200):
            draw.rounded_rectangle((250, y, 410, y+40), 6, fill="#44536c")
            draw.text((330, y+20), "Reconcile totals", anchor="mm",
                      font=ImageFont.truetype("DejaVuSans.ttf", 12), fill="white")
        with self.assertRaisesRegex(VisionError, "Multiple matches"):
            TextLocator().locate(frame, "Reconcile totals")


if __name__ == "__main__":
    unittest.main()
