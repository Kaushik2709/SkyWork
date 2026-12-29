"""Check the installed Linux guide dependencies without capturing a screen."""
from ctypes import CDLL
from pathlib import Path
import sys


def check():
    failures = []
    try:
        import gi
        for name, version in (("Gtk", "3.0"), ("Gst", "1.0"), ("GstApp", "1.0"),
                              ("GstVideo", "1.0"), ("Atspi", "2.0"), ("Secret", "1")):
            try:
                gi.require_version(name, version)
            except ValueError:
                failures.append(name)
        from gi.repository import Gst
        Gst.init(None)
        for element in ("pipewiresrc", "queue", "videorate", "videoconvert", "appsink"):
            if Gst.ElementFactory.find(element) is None:
                failures.append(element)
    except (ImportError, ValueError):
        failures.append("PyGObject or GStreamer")
    for module in ("PIL.Image", "cairo", "sqlite3"):
        try:
            __import__(module)
        except ImportError:
            failures.append(module)
    try:
        CDLL("libseccomp.so.2")
    except OSError:
        failures.append("libseccomp2")
    import subprocess
    probe = subprocess.run([sys.executable, "-c", "from worker_limits import restrict; restrict(True)"],
                           cwd=Path(__file__).parent, stderr=subprocess.DEVNULL, timeout=10)
    if probe.returncode:
        failures.append("Landlock ABI 3 and worker syscall restrictions")
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "apps/companion"))
    try:
        from vision import TextLocator, MissingLabel
        from PIL import Image
        try:
            TextLocator().locate(Image.new("RGB", (160,80), "white"), "Fixture")
        except MissingLabel:
            pass
    except Exception:
        failures.append("Tesseract English OCR")
    if not (root / "target/release/guide-coordinator").is_file():
        failures.append("release guide-coordinator")
    if failures:
        raise SystemExit("Missing or unavailable dependencies — " + ", ".join(failures))
    print("Linux guide dependencies available")


if __name__ == "__main__":
    check()
