import base64
import io
import json
import socket
import ssl
import unittest
from unittest.mock import patch

from PIL import Image
from nvidia_vision import DEFAULTS, HOST, NvidiaLocator, parse_response, precision_crop
from vision import Point, VisionError


def reply(text='{"found":true,"box_2d":[50,850,150,950]}', reason="stop"):
    return json.dumps({"choices": [{"finish_reason": reason,
                                     "message": {"content": text}}]}).encode()


class NVIDIATests(unittest.TestCase):
    def setUp(self):
        self.locator = NvidiaLocator(DEFAULTS, lambda: "fixture-secret")
        self.image = Image.new("RGB", (120, 80), "white")
        self.image.paste("black", (0, 0, 20, 20))

    @patch("nvidia_vision.http.client.HTTPSConnection")
    def test_request_and_mask_preservation(self, https):
        conn = https.return_value
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = reply()
        self.assertEqual(self.locator.locate(self.image, "Find close"), Point(.9, .1))
        self.assertEqual(https.call_args.args[0], HOST)
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer fixture-secret")
        self.assertNotIn(b"fixture-secret", body)
        data = json.loads(body)["messages"][1]["content"][1]["image_url"]["url"].split(",", 1)[1]
        frame = Image.open(io.BytesIO(base64.b64decode(data)))
        self.assertEqual(frame.getpixel((10, 10)), (0, 0, 0))
        conn.close.assert_called_once()

    @patch("nvidia_vision.request")
    def test_no_cross_provider_failover(self, send):
        send.return_value = (503, b"")
        with self.assertRaisesRegex(VisionError, "service busy"):
            self.locator.locate(self.image, "Settings")
        send.assert_called_once()
        self.assertEqual(json.loads(send.call_args.args[2])["model"], DEFAULTS[0])

    @patch("nvidia_vision.request")
    def test_no_retry_for_denial_ambiguity_or_invalid(self, send):
        for response in [(403, b""), (401, b""), (200, reply('{"found":false,"reason":"ambiguous"}')),
                         (200, reply(reason="SAFETY")), (200, reply('{"x":1}'))]:
            send.reset_mock()
            send.return_value = response
            with self.assertRaises(VisionError):
                self.locator.locate(self.image, "search field")
            self.assertEqual(send.call_count, 1)

    @patch("nvidia_vision.request")
    def test_pinned_model_and_exhaustion(self, send):
        send.side_effect = TimeoutError()
        with self.assertRaises(VisionError):
            NvidiaLocator(DEFAULTS[:1], lambda: "fixture").locate(self.image, "cross")
        self.assertEqual(send.call_count, 1)
        with self.assertRaises(VisionError):
            NvidiaLocator(["../unknown"], lambda: "fixture")

    def test_reject_malformed(self):
        for raw in [b"x"*65537, b"null", reply(reason="MAX_TOKENS"),
                    reply('{"found":true,"box_2d":[true,1,2,3]}'),
                    reply('{"found":true,"box_2d":[1,5,2,3]}'),
                    reply('{"found":true,"box_2d":[0,0,1001,2]}'),
                    reply('{"found":true,"x":0,"y":0,"action":"click"}')]:
            with self.assertRaises(VisionError):
                parse_response(raw)

    @patch("nvidia_vision.request")
    def test_network_error_details_and_timeout_budget(self, send):
        for error, message in [(TimeoutError(), "NVIDIA response timed out"),
                               (socket.gaierror(), "NVIDIA DNS lookup failed"),
                               (ssl.SSLError(), "NVIDIA TLS connection failed"),
                               (ConnectionRefusedError(), "NVIDIA network unavailable")]:
            send.reset_mock()
            send.side_effect = error
            with self.assertRaisesRegex(VisionError, message):
                NvidiaLocator(DEFAULTS[:1], lambda: "fixture").locate(self.image, "cross")
            self.assertGreater(send.call_args.args[3], 40)
        send.reset_mock()
        send.side_effect = [TimeoutError(), (200, reply())]
        with self.assertRaisesRegex(VisionError, "timed out"):
            self.locator.locate(self.image, "cross")
        send.assert_called_once()

    @patch("nvidia_vision.request")
    def test_precision_crop_remaps_and_rejects_wrong_target(self, send):
        frame = Image.new("RGB", (1920, 1080))
        frame.putpixel((1881, 22), (255, 255, 255))
        coarse = (10, 970, 30, 990)
        crop = precision_crop(frame, coarse)
        left, top, right, bottom = crop
        expected = (1881, 22)
        x, y = expected
        target = [round(1000*(y-8-top)/(bottom-top)),
                  round(1000*(x-8-left)/(right-left)),
                  round(1000*(y+8-top)/(bottom-top)),
                  round(1000*(x+8-left)/(right-left))]
        send.side_effect = [(200, reply(json.dumps({"found": True, "box_2d": list(coarse)}))),
                            (200, reply(json.dumps({"found": True, "box_2d": target})))]
        point = self.locator.locate(frame, "close button")
        self.assertAlmostEqual(point.x*frame.width, expected[0], delta=1)
        self.assertAlmostEqual(point.y*frame.height, expected[1], delta=1)
        self.assertEqual(send.call_count, 2)
        send.reset_mock()
        send.side_effect = [(200, reply(json.dumps({"found": True, "box_2d": list(coarse)}))),
                            (200, reply('{"found":true,"box_2d":[600,100,700,200]}'))]
        with self.assertRaisesRegex(VisionError, "Target ambiguous"):
            self.locator.locate(frame, "close button")

    @patch("nvidia_vision.request")
    def test_small_missing_target_stops(self, send):
        send.return_value = (200, reply('{"found":false}'))
        with self.assertRaisesRegex(VisionError, "No clear match"):
            self.locator.locate(self.image, "absent")
        send.assert_called_once()

    def test_compact_icon_retry(self):
        from nvidia_vision import detail_tiles
        frame = Image.new("RGB", (480, 280))
        self.assertEqual(len(detail_tiles(frame, "Find gear icon")), 4)
        self.assertEqual(detail_tiles(frame, "Find heading"), [])

    @patch("nvidia_vision.request")
    def test_blank_source_skips_cloud(self, send):
        with self.assertRaisesRegex(VisionError, "Blank source"):
            self.locator.locate(Image.new("RGB", (300, 300)), "Settings")
        send.assert_not_called()

    @patch("nvidia_vision.request")
    def test_large_screen_miss_searches_overlapping_tiles(self, send):
        frame = Image.new("RGB", (1920, 1080), "white")
        frame.paste("black", (0, 0, 1920, 100))
        missing = (200, reply('{"found":false}'))
        hit = (200, reply('{"found":true,"tile":4,"box_2d":[400,400,600,600]}'))
        for models in (DEFAULTS, DEFAULTS[:1]):
            send.reset_mock()
            send.side_effect = [missing, hit]
            point = NvidiaLocator(models, lambda: "fixture").locate(frame, "rare label")
            self.assertAlmostEqual(point.x * frame.width, 1392)
            self.assertAlmostEqual(point.y * frame.height, 778)
            self.assertEqual(send.call_count, 2)
            parts = json.loads(send.call_args.args[2])["messages"][1]["content"]
            images = [part["image_url"]["url"].split(",", 1)[1] for part in parts if "image_url" in part]
            self.assertEqual(len(images), 4)
            first = Image.open(io.BytesIO(base64.b64decode(images[0])))
            self.assertEqual(first.getpixel((50, 50)), (0, 0, 0))
        for tile in ("0", "5", "true", "1.5"):
            send.side_effect = [missing, (200, reply(
                '{"found":true,"tile":' + tile + ',"box_2d":[1,2,3,4]}'))]
            with self.assertRaisesRegex(VisionError, "Invalid NVIDIA"):
                self.locator.locate(frame, "label")

    @patch("nvidia_vision.request")
    def test_4k_uses_original_detail_and_small_windows_get_tiles(self, send):
        frame = Image.new("RGB", (3840, 2160), "white")
        frame.paste("black", (1900, 1060, 1940, 1100))
        send.side_effect = [(200, reply('{"found":true,"box_2d":[490,495,510,505]}'))] * 2
        self.assertEqual(self.locator.locate(frame, "small button"), Point(.5, .5))
        images = []
        for call in send.call_args_list:
            parts = json.loads(call.args[2])["messages"][1]["content"]
            images.append(Image.open(io.BytesIO(base64.b64decode(parts[1]["image_url"]["url"].split(",", 1)[1]))))
        self.assertEqual(images[0].size, (2048, 1152))
        self.assertEqual(images[1].size, (640, 560))
        self.assertEqual(images[1].getpixel((350, 280)), (0, 0, 0))
        send.side_effect = [(200, reply('{"found":false}')),
                            (200, reply('{"found":true,"tile":1,"box_2d":[400,400,600,600]}'))]
        point = NvidiaLocator(DEFAULTS[:1], lambda: "fixture").locate(
            frame.resize((960, 540)), "label")
        self.assertAlmostEqual(point.x*960, 288)
        self.assertAlmostEqual(point.y*540, 167)

    @patch("nvidia_vision.time.sleep")
    @patch("nvidia_vision.post_image")
    def test_temporary_dns_failure_recovers_before_upload(self, post, sleep):
        post.side_effect = [socket.gaierror(socket.EAI_AGAIN, "temporary"), (200, reply())]
        self.assertEqual(self.locator.locate(self.image, "visible"), Point(.9, .1))
        sleep.assert_called_once()
        self.assertEqual(post.call_count, 2)

    @patch("nvidia_vision.request")
    def test_unavailable_detail_is_not_a_missing_target(self, send):
        send.side_effect = [(200, reply('{"found":false}')), (429, b"")]
        frame = self.image.resize((840,480))
        with self.assertRaisesRegex(VisionError, "quota"):
            self.locator.locate(frame, "uncommon")
