"""Live Phase 3 acceptance with generated content and the existing Gemini keyring."""
import io
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

from benchmark_recognition import scene
from conversation import Conversation
from credentials import credential
from gemini import GeminiLocator, MODELS
from guide_wire import pack, response
from quota import Usage
from search import worker_env
from vision import VisionError


def fixture(label, detail):
    frame = Image.new("RGB", (800, 460), "#f4f5fa")
    draw = ImageDraw.Draw(frame)
    title = ImageFont.truetype("DejaVuSans-Bold.ttf", 24)
    body = ImageFont.truetype("DejaVuSans.ttf", 19)
    draw.text((40, 34), "Orion preferences", fill="#182334", font=title)
    draw.rounded_rectangle((40, 101, 530, 151), 8, outline="#354e70", width=2, fill="white")
    draw.text((70, 112), label, fill="#182334", font=title)
    draw.text((40, 180), detail, fill="#182334", font=body)
    return frame


def explain(frame, question, anchor, index):
    ticket = dict(version=1, session="a"*32, generation=1, revision=index, request=index)
    header = pack(dict(ticket, kind="explain", question=question, size=frame.size,
                       model={"models": MODELS}, anchor=anchor))
    result = subprocess.run([sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("worker.py"))],
                            input=header+frame.tobytes(), env=worker_env(), capture_output=True,
                            timeout=23, check=True)
    result = response(io.BytesIO(result.stdout), ticket, MODELS, explain=True)
    if "answer" not in result:
        raise VisionError(result["error"])
    return result["answer"]


def cases():
    for i, (label, detail, expected) in enumerate((
        ("Dark mode", "Uses a dark color scheme throughout this application.", r"dark"),
        ("Download report", "Downloads your report as a PDF.", r"pdf|download"),
        ("Mute microphone", "Prevents the microphone from sending audio.", r"mute|microphone.*audio"),
        ("Zoom in", "Increases the display size of the document.", r"zoom|larger|magnif|enlarg"),
        ("Export contacts", "Creates a CSV file containing your contacts.", r"csv|export"),
        ("Reset filters", "Clears all active filters for this view.", r"clear|reset|remov"),
        ("Enable subtitles", "Displays captions beneath the video.", r"caption|subtitle"),
        ("Automatic save", "Saves the document periodically while you work.", r"save"),
        ("Print preview", "Shows the page layout before printing.", r"preview|previewing"),
    ), 1):
        context = Conversation()
        context.confirm("Find " + label)
        question, uses_reference = context.explanation("What does that button do?" if i % 2 else "Please explain " + label)
        anchor = [.3, .277] if uses_reference else None
        yield "explain", lambda q=question, a=anchor, f=fixture(label, detail), n=i: explain(f, q, a, n), expected
    absent = fixture("Archive", "Moves the document to the archive.")
    yield "explain absent", lambda: explain(absent, "Explain the Delete account button", None, 10), (
        r"not (?:visible|shown|appear|see|present)|cannot|can.t|no .{0,36}(?:button|control)|isn.t")
    locator = GeminiLocator(MODELS, credential, Usage())
    for i in range(10):
        context = Conversation()
        if i < 6:
            case = (0, 1, 2, 3, 5, 6)[i]
            frame, question, box = scene("relative", case, 20261222)
            context.confirm("Find Settings")
            command = "Now " + question.rsplit("Settings", 1)[0] + "it"
        else:
            frame, question, box = scene("text", i, 20261222)
            context.confirm(question)
            command = "Could you point to that one again?"
        query, _ = context.resolve(command)
        yield "follow-up", lambda f=frame, q=query: locator.locate(f, q), (frame.size, box)


def main():
    passed = 0
    times = []
    total = 0
    for index, (group, run, expected) in enumerate(cases(), 1):
        total += 1
        if index > 1:
            time.sleep(3)
        start = time.monotonic()
        try:
            actual = run()
            if isinstance(expected, str):
                success = bool(re.search(expected, actual, re.I))
            else:
                (w, h), (l, t, r, b) = expected
                success = l <= actual.x*w < r and t <= actual.y*h < b
            print(index, group, "pass" if success else "mismatch",
                  # Only explain answers for the generated fixtures are printed.
                  actual if isinstance(actual, str) and not success else "", flush=True)
            passed += success
        except (VisionError, ValueError, subprocess.SubprocessError) as error:
            print(index, group, "error", str(error), flush=True)
        times.append(time.monotonic()-start)
    print(f"Live acceptance {passed}/{total}. Median {statistics.median(times):.2f}s", flush=True)
    return int(passed/total < .95)


if __name__ == "__main__":
    raise SystemExit(main())
