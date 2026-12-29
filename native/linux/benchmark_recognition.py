"""Synthetic Linux Phase 2 gate. Never read a desktop, capture file or clipboard."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import random
import statistics
import sys
import time

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from controls import locate_local
from vision import VisionError

COUNTS = dict(text=100, controls=100, icons=100, menus=75, relative=75, missing=50)
LABELS = ("Project overview", "Downloads", "Recent activity", "Privacy", "Workspace",
          "Team members", "Network", "Weekly reports", "Appearance", "Bookmarks",
          "Calendar", "Account details", "Notifications", "Backup settings", "Preferences",
          "Document history", "Storage", "Connected devices", "System status", "Security")
FIELDS = ("Search", "Address", "City", "Username", "Company", "Email", "Location",
          "Country", "Website", "Title")
ACTIONS = ("Apply", "Continue", "Cancel", "Save", "Update", "Export", "Preview",
           "Import", "Archive", "Refresh")
MENU = ("New window", "Save as", "Print", "Recent files", "Edit profile", "Rename",
        "Open folder", "Close tab", "Select all", "Page setup", "Copy link", "Zoom in")
ICONS = {"cross button": "ui/window-close", "search icon": "actions/edit-find",
         "add icon": "actions/list-add", "play icon": "actions/media-playback-start",
         "back icon": "actions/go-previous", "forward icon": "actions/go-next",
         "up arrow": "actions/go-up", "down arrow": "actions/go-down",
         "check icon": "actions/object-select"}


@lru_cache(maxsize=128)
def theme_icon(name, size):
    import gi
    gi.require_version("Rsvg", "2.0")
    from gi.repository import Rsvg
    path = Path("/usr/share/icons/Adwaita/symbolic") / (ICONS[name]+"-symbolic.svg")
    svg = Rsvg.Handle.new_from_file(str(path))
    pix = svg.get_pixbuf()
    image = Image.frombytes("RGBA", (pix.get_width(), pix.get_height()), pix.get_pixels(),
                            "raw", "RGBA", pix.get_rowstride())
    return image.getchannel("A").resize((size, size), Image.Resampling.LANCZOS)


def scene(category, i, seed):
    rng = random.Random(f"{seed}/{category}/{i}")
    bg, fg, border = rng.choice([("white", "#182334", "#748398"),
                                 ("#212633", "#eef4ff", "#8291ab"),
                                 ("#edf0f7", "#28334e", "#72809b")])
    frame = Image.new("RGB", rng.choice([(760, 460), (900, 560), (1024, 640)]), bg)
    draw = ImageDraw.Draw(frame)
    font = ImageFont.truetype(rng.choice(["DejaVuSans.ttf", "DejaVuSans-Bold.ttf"]),
                              rng.choice([14, 16, 18, 20, 22]))
    def label(x, y, text):
        draw.text((x, y), text, fill=fg, font=font, anchor="mm")
        return draw.textbbox((x, y), text, font=font, anchor="mm")

    x, y = rng.randint(160, 220), rng.randint(85, 140)
    label(frame.width-110, 32, "Orion")
    if category == "icons" or (category == "missing" and i%5 == 0):
        name = list(ICONS)[i % len(ICONS)]
        symbols = rng.sample([key for key in ICONS if key != name], 6)
        if category == "icons":
            symbols.insert(rng.randrange(7), name)
        expected = None
        size = rng.choice([16, 20, 24, 32, 40])
        for j, key in enumerate(symbols):
            left = x + j*72
            rect = left, y, left+size, y+size
            frame.paste(fg, rect, theme_icon(key, size))
            if key == name:
                expected = rect
        label(180, y+115, "Document tools")
        return frame, "Find the "+name, expected
    if category == "text":
        name = LABELS[i % len(LABELS)]
        names = rng.sample([s for s in LABELS if s != name], 5)
        names.insert(rng.randrange(6), name)
        for j, text in enumerate(names):
            rect = label(x+j%2*360, y+j//2*85, text)
            if text == name:
                expected = rect
        return frame, rng.choice(["Find ", "Point towards the ", "Show me "])+name, expected
    if category == "controls":
        field = i%2 == 0
        names = FIELDS if field else ACTIONS
        name = names[(i//2)%len(names)]
        values = rng.sample([s for s in names if s != name], 2)
        values.insert(rng.randrange(3), name)
        for j, text in enumerate(values):
            cy = y+100*j
            left = x+125 if field else x-85
            rect = left, cy-22, left+(265 if field else 170), cy+22
            draw.rounded_rectangle(rect, rng.randint(3, 12), outline=border, width=2)
            label(x, cy, text)
            if name == text:
                expected = rect
        return frame, "Find the "+name+(" field" if field else " button"), expected
    if category == "menus":
        dialog = i%3 == 0
        names = ACTIONS if dialog else MENU
        text = names[i%len(names)]
        items = rng.sample([s for s in names if s != text], 3)
        items.insert(rng.randrange(4), text)
        draw.rounded_rectangle((x-135, y-42, x+144, y+224), 8, outline=border)
        label(x+340, y+80, "Review changes" if dialog else "File options")
        for j, name in enumerate(items):
            cy = y+j*60
            if dialog:
                draw.rounded_rectangle((x-104, cy-21, x+104, cy+21), 5, outline=border)
            label(x, cy, name)
            if name == text:
                expected = x-104, cy-21, x+104, cy+21
        return frame, "Where is the "+text+(" button?" if dialog else " menu item?"), expected
    text = ACTIONS[i%len(ACTIONS)]
    if category == "relative":
        mode = i%5
        vertical = mode in (0, 1, 4)
        dx, dy = (0, 88) if vertical else (166, 0)
        first = label(x, y, text)
        label(x+dx, y+dy, "Settings")
        last = label(x+2*dx, y+2*dy, text)
        if mode == 4:
            return frame, "Find "+text, None
        return frame, f"Find {text} "+("above", "below", "left of", "right of")[mode]+" Settings", (
            first if mode in (0, 2) else last)
    label(x+360, y+90, "System preferences")
    if i%2:
        label(x, y, text)
        frame.paste("black", (x-120, y-30, x+120, y+30))
    return frame, "Find "+text, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=20261222)
    parser.add_argument("--category", choices=COUNTS)
    parser.add_argument("--model", help="pin a single model with --nvidia")
    cloud = parser.add_mutually_exclusive_group()
    cloud.add_argument("--gemini", action="store_true", help="Send generated cases to Gemini")
    cloud.add_argument("--groq", action="store_true", help="send generated cases to Groq")
    cloud.add_argument("--nvidia", action="store_true", help="send generated cases to NVIDIA (billable)")
    parser.add_argument("--sample", action="store_true", help="one case per category, no gate score")
    args = parser.parse_args()
    if args.model and not args.nvidia:
        parser.error("--model requires --nvidia")
    locate = locate_local
    if args.nvidia:
        from credentials import credential
        from nvidia_vision import NvidiaLocator, DEFAULTS
        from quota import Usage
        locate = NvidiaLocator([args.model] if args.model else DEFAULTS, credential, Usage()).locate
    if args.groq:
        from credentials import credential
        from groq_vision import GroqLocator
        from quota import Usage
        locate = GroqLocator(credential, Usage()).locate
    if args.gemini:
        from credentials import credential
        from gemini import GeminiLocator, MODELS
        from quota import Usage
        locate = GeminiLocator(MODELS, credential, Usage()).locate
    durations = []
    print("Gemini" if args.gemini else "Groq" if args.groq else "NVIDIA" if args.nvidia else "Offline", "seed", args.seed,
          "sample" if args.sample else "benchmark", flush=True)
    total = Counter()
    passed = True
    for category, count in COUNTS.items():
        if args.category and category != args.category:
            continue
        scores = Counter()
        times = []
        sample = dict(text=8, controls=0, icons=0, menus=1, relative=1, missing=3)
        indices = [sample[category]] if args.sample else range(count)
        for i in indices:
            frame, question, rect = scene(category, i, args.seed)
            if args.groq and (total or scores):
                time.sleep(21)
            if args.gemini and (total or scores):
                time.sleep(4)
            start = time.monotonic()
            try:
                point = locate(frame, question)
            except VisionError as exc:
                if str(exc).startswith(("Multiple matches", "No clear match")):
                    outcome = "reject" if rect is None else "miss"
                elif str(exc).startswith(("Target ambiguous", "Detail unclear")):
                    outcome = "uncertain"
                else:
                    print("Incomplete run", str(exc))
                    return 2
            else:
                x, y = point.x*frame.width, point.y*frame.height
                outcome = "false" if rect is None else "hit" if (
                    rect[0] <= x < rect[2] and rect[1] <= y < rect[3]) else "wrong"
            times.append(time.monotonic()-start)
            durations.append(times[-1])
            scores[outcome] += 1
            if outcome not in ("hit", "reject"):
                print(category, i, question, outcome, flush=True)
        p95 = round(statistics.quantiles(times, n=20)[18]*1000) if len(times) > 1 else "n/a"
        print(category, dict(scores), "median/p95 ms", round(statistics.median(times)*1000),
              p95, flush=True)
        passed &= scores["hit"]+scores["reject"] >= len(indices)*.9
        total.update(scores)
    print("Total", dict(total), "median ms", round(statistics.median(durations)*1000), flush=True)
    valid = total["hit"] + total["reject"]
    if not args.sample and not args.category:
        print(f"Valid {valid}/{total.total()} ({valid/total.total():.1%})")
    return int(not (passed and not total["false"] and valid >= total.total()*.95))


if __name__ == "__main__":
    raise SystemExit(main())
