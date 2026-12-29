"""Offline geometry for common monochrome symbols and labelled inputs."""
import re
import time
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageStat

from spatial import Box, split_query, narrow
from vision import DenseMiss, MissingLabel, SEARCH_INPUT_REQUESTS, VisionError, TextLocator, target_words


def components(gray):
    # Link adjacent horizontal edge runs. Keep only the previous row live.
    dx = ImageChops.difference(gray, ImageChops.offset(gray, 1, 0))
    dy = ImageChops.difference(gray, ImageChops.offset(gray, 0, 1))
    edges = ImageChops.lighter(dx, dy).point(lambda p: 255 if p >= 32 else 0)
    width, height = gray.size
    pixels = edges.tobytes()
    previous = []
    runs = 0
    for y in range(1, height+1):
        current = []
        # Bound adversarial merge costs on dense, noisy frames.
        if len(previous) > 750:
            raise MissingLabel("No clear match · try a smaller share")
        start = width*y
        first = 0
        for match in re.finditer(b'\xff+', pixels[start+1:start+width]):
            runs += 1
            if runs > 450000:
                raise MissingLabel("No clear match · try a smaller share")
            l, r = match.start()+1, match.end()+1
            while first < len(previous) and previous[first][1] < l:
                first += 1
            group = None
            for j in range(first, len(previous)):
                a, b, candidate = previous[j]
                if a > r:
                    break
                if group is None:
                    group = candidate
                elif candidate is not group:
                    group[0] = min(group[0], candidate[0])
                    group[1] = min(group[1], candidate[1])
                    group[2] = max(group[2], candidate[2])
                    for run in previous + current:
                        if run[2] is candidate:
                            run[2] = group
            if group is None:
                group = [l, y, r, y+1]
            group[0], group[2], group[3] = min(group[0], l), max(group[2], r), y+1
            current.append([l, r, group])
        active = {id(run[2]) for run in current}
        for _, _, group in previous:
            if id(group) not in active:
                active.add(id(group))
                yield Box(*group)
        previous = current


def field_center(frame, label, *, inside_only=False):
    x, y = label.x*frame.width, label.y*frame.height
    candidates = {}
    gray = frame.convert("L")
    for box in components(gray):
        l, t, r, b = box.left, box.top, box.right, box.bottom
        w, h = r-l, b-t
        if not (16 <= h <= 120 and max(60, 2*h) <= w <= 1400):
            continue
        if l < x < r and t < y < b:
            score = 0
        elif inside_only:
            continue
        elif 0 < l-x <= 220 and abs(y-box.y) <= h*.45:
            score = l-x + abs(y-box.y)*2
        elif 0 < t-y <= 55 and l-8 <= x <= r:
            score = t-y + 15
        else:
            continue
        # A rectangular border has sustained contrast across both long edges.
        def edge(row, step):
            strip = gray.crop((l+w//6, row, r-w//6, row+1))
            other = gray.crop((l+w//6, row+step, r-w//6, row+step+1))
            return ImageStat.Stat(ImageChops.difference(strip, other)).median[0] >= 25
        if edge(t, -1) and edge(b-1, -1):
            candidates[box] = score
    if not candidates:
        raise MissingLabel("No clear match · field outline missing")
    best = min(candidates, key=candidates.get)
    if any(c != best and score <= candidates[best]+10 and
           (abs(c.x-best.x) > 4 or abs(c.y-best.y) > 4) for c, score in candidates.items()):
        raise VisionError("Multiple matches · specify the field")
    return best.point(frame.size)


ALIASES = {"cross": "close", "x": "close", "dismiss": "close", "plus": "add",
           "magnifying glass": "search", "left arrow": "back", "right arrow": "forward",
           "up arrow": "up", "down arrow": "down", "tick": "check", "checkmark": "check"}


def symbol(words):
    name = " ".join(words)
    if name in ("cross icon", "close window button", "window close button", "x icon",
                "cross sign", "cross symbol", "close button", "cross mark"):
        return "close"
    if name in ("cross", "cross button", "close icon", "x button"):
        return "close"
    if words[-1:] in (["button"], ["icon"], ["symbol"]):
        name = " ".join(words[:-1])
    elif not name.endswith(" arrow"):
        return None
    name = ALIASES.get(name, name)
    return name if name in templates() else None


def signature(ink):
    crop = ink.crop(ink.getbbox()).resize((16, 16), Image.Resampling.BILINEAR)
    return int.from_bytes(crop.point(lambda v: 255 if v > 90 else 0).tobytes(), "big")


@lru_cache(maxsize=1)
def templates():
    patterns = {}
    for weight in (4, 7, 10, 13):
        for name in ("close", "add", "check", "back", "search", "play"):
            image = Image.new("L", (64, 64))
            pen = ImageDraw.Draw(image)
            def line(*coords):
                pen.line(coords, 255, weight, joint="curve")
            if name == "close":
                line(7, 7, 57, 57)
                line(57, 7, 7, 57)
            elif name == "add":
                line(32, 4, 32, 60)
                line(4, 32, 60, 32)
            elif name == "check":
                line(5, 31, 24, 50, 59, 10)
            elif name == "search":
                pen.ellipse((1, 1, 52, 52), outline=255, width=weight)
                line(42, 42, 60, 60)
            elif name == "play":
                pen.polygon((10, 4, 58, 32, 10, 60), fill=255)
            else:
                line(29, 7, 5, 32, 29, 57)
                line(6, 32, 60, 32)
                for angle, key in ((90, "down"), (180, "forward"), (270, "up")):
                    patterns.setdefault(key, []).append(signature(image.rotate(angle)))
            patterns.setdefault(name, []).append(signature(image))
        # Some toolbars use a long handle and a smaller lens.
        lens = Image.new("L", (64, 64))
        pen = ImageDraw.Draw(lens)
        pen.ellipse((2, 2, 44, 44), outline=255, width=weight)
        pen.line((37, 37, 60, 60), 255, weight)
        patterns["search"].append(signature(lens))
        chevron = Image.new("L", (64, 64))
        ImageDraw.Draw(chevron).line((44, 8, 20, 32, 44, 56), 255, weight, joint="curve")
        for angle, key in enumerate(("back", "down", "forward", "up")):
            shape = chevron.rotate(90*angle)
            patterns[key].append(signature(shape))
            flip = Image.Transpose.FLIP_TOP_BOTTOM if angle%2 == 0 else Image.Transpose.FLIP_LEFT_RIGHT
            patterns[key].append(signature(shape.transpose(flip)))
    return patterns


def icon_center(frame, name, direction, anchors=()):
    gray = frame.convert("L")
    matches = set()
    count = 0
    for box in components(gray):
        l, t, r, b = box.left, box.top, box.right, box.bottom
        w, h = r-l, b-t
        if not (8 <= min(w, h) and max(w, h) <= 96 and .48 <= w/h <= 2.1):
            continue
        if name == "close" and not .78 <= w/h <= 1.28:
            continue
        count += 1
        if count > 12000:
            raise MissingLabel("No clear match · try a smaller share")
        crop = gray.crop((l-1, t-1, r, b))
        bg = crop.getpixel((0, 0))
        contrast = ImageChops.difference(crop, Image.new("L", crop.size, bg))
        peak = contrast.getextrema()[1]
        if peak < 48:
            continue
        ink = contrast.point(lambda p: 255 if p >= peak*.45 else 0)
        pattern = signature(ink)
        def similarity(other):
            overlap = (pattern & other).bit_count()
            return 2*overlap / (pattern.bit_count()+other.bit_count())
        score = max(map(similarity, templates()[name]))
        if score >= .82:
            matches.add(box)
    matches = narrow(matches, direction, anchors)
    if len(matches) > 1:
        raise VisionError("Multiple matches · specify which icon")
    if not matches:
        raise MissingLabel("No clear match · try a visible label")
    return matches.pop().point(frame.size)


def locate_local(frame, question, timeout=10):
    words, direction, anchor = split_query(target_words(question))
    if not direction and tuple(words) in SEARCH_INPUT_REQUESTS:
        return search_field(frame, question, timeout)
    name = symbol(words)
    if name:
        anchors = set()
        if anchor:
            ref = TextLocator(timeout).locate(frame, " ".join(anchor))
            x, y = int(ref.x*frame.width), int(ref.y*frame.height)
            anchors.add(Box(x, y, x+1, y+1))
        try:
            return icon_center(frame, name, direction, anchors)
        except MissingLabel:
            if anchor or words[-1:] != ["button"] or words[0] in ("cross", "x"):
                raise
    point = TextLocator(timeout).locate(frame, question)
    if words == ["search", "bar"] or (words[-1:] in (["field"], ["box"])
            and words[-2:] not in (["check", "box"], ["dialog", "box"])):
        return field_center(frame, point)
    return point


def search_field(frame, question, timeout):
    deadline = time.monotonic() + timeout
    # These full placeholder phrases identify a point already inside an editable bar.
    for placeholder in ("Search Google or type a URL", "Ask anything, find anything"):
        try:
            return TextLocator(min(timeout / 4, deadline - time.monotonic())).locate(frame, placeholder)
        except (MissingLabel, DenseMiss):
            continue

    try:
        label = TextLocator(deadline - time.monotonic()).locate(frame, question)
        return field_center(frame, label)
    except (MissingLabel, DenseMiss):
        # A standalone magnifier opens search but is not an editable field.
        lens = icon_center(frame, "search", None)
        return field_center(frame, lens, inside_only=True)
