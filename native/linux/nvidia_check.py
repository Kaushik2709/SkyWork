"""Opt-in live benchmark. Measures pixel error on synthetic application windows."""
import argparse
import getpass
import math
import time
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from nvidia_vision import DEFAULTS, MODELS, NvidiaLocator
from vision import VisionError
from credentials import credential
from quota import Usage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-key", action="store_true")
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--toolbar", action="store_true", help="Twelve additional GTK toolbar icons")
    parser.add_argument("--icons", action="store_true", help="Eight unlabeled icons rendered from the installed GTK theme")
    parser.add_argument("--cog", action="store_true", help="Test a clearly shaped small gear in a dense interface")
    parser.add_argument("--dense", action="store_true", help="Test small controls in a full-HD interface")
    parser.add_argument("--labels", action="store_true", help="Ten full-HD searches with repeated controls and small labels")
    args = parser.parse_args()
    key = getpass.getpass("NVIDIA key: ") if args.prompt_key else credential()
    frame = Image.new("RGB", (960, 540), "#eceff3")
    draw = ImageDraw.Draw(frame)
    font = ImageFont.truetype("DejaVuSans.ttf", 22)
    draw.rectangle((0, 0, 960, 60), fill="#253244")
    draw.text((25, 15), "Documents", font=font, fill="white")
    draw.ellipse((900, 10, 940, 50), fill="#536273")
    for a, b in [(20, 40), (40, 20)]:
        draw.line((910, a, 930, b), fill="white", width=3)
    draw.rounded_rectangle((180, 130, 780, 190), radius=12, fill="white", outline="#8695ad")
    draw.ellipse((202, 148, 220, 166), outline="#455566", width=3)
    draw.line((217, 163, 227, 173), fill="#455566", width=3)
    draw.text((180, 240), "Recent files", font=font, fill="black")
    cases = [("Find the cross button", (900, 10, 940, 50)),
             ("Find the search field", (180, 130, 780, 190)),
             ("Find the print button", None)]
    if args.dense or args.labels or args.cog:
        frame = Image.new("RGB", (1920, 1080), "#20242c")
        draw = ImageDraw.Draw(frame)
        small = ImageFont.truetype("DejaVuSans.ttf", 14)
        draw.rectangle((0, 0, 1919, 35), fill="#313743")
        draw.text((12, 8), "Workspace — documents and tools", font=small, fill="white")
        for x in (1830, 1862, 1894):
            draw.rectangle((x, 7, x+22, 29), fill="#424b5c")
        draw.line((1836, 21, 1846, 21), fill="white", width=2)
        draw.rectangle((1868, 12, 1879, 23), outline="white", width=2)
        draw.line((1900, 13, 1910, 23), fill="white", width=2)
        draw.line((1910, 13, 1900, 23), fill="white", width=2)
        draw.rectangle((0, 36, 320, 1079), fill="#272d36")
        draw.rounded_rectangle((14, 86, 304, 116), radius=6, fill="#111720", outline="#667184")
        draw.ellipse((24, 93, 35, 104), outline="white", width=2)
        draw.line((34, 103, 40, 109), fill="white", width=2)
        draw.text((49, 92), "Search files", font=small, fill="#c8ceda")
        for i in range(23):
            draw.text((24, 143+i*36), f"document_{i+1:02d}.txt", font=small, fill="#c8ceda")
        for i in range(27):
            draw.text((359, 85+i*34), f"{i+1:02d}     The quick brown fox jumps over the lazy dog.", font=small, fill="#9ca7ba")
        draw.rectangle((1869, 1019, 1900, 1050), fill="#424b5c")
        draw.ellipse((1876, 1026, 1893, 1043), outline="white", width=2)
        draw.ellipse((1882, 1032, 1887, 1037), fill="white")
        for dx, dy in ((0, -10), (0, 10), (-10, 0), (10, 0)):
            draw.line((1884+dx*0.7, 1034+dy*0.7, 1884+dx, 1034+dy), fill="white", width=3)
        cases = [("Find the cross button in the title bar", (1894, 7, 1916, 29)),
                 ("Find the minimize button", (1830, 7, 1852, 29)),
                 ("Find the search field", (14, 86, 304, 116)),
                 ("Find the settings gear icon", (1869, 1019, 1900, 1050))]
    if args.cog:
        # Draw a cog with square teeth and a cut-out center for an independent
        # icon test. Preserve the original dense fixture for comparison.
        draw.rectangle((1869, 1019, 1900, 1050), fill="#424b5c")
        points = []
        for i in range(32):
            angle = i * math.tau / 32
            radius = 13 if i % 4 in (1, 2) else 9
            points.append((1884 + radius*math.cos(angle), 1034 + radius*math.sin(angle)))
        draw.polygon(points, fill="white")
        draw.ellipse((1879, 1029, 1889, 1039), fill="#424b5c")
        cases = [("Find the settings gear icon", (1869, 1019, 1900, 1050))]
    if args.labels:
        for x, title in [(945, "Archive"), (1425, "Queue")]:
            draw.text((x, 186), title, font=font, fill="white")
            for i, text in enumerate(["Open", "Reconcile totals", "Sync now"]):
                y = 235 + i*58
                draw.rounded_rectangle((x, y, x+188, y+34), radius=6, fill="#45576d")
                draw.text((x+94, y+17), text, anchor="mm", font=small, fill="white")
        draw.text((1114, 773), "Kestrel-29 / Delta", font=small, fill="white")
        cases = [
            ("Find document_17.txt", (22, 718, 165, 740)),
            ("Find Sync now under Queue", (1425, 351, 1613, 385)),
            ("Find the text Kestrel-29", (1114, 773, 1190, 792)),
            ("Find Reconcile totals under Archive", (945, 293, 1133, 327)),
            ("Find the search field", (14, 86, 304, 116)),
        ] * 2
    if args.icons or args.toolbar:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        theme = Gtk.IconTheme.get_default()
        frame = Image.new("RGB", (1440, 900), "#eceff3")
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 1439, 60), fill="#d2d8e0")
        draw.rectangle((0, 840, 1439, 899), fill="#d2d8e0")
        draw.text((30, 105), "Document workspace", fill="black", font=font)
        cases = []
        icons = [
            ("Find the home icon", "go-home-symbolic", 42, 16),
            ("Find the search icon", "system-search-symbolic", 110, 16),
            ("Find the print icon", "document-print-symbolic", 204, 16),
            ("Find the refresh icon", "view-refresh-symbolic", 338, 16),
            ("Find the close icon", "window-close-symbolic", 1398, 16),
            ("Find the trash icon", "user-trash-symbolic", 380, 854),
            ("Find the folder icon", "folder-symbolic", 690, 854),
            ("Find the settings gear icon", "emblem-system-symbolic", 1398, 854),
        ]
        if args.toolbar:
            commands = [
                ("back arrow", "go-previous"), ("forward arrow", "go-next"),
                ("save", "document-save"), ("copy", "edit-copy"),
                ("paste", "edit-paste"), ("cut", "edit-cut"),
                ("undo", "edit-undo"), ("zoom in", "zoom-in"),
                ("plus", "list-add"), ("minus", "list-remove"),
                ("play", "media-playback-start"), ("open folder", "document-open"),
            ]
            icons = [(f"Find the {label} icon", name + "-symbolic", 60 + (i%6)*210,
                      16 if i < 6 else 854) for i, (label, name) in enumerate(commands)]
        for question, icon, x, y in icons:
            pixbuf = theme.load_icon(icon, 28, Gtk.IconLookupFlags.FORCE_SIZE)
            mode = "RGBA" if pixbuf.get_has_alpha() else "RGB"
            pixels = Image.frombytes(mode, (pixbuf.get_width(), pixbuf.get_height()),
                                     pixbuf.get_pixels(), "raw", mode, pixbuf.get_rowstride())
            frame.paste(pixels, (x, y), pixels if mode == "RGBA" else None)
            cases.append((question, (x-3, y-3, x+31, y+31)))
    passed = 0
    errors = []
    for index, (question, box) in enumerate(cases):
        if index:
            # Pace synthetic batches to respect transient service cooldowns.
            time.sleep(6)
        locator = NvidiaLocator([args.model] if args.model else DEFAULTS, lambda: key, Usage())
        start = time.monotonic()
        try:
            point = locator.locate(frame, question)
            x, y = point.x * frame.width, point.y * frame.height
            ok = bool(box and box[0] <= x <= box[2] and box[1] <= y <= box[3])
            outcome = "inside" if ok else "misplaced"
            if box:
                cx, cy = (box[0] + box[2])/2, (box[1] + box[3])/2
                error = math.hypot(x-cx, y-cy)
                errors.append(error)
                outcome += f" predicted=({x:.1f},{y:.1f}) expected=({cx:.1f},{cy:.1f}) center_error={error:.1f}px"
        except VisionError as error:
            outcome = str(error)
            ok = box is None and outcome == "No clear match"
        passed += ok
        print(question, locator.used, outcome, round(time.monotonic()-start, 2), flush=True)
    print(f"{passed}/{len(cases)} passed")
    if errors:
        print(f"Mean center error: {sum(errors)/len(errors):.1f}px; worst: {max(errors):.1f}px")
    return int(passed != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
