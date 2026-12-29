import json
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from groq_vision import GroqLocator, parse_response, MODEL
from guide import Point
from vision import VisionError


def reply(data):
    return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(data)}}]}).encode()


class GroqTests(unittest.TestCase):
    def test_coordinates(self):
        self.assertEqual(parse_response(reply({"x": 250, "y": 720})), Point(.25, .72))
        for data in ({"x": 1000, "y": 0}, {"x": True, "y": 1}, {"x": 1, "y": 2, "action": "click"},
                     {"found": False}, {"x": -1, "y": 0}):
            with self.assertRaises(VisionError):
                parse_response(reply(data))

    @patch("groq_vision.http.client.HTTPSConnection")
    def test_provider_isolation(self, https):
        frame = Image.new("RGB", (300, 160), "white")
        frame.putpixel((0, 0), (0, 0, 0))
        key = Mock(return_value="fixture-secret")
        usage = Mock()
        usage.update.return_value = 0
        response = https.return_value.getresponse.return_value
        response.status = 200
        response.getheader.return_value = ""
        response.read.return_value = reply({"bbox_2d": [20, 140, 40, 148]})
        self.assertEqual(GroqLocator(key, usage).locate(frame, "test"), Point(.1, .9))
        key.assert_called_once_with(provider="groq")
        self.assertEqual(https.call_args.args[0], "api.groq.com")
        _, path, body, headers = https.return_value.request.call_args.args
        self.assertEqual(path, "/openai/v1/chat/completions")
        self.assertEqual(json.loads(body)["model"], MODEL)
        self.assertNotIn("fixture-secret", body)
        self.assertEqual(headers["Authorization"], "Bearer fixture-secret")
