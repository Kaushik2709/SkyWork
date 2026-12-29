"""Opt-in, billable Linux worker check with a generated toolbar and no desktop capture."""
import io
from pathlib import Path
import subprocess
import sys
import time

from benchmark_recognition import scene
from guide_wire import pack, response
from providers import GEMINI
from search import worker_env


def main():
    frame, _, rect = scene("icons", 0, 20261222)
    ticket = dict(version=1, session="f"*32, generation=1, revision=1, request=1)
    header = pack(dict(ticket, kind="locate", model={"models": GEMINI}, size=frame.size,
                       question="Find the cross button (X) in the toolbar"))
    start = time.monotonic()
    proc = subprocess.run([sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("worker.py"))],
                          input=header+frame.tobytes(), env=worker_env(), capture_output=True,
                          timeout=58, check=True)
    result = response(io.BytesIO(proc.stdout), ticket, GEMINI + ("OCR",))
    if result.get("engine") not in GEMINI:
        raise SystemExit(result.get("error", "No Gemini inference"))
    x, y = result["x"]*frame.width, result["y"]*frame.height
    hit = rect[0] <= x < rect[2] and rect[1] <= y < rect[3]
    print(result["engine"], "inside target", hit, "seconds", round(time.monotonic()-start, 3))
    return int(not hit)


if __name__ == "__main__":
    raise SystemExit(main())
