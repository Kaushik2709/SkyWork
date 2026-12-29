"""End-to-end checks through the restricted offline Linux worker."""
import io
from pathlib import Path
import subprocess
import sys
import unittest

from benchmark_recognition import scene
from guide_wire import pack, response


class RecognitionTests(unittest.TestCase):
    def test_restricted_worker(self):
        cases = (("controls", 0), ("icons", 0), ("relative", 2),
                 ("relative", 4), ("missing", 3), ("menus", 0))
        for i, (category, case) in enumerate(cases, 1):
            with self.subTest(category=category, case=case):
                frame, question, rect = scene(category, case, 20261222)
                ticket = dict(version=1, session="c"*32, generation=1, revision=1, request=i)
                header = pack(dict(ticket, kind="locate", model=None, size=frame.size,
                                   question=question))
                result = subprocess.run(
                    [sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("worker.py"))],
                    input=header+frame.tobytes(), capture_output=True, timeout=15, check=True)
                answer = response(io.BytesIO(result.stdout), ticket, (None,))
                if rect is None:
                    expected = "Multiple matches" if category == "relative" else "No clear match"
                    self.assertTrue(answer["error"].startswith(expected))
                else:
                    self.assertTrue(rect[0] <= answer["x"]*frame.width < rect[2])
                    self.assertTrue(rect[1] <= answer["y"]*frame.height < rect[3])

    def test_dense_cross_in_manual_cloud_mode(self):
        from PIL import Image, ImageDraw, ImageFont
        from nvidia_vision import DEFAULTS
        frame = Image.new("RGB", (1920, 1080), "#20242c")
        draw = ImageDraw.Draw(frame)
        font = ImageFont.truetype("DejaVuSans.ttf", 14)
        for row in range(48):
            draw.text((20, 55+21*row), "Project settings and document tools for synthetic desktop testing  "*4,
                      font=font, fill="white")
        draw.line((1880, 10, 1894, 24), fill="white", width=2)
        draw.line((1894, 10, 1880, 24), fill="white", width=2)
        from locate_worker import run
        msg = dict(version=1, session="c"*32, generation=1, revision=1, request=1,
                   kind="locate", model={"models": list(DEFAULTS)}, size=frame.size,
                   question="Find me the cross button")
        result = run(msg, io.BytesIO(frame.tobytes()), lambda: self.fail("unexpected cloud call"))
        x, y = result["points"][0]
        self.assertTrue(1880 <= x*frame.width <= 1894 and 10 <= y*frame.height <= 24)
