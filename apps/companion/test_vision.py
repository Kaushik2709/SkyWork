import base64
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import unittest

from PIL import Image

from vision import Point, VisionError, OllamaLocator, decode_point, match_tsv, same_target

HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
SAVE = "5\t1\t1\t1\t1\t1\t10\t20\t20\t10\t96\tSave\n"
AS = "5\t1\t1\t1\t1\t2\t35\t20\t15\t10\t93\tAs\n"


class VisionTests(unittest.TestCase):
    def test_phrase_center(self):
        self.assertEqual(match_tsv(HEADER + SAVE + AS, "Where is the Save As button?", (100, 50)),
                         Point(.3, .5))

    def test_no_ambiguous_or_uncertain_hint(self):
        for rows in ("", SAVE.replace("96", "25"), SAVE + SAVE.replace("\t10\t20", "\t40\t20")):
            with self.assertRaises(VisionError):
                match_tsv(HEADER + rows, "Save", (100, 50))

    def test_changed_target_and_resized_stream(self):
        first = Image.new("RGB", (640, 480))
        second = first.copy()
        point = Point(.5, .5)
        second.paste("white", (0, 0, 50, 50))
        self.assertTrue(same_target(first, second, point))
        second.paste("white", (310, 230, 330, 250))
        self.assertFalse(same_target(first, second, point))
        self.assertFalse(same_target(first, first.resize((800, 600)), point))

    def test_reject_unsafe_or_malformed_hints(self):
        for text in ('{"found":true,"x":0,"y":0,"action":"click"}',
                     '{"found":true,"x":true,"y":0}', '{"found":true,"x":1,"y":0}',
                     '{"found":true,"x":NaN,"y":0}', '[]', 'not json'):
            with self.assertRaises(ValueError):
                decode_point(text)
        with self.assertRaises(VisionError):
            decode_point('{"found":false}')

    def test_local_model_contract(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append((self.path, payload))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"message": {"content": json.dumps(
                    {"found": True, "x": .3, "y": .4})}}).encode())

            def log_message(self, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            server.timeout = 3
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            result = OllamaLocator("fixture", server.server_port).locate(Image.new("RGB", (32, 20)), "Find icon")
            thread.join()
        self.assertEqual(result, Point(.3, .4))
        path, payload = received[0]
        self.assertEqual(path, "/api/chat")
        encoded = payload["messages"][1]["images"][0]
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(encoded))).size, (32, 20))


class FormTests(unittest.TestCase):
    def test_browser_search_uses_visible_address_placeholder(self):
        from unittest.mock import patch
        from controls import locate_local
        from vision import TextLocator

        frame = Image.new("RGB", (960, 540))
        with patch.object(TextLocator, "locate", return_value=Point(.3, .08)) as locate:
            self.assertEqual(locate_local(frame, "search field"), Point(.3, .08))
            locate.assert_called_once_with(frame, "Search Google or type a URL")

    def test_browser_search_rejects_multiple_matching_address_bars(self):
        from unittest.mock import patch
        from controls import locate_local
        from vision import TextLocator

        with patch.object(TextLocator, "locate", side_effect=VisionError("Multiple matches")):
            with self.assertRaisesRegex(VisionError, "Multiple matches"):
                locate_local(Image.new("RGB", (960, 540)), "search field")

    def test_dark_and_light_forms_preserve_dim_contrast(self):
        from vision import form_contrast
        from PIL import ImageOps
        frame = Image.new("L", (100, 100), 255)
        for x, shade in enumerate((0, 100, 155, 180, 200, 230, 250)):
            frame.putpixel((x, 0), shade)
        light = form_contrast(frame)
        self.assertEqual(light.tobytes(), form_contrast(ImageOps.invert(frame)).tobytes())
        values = [light.getpixel((x, 0)) for x in range(8)]
        self.assertTrue(all(a < b for a, b in zip(values, values[1:])))

    def test_ambiguous_result_stops_without_retry(self):
        from unittest.mock import patch
        from vision import TextLocator
        with patch("vision.shutil.which", return_value="tesseract"), patch.object(
                TextLocator, "scan", side_effect=VisionError("Multiple matches")) as scan:
            with self.assertRaisesRegex(VisionError, "Multiple matches"):
                TextLocator().locate(Image.new("RGB", (960, 540)), "Settings")
            self.assertEqual(scan.call_count, 1)

    def test_fallbacks_share_a_single_deadline(self):
        from unittest.mock import patch
        from vision import TextLocator, MissingLabel
        with patch("vision.shutil.which", return_value="tesseract"), patch.object(
                TextLocator, "scan", side_effect=[MissingLabel(), MissingLabel(), Point(.3, .4)]) as scan:
            point = TextLocator().locate(Image.new("RGB", (960, 540)), "Settings")
            self.assertEqual(point, Point(.3, .4))
            self.assertEqual(len({call.args[-1] for call in scan.call_args_list}), 1)
