"""Offline or live Gemini label trials in an isolated Xvfb server with real dialog applications."""
import argparse
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from vision import TextLocator, VisionError

WORDS = """Archive Settings Downloads Documents History Projects Calendar Contacts Network Display
Preferences Messages Search Folders Recent Storage Actions Privacy Updates General
Appearance Background Internet System Devices Passwords Notifications Keyboard Bluetooth Profiles
Summary Details Account Editor Files Services Windows Session Options Reports
Activity Security Favorites Tools Format Bookmarks Locations Shortcuts Advanced Library""".split()


def benchmark(args):
    locate = TextLocator().locate
    if args.gemini:
        from credentials import credential
        from gemini import GeminiLocator, MODELS
        from quota import Usage
        locate = GeminiLocator(MODELS, credential, Usage()).locate
    outcomes = []
    timings = []
    negative_cases = 0
    for app in ("zenity", "xmessage"):
        hits = misses = wrong = 0
        for offset in range(0, len(WORDS), 10):
            labels = WORDS[offset:offset+10]
            text = "\n\n".join(labels)
            cmd = (["zenity", "--info", "--width=420", "--text="+text] if app == "zenity"
                   else ["xmessage", "-fn", "9x15", text])
            with subprocess.Popen(cmd, env={**os.environ, "DBUS_SESSION_BUS_ADDRESS": "disabled:"}) as process:
                try:
                    time.sleep(.85)
                    frame = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])
                    frame = frame.crop(frame.getbbox())
                    if process.poll() is not None or frame.height < 270:
                        raise RuntimeError("Fixture failed to render")
                    # Independently derive the ten ink bands from the label column.
                    if app == "zenity":
                        left, right, top, bottom = frame.width//2-20, frame.width-30, 45, frame.height-50
                    else:
                        left, right, top, bottom = 20, frame.width-6, 5, frame.height-35
                    gray = frame.convert("L")
                    bands = []
                    for y in range(top, bottom):
                        low, high = gray.crop((left, y, right, y+1)).getextrema()
                        if high-low < 80:
                            continue
                        if not bands or y-bands[-1][1] > 6:
                            bands.append([y,y])
                        bands[-1][1] = y
                    if len(bands) != 10:
                        raise RuntimeError(f"Unexpected {app} layout {frame.size}, {bands}")
                    cases = list(zip(labels, bands))
                    if args.gemini:
                        cases = [cases[i] for i in (0, 4, 8)] + [("NoSuchOrionControl", None)]
                    for label, band in cases:
                        if args.gemini and outcomes:
                            time.sleep(4)
                        if band:
                            first, last = band
                            tolerance = 1 if args.gemini else 0
                        negative_cases += int(band is None)
                        start = time.monotonic()
                        try:
                            point = locate(frame, "Find "+label)
                            if band and left <= point.x*frame.width < right and first-tolerance <= point.y*frame.height <= last+1+tolerance:
                                hits += 1
                                outcome = "hit"
                            else:
                                wrong += 1
                                outcome = "wrong" if band else "false positive"
                        except VisionError as error:
                            if not band and str(error) == "No clear match":
                                outcome = "correct rejection"
                            else:
                                misses += 1
                                outcome = str(error)
                        outcomes.append(outcome)
                        if args.gemini:
                            print(app, offset, label, outcome, round(time.monotonic()-start, 3), flush=True)
                        timings.append(time.monotonic()-start)
                finally:
                    process.terminate()
            if args.gemini and not args.full:
                break
        print(app, hits, "correct", misses, "misses", wrong, "misplaced", flush=True)
    median = statistics.median(timings)
    print("Median and p95 seconds", median, statistics.quantiles(timings,n=20)[18])
    if args.gemini:
        correct = sum(o in ("hit", "correct rejection") for o in outcomes)
        print("Gemini real application cases", correct, "/", len(outcomes))
        rejected = outcomes.count("correct rejection")
        print("Absent targets rejected", rejected, "/", negative_cases)
        return int(correct/len(outcomes) < .95 or rejected/negative_cases < .98 or median >= 3)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--gemini", action="store_true", help="Send generated app labels to the live Gemini API")
    parser.add_argument("--full", action="store_true", help="Run 40 Gemini cases instead of eight")
    args = parser.parse_args()
    if not args.isolated:
        env = dict(os.environ, GDK_BACKEND="x11", GSK_RENDERER="cairo", GTK_A11Y="none",
                   GTK_THEME="Adwaita:dark")
        raise SystemExit(subprocess.call(["xvfb-run", "-a", "-s", "-screen 0 1024x768x24 -nolisten tcp",
                                         sys.executable, __file__, "--isolated", *sys.argv[1:]], env=env))
    authority = Path(os.environ.get("XAUTHORITY", ""))
    if not authority.parent.name.startswith("xvfb-run.") or not authority.is_file():
        raise SystemExit("Run this command without arguments to create an isolated display")
    raise SystemExit(benchmark(args))
