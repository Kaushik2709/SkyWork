"""Repeated synthetic appsrc sessions through real GTK and isolated OCR workers."""
import argparse
import os
from pathlib import Path
import statistics
import time
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from companion import Panel, LocalGuide, GLib
from search import Search
from nvidia_vision import DEFAULTS, NvidiaLocator
from vision import VisionError
from screencast import Gst


def check_provider_recovery(frame):
    """Simulate an interrupted connection and recovery without any network access."""
    reply = br'{"choices":[{"finish_reason":"stop","message":{"content":"{\"found\":true,\"box_2d\":[450,450,550,550]}"}}]}'
    locator = NvidiaLocator(DEFAULTS[:1], lambda: "fixture")
    with patch("nvidia_vision.request", side_effect=[OSError(), (200, reply)]):
        try:
            locator.locate(frame, "Orion")
        except VisionError as error:
            assert str(error) == "NVIDIA network unavailable"
        else:
            raise AssertionError("Offline request succeeded")
        result = locator.locate(frame, "Orion")
        assert result.x == result.y == .5


def run(count, seconds=0):
    Gst.init(None)
    panel = Panel(None, LocalGuide(), False)
    panel.reduced = True
    frames = []
    for width, height in ((640, 360), (960, 540), (1280, 720)):
        frame = Image.new("RGB", (width, height), "white")
        ImageDraw.Draw(frame).text((width//2, height//2), "Orion Settings", fill="black",
                                  font=ImageFont.truetype("DejaVuSans.ttf", 28), anchor="mm")
        frames.append((width, height, frame.tobytes()))
    started = time.monotonic()
    crashes = 0
    stopped = []
    accepted = rejected = 0
    rss_samples = []
    fd_samples = []
    probe = frame.resize((160, 90))

    def settle(milliseconds):
        loop = GLib.MainLoop()
        GLib.timeout_add(milliseconds, loop.quit)
        loop.run()

    try:
        index = 0
        while index < count or time.monotonic() - started < seconds:
            width, height, raw = frames[index % len(frames)]
            if seconds and index:
                settle(4000)
            crash = index % 10 == 7

            session = Search(panel, None)
            assert session.coordinator.available
            panel.search = session
            session.ask("Find Orion Settings")
            capture = session.capture
            capture.properties = {"source_type": 2}
            capture.stream("appsrc name=fixture is-live=true format=time do-timestamp=true "
                           f"caps=video/x-raw,format=RGB,width={width},height={height},framerate=10/1")
            source = capture.pipeline.get_by_name("fixture")
            cancel = index % 5 == 4
            worker = None
            deadline = time.monotonic() + 8
            try:
                while time.monotonic() < deadline and not session.closed:
                    source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
                    settle(90)
                    if session.worker:
                        worker = session.worker
                        if crash:
                            session.terminate(worker)
                            break
                        if cancel:
                            break
                    if panel.snapshot:
                        break
                if crash:
                    assert worker is not None
                    while not session.closed and time.monotonic() < deadline:
                        settle(30)
                    assert session.closed and not panel.snapshot and not panel.search
                    crashes += 1
                elif cancel:
                    assert worker is not None and not panel.snapshot
                    rejected += 1
                else:
                    assert panel.snapshot, panel.status.get_text()
                    width = panel.preview_image.get_pixbuf().get_width()
                    height = panel.preview_image.get_pixbuf().get_height()
                    x = panel.preview.child_get_property(panel.preview_icon, "x")
                    y = panel.preview.child_get_property(panel.preview_icon, "y")
                    assert abs(x / width - .5) < .08 and abs(y / height - .5) < .08
                    accepted += 1
            finally:
                start = time.monotonic()
                panel.stop()
                if not crash:
                    stopped.append(time.monotonic() - start)
                assert capture.closed and capture.pipeline is None and not panel.snapshot
                deadline = time.monotonic() + 3
                while worker and worker.poll() is None and time.monotonic() < deadline:
                    settle(30)
                assert not worker or worker.poll() is not None
                if session.coordinator.thread:
                    session.coordinator.thread.join(4)
                    assert not session.coordinator.thread.is_alive() and session.coordinator.process is None
                settle(60)
                assert not panel.playback and not panel.search
            index += 1
            if index % 10 == 0:
                check_provider_recovery(probe)
                fd_samples.append(len(os.listdir("/proc/self/fd")))
                rss = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
                rss_samples.append(rss)
                print(f"{time.monotonic()-started:.0f}s {index} sessions, {crashes} injected crashes, {accepted} verified, {rejected} cancelled, "
                      f"RSS {rss/1024**2:.1f} MiB, FDs {fd_samples[-1]}", flush=True)
        p95 = statistics.quantiles(stopped, n=20)[18] * 1000
        if len(rss_samples) >= 12:
            warm = rss_samples[2:]
            medians = [statistics.median(warm[i*len(warm)//4:(i+1)*len(warm)//4])
                       for i in range(4)]
            growth = medians[-1] - medians[0]
            assert max(fd_samples[2:]) <= fd_samples[2] + 4, "Review file descriptor growth"
            print("RSS quartiles MiB", [round(m / 1024**2, 2) for m in medians])
            assert growth < 8*1024**2, "RSS increased by at least 8 MiB"
            assert not all(a < b for a, b in zip(medians, medians[1:])), "Review steady RSS growth"
        assert p95 < 100 and accepted + rejected + crashes == index
        print(f"PASS {time.monotonic()-started:.1f}s {accepted} verified, {rejected} cancelled, "
              f"{crashes} injected crashes, Stop p95 {p95:.2f} ms")
    finally:
        panel.stop()
        panel.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=100)
    parser.add_argument("--seconds", type=int, default=0, help="Minimum duration with 4s between sessions")
    args = parser.parse_args()
    if args.sessions < 2 or args.seconds < 0 or not __debug__:
        parser.error("Require assertions, at least two sessions and nonnegative seconds")
    run(args.sessions, args.seconds)
