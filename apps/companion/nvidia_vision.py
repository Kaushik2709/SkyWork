"""Opt-in, point-only NVIDIA adapter. No provider-supplied URLs or actions."""
import http.client
import json
import socket
import ssl
import time

from grounding import (PROMPT, TemporaryFailure, MissingTarget, center, consistent_boxes,
                       precision_crop, remap_crop_box, scaled_image, image_part)
from vision import VisionError

DEFAULTS = ("nvidia/nemotron-3.5-super-vl-120b-a12b",)
MODELS = DEFAULTS
HOST = "integrate.api.nvidia.com"
def request(model, key, body, timeout):
    # Temporary resolver failures occur before any image bytes leave the worker.
    deadline = time.monotonic() + timeout
    try:
        return post_image(model, key, body, timeout)
    except socket.gaierror as error:
        if error.errno != socket.EAI_AGAIN or deadline - time.monotonic() < 2:
            raise
    time.sleep(.5)
    return post_image(model, key, body, max(1, deadline - time.monotonic()))


def post_image(model, key, body, timeout):
    deadline = time.monotonic() + timeout
    connection = http.client.HTTPSConnection(HOST, timeout=min(6, timeout))
    try:
        connection.connect()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        connection.sock.settimeout(remaining)
        connection.request("POST", "/v1/chat/completions", body,
                           {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        response = connection.getresponse()
        if response.status in (429, 503):
            retry = response.getheader("Retry-After", "")
            if isinstance(retry, str) and retry.isascii() and retry.isdigit() and len(retry) <= 8:
                return response.status, retry.encode("ascii")
            if response.status == 503 and b"content safety screening is temporarily unavailable" in response.read(4096):
                return 503, b"screening"
        return response.status, response.read(65537) if response.status == 200 else b""
    finally:
        connection.close()


def parse_box(raw, tiles=None, size=None):
    try:
        if len(raw) > 65536:
            raise ValueError
        candidate, = json.loads(raw)["choices"]
        if candidate["finish_reason"] != "stop":
            raise VisionError("Incomplete or blocked answer")
        message = candidate["message"]
        if message.get("tool_calls") or message.get("function_call"):
            raise ValueError
        data = json.loads(message["content"].strip().removeprefix("```json").removesuffix("```"))
        if not isinstance(data, dict):
            raise ValueError
        if set(data) == {"found"} and data["found"] is False:
            raise MissingTarget("No clear match")
        if data == {"found": False, "reason": "ambiguous"} and data["found"] is False:
            raise VisionError("Multiple matches · specify location")
        if tiles:
            tile = data.pop("tile", None)
            if type(tile) is not int or not 1 <= tile <= len(tiles):
                raise ValueError
        if set(data) != {"found", "box_2d"} or data["found"] is not True:
            raise ValueError
        box = data["box_2d"]
        if not isinstance(box, list) or any(type(v) is not int for v in box):
            raise ValueError
        top, left, bottom, right = box
        if not (0 <= top < bottom <= 1000 and 0 <= left < right <= 1000):
            raise ValueError
        if tiles:
            return remap_crop_box(box, tiles[tile - 1], size)
        return top, left, bottom, right
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise VisionError("Invalid NVIDIA response") from None


def parse_response(raw):
    return center(parse_box(raw))


def detail_tiles(frame, question=""):
    """Overlap the seams so labels crossing the center can be read as a unit."""
    w, h = frame.size
    # Icon-only misses on compact windows also benefit from magnification.
    icon = any(word in question.casefold().split() for word in ("icon", "gear", "cross", "symbol"))
    if max(w, h) < (400 if icon else 640) or min(w, h) < (240 if icon else 320):
        return []
    return [(left, top, right, bottom)
            for top, bottom in ((0, h//2 + 64), (h//2 - 64, h))
            for left, right in ((0, w//2 + 96), (w//2 - 96, w))]


def encode_request(frame, question, refinement=False, tiles=None):
    prompt = PROMPT
    if refinement:
        question += ("\nThis is a magnified crop around the candidate. Locate the requested target "
                     "precisely within this crop. Coordinates refer only to this image. "
                     "The surrounding heading or spatial reference may be outside the crop. "
                     "Return found=false if the target is absent or ambiguous.")
    parts = [{"type": "text", "text": question}]
    if tiles:
        prompt += """
The four images show overlapping sections of ONE screen in reading order.
Inspect every tile for the requested target. For icons, search the depicted
shapes even if there is no text. For labels, scan exact text including
punctuation, partial labels and filenames. Pay attention to small toolbar
symbols near the edges of each tile.
An item repeated in the overlap is one match. Use the tile showing the item most
fully. For success use {"found":true,"tile":1,"box_2d":[ymin,xmin,ymax,xmax]}
with the actual integer tile number 1 to 4 and coordinates relative to that tile.
For missing or ambiguous results use the original failure format."""
        for index, region in enumerate(tiles, 1):
            parts.append({"type": "text", "text": f"Tile {index}"})
            # Bound the total PNG payload while magnifying small windows.
            parts.append(image_part(scaled_image(frame.crop(region), 1920, 1200000, 2)))
    else:
        # Retain source pixels for detail and tile requests in the worker.
        overview = frame if refinement else scaled_image(frame, 2048, 2560000, 1)
        parts.append(image_part(overview))
    return json.dumps({
        "model": DEFAULTS[0], "stream": False, "temperature": 0, "max_tokens": 512,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": parts}]
    }).encode()


class NvidiaLocator:
    def __init__(self, models, get_key, usage=None):
        if tuple(models) != DEFAULTS:
            raise VisionError("Invalid NVIDIA selection")
        self.models = models
        self.get_key = get_key
        self.used = None
        self.usage = usage

    def send(self, model, key, body, timeout):
        if self.usage:
            wait = self.usage.update(model)
            if wait:
                return 429 if wait > 0 else 503, str(abs(wait)).encode("ascii")
        status, raw = request(model, key, body, timeout)
        if self.usage:
            delay = int(raw) if status in (429, 503) and raw.isdigit() and len(raw) <= 8 else 0
            self.usage.update(model, status, raw, delay)
        return status, raw

    def locate(self, frame, question):
        if all(low == high for low, high in frame.getextrema()):
            raise VisionError("Blank source · share another window")
        key = self.get_key()
        body = encode_request(frame, question)
        deadline = time.monotonic() + 46
        failure = "NVIDIA unavailable"
        misses = 0
        tiles = None
        automatic = bool(self.usage and self.usage.automatic)
        attempts = list(self.models[:1] if automatic else self.models)
        for index, model in enumerate(attempts):
            remaining = deadline - time.monotonic()
            if remaining < 1:
                break
            try:
                # Leave time for remaining fallbacks while allowing a pinned model
                # a longer response window.
                reserve = 8 * (len(attempts) - index - 1)
                timeout = max(1, remaining - reserve)
                status, raw = self.send(model, key, body, timeout)
            except TimeoutError:
                failure = "NVIDIA response timed out"
                continue
            except socket.gaierror:
                raise TemporaryFailure("NVIDIA DNS lookup failed") from None
            except ssl.SSLError:
                raise VisionError("NVIDIA TLS connection failed") from None
            except (OSError, http.client.HTTPException):
                failure = "NVIDIA network unavailable"
                continue
            if status == 200:
                self.used = model
                try:
                    box = parse_box(raw, tiles, frame.size)
                except MissingTarget:
                    if automatic:
                        raise
                    misses += 1
                    if misses >= 2:
                        raise
                    tiles = detail_tiles(frame, question)
                    if index == len(attempts) - 1:
                        if not tiles or deadline - time.monotonic() < 7:
                            raise
                        # Reuse the remaining crop budget for a section search.
                        attempts.append(model)
                    failure = "NVIDIA detail search timed out"
                    body = encode_request(frame, "Search the whole screenshot for this target: " + question,
                                          tiles=tiles)
                    continue
                if tiles or automatic:
                    return center(box)
                return self.refine(frame, question, key, model, box, deadline)
            if status == 400:
                raise VisionError("NVIDIA rejected the request")
            if status in (401, 403):
                raise VisionError("Check NVIDIA key and access")
            if status not in (404, 408, 429, 500, 502, 503, 504):
                raise VisionError("NVIDIA request rejected")
            failure = {429: "NVIDIA quota reached", 404: "Model unavailable",
                       408: "NVIDIA response timed out"}.get(status, "NVIDIA service busy")
            if status == 503 and raw == b"screening":
                failure = "NVIDIA screening down"
            elif status == 503 and raw.isdigit() and len(raw) <= 8:
                failure = f"NVIDIA service busy · wait {min(86400, int(raw))}s"
            if status == 429 and self.usage:
                seconds = min(86400, int(raw) or 60) if raw.isdigit() and len(raw) <= 8 else 60
                failure = f"NVIDIA quota · retry in {seconds}s"
        raise TemporaryFailure(failure)

    def refine(self, frame, question, key, model, box, deadline):
        crop = precision_crop(frame, box)
        remaining = deadline - time.monotonic()
        if crop is None or remaining < 7:
            return center(box)
        enlarged = scaled_image(frame.crop(crop), 1920, 2304000, 2)
        try:
            status, raw = self.send(model, key, encode_request(enlarged, question, True),
                                  min(18, remaining))
        except (OSError, http.client.HTTPException):
            return center(box)
        if status != 200:
            return center(box)
        try:
            refined = remap_crop_box(parse_box(raw), crop, frame.size)
        except MissingTarget:
            raise VisionError("Detail unclear · specify location") from None
        if not consistent_boxes(box, refined):
            raise VisionError("Target ambiguous · try a specific label")
        return center(refined)
