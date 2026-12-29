"""Exercise the Phase 6 Files commands on a disposable GNOME D-Bus session.

Run with dbus-run-session. Local profile and search-index settings are temporary.
Approvals and monitor capture are simulated. Files, AT-SPI and the search provider are real.
"""

from pathlib import Path
from subprocess import DEVNULL, Popen, run
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock
import os

from PIL import Image

from companion import Gtk
from desktop_control import DesktopControl, TaskEnded
from desktop_targets import foreground, matches_app, resolve_app
from files_search import APP_ID, FilesSearch
from gemini import MODELS
from gi.repository import Gio


def run_smoke():
    address = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
    desktop_bus = str(Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user"), "bus"))
    if (not os.environ.get("SKYDIVE_ISOLATED_FILES_SMOKE") or not address
            or f"unix:path={desktop_bus}" in address):
        raise SystemExit("Run with dbus-run-session and SKYDIVE_ISOLATED_FILES_SMOKE=1")
    with TemporaryDirectory(prefix="SkyDiveSynthetic-", dir=Path.home()) as directory:
        root = Path(directory)
        profile, sample = root / "profile", root / "sample"
        profile.mkdir()
        sample.mkdir()
        term = f"Invoices-{os.getpid()}"
        (sample / f"{term}-a-file.txt").write_text("Generated content")
        (sample / f"{term}-b-folder").mkdir()
        (sample / f"{term}-c-folder").mkdir()
        for variable in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
            os.environ[variable] = str(profile)
        os.environ.update(GTK_A11Y="atspi", GTK_USE_PORTAL="0", GSETTINGS_BACKEND="keyfile")
        for key, value in (("index-recursive-directories", repr([str(sample)])), ("initial-sleep", "0")):
            run(["gsettings", "set", "org.freedesktop.Tracker3.Miner.Files", key, value], check=True)

        proc = Popen(["nautilus", "--new-window", str(sample)], stdout=DEVNULL, stderr=DEVNULL)
        try:
            exercise(term)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def exercise(term):
    app = resolve_app(APP_ID)
    deadline = monotonic() + 20
    while monotonic() < deadline:
        target = foreground()
        if matches_app(target, app):
            provider = FilesSearch(target, term, lambda: None, Gio.Cancellable())
            if len(provider.results(lambda: None)) >= 3:
                break
        sleep(.3)
    else:
        raise RuntimeError("Synthetic Files results did not appear in the isolated index")

    control = DesktopControl.__new__(DesktopControl)
    control.generation = 1
    control.lock = SimpleNamespace(unlocked=True)
    control.is_active = lambda: True
    control.task_deadline = monotonic() + 45
    control.stop_event = Event()
    control.paused = Event()
    control.dispatching = Event()
    control.session = Mock()
    control.session.monitor = (0, 0, 1920, 1080)
    control.granted_devices = 3
    control.panel_focused = False
    control.panel = Mock()
    control.panel.masks = ()
    control.external_focus = None
    control.opened_window = None
    control.files_cancel = None
    control.files_context = None
    control.review = None
    control.launch_context = None
    control._on_gtk = lambda _, callback: callback()
    control._capture_clean_frame = lambda *_: Image.new("RGB", (64, 48))
    control._await_review = Mock()
    control._remember = Mock()
    statuses = []
    control._post = lambda _, message, *args, **kwargs: statuses.append(message)

    request = f"Open Files and search for {term}"
    steps = control._local_steps(request)
    assert steps and [step.kind for step in steps] == ["launch", "app_search"]
    control._run_task(1, request, steps, "review", None, control.session.monitor, ())
    assert statuses[-1] == "Verified · search results are visible in Files", statuses[-1]
    search_window = control.opened_window[1]

    request = "Open the first matching folder"
    control._await_review.side_effect = TaskEnded
    control._run_task(1, request, control._local_steps(request), "review", None, control.session.monitor, ())
    assert foreground().identity == search_window.identity
    assert control.files_context == (search_window.identity, term)

    control._await_review.side_effect = None
    control._run_task(1, request, control._local_steps(request), "review", None, control.session.monitor, ())
    assert statuses[-1] == f"Verified · opened “{term}-b-folder” in Files", statuses[-1]
    assert control.opened_window[1].identity != search_window.identity
    assert control.files_context is None and control.files_cancel is None
    request = f"Search for SkyDiveNonexistent{os.getpid()}Nothing"
    control._run_task(1, request, control._local_steps(request), "review", None, control.session.monitor, ())
    assert statuses[-1] == "Verified · no matching results in Files", statuses[-1]
    assert control._await_review.call_count == 5

    folder = f"{term}-c-folder"
    request = f"Search for {folder} in Files, then open the first folder if there are matches"

    def decide(_, kind, model, instruction, frame=None, **fields):
        if kind == "intent":
            return {"goal": "Find a matching folder in Files", "application": "Files", "constraints": ["Only if found"],
                    "success": ["Verify search and open the first folder when results exist"]}
        history = fields["history"]
        if history and history[-1]["effect"].startswith(f"Verified · opened “{folder}”"):
            return {"status": "done", "message": "Opened the first matching folder", "source": "effect",
                    "evidence": "Files confirmed the folder window"}
        if any(entry["effect"] == "Verified · search results are visible in Files" for entry in history):
            return {"status": "act", "step": {"action": "open_first_folder"}, "expect": "Open the first folder shown"}
        return {"status": "act", "step": {"action": "app_search", "text": folder}, "expect": "Show indexed results"}

    control._proposal = Mock(side_effect=decide)
    control._run_task(1, request, None, "review", {"models": MODELS}, control.session.monitor, ())
    assert statuses[-1] == "Opened the first matching folder\nFiles confirmed the folder window", statuses[-1]
    window = control.opened_window[1]
    assert control.files_context is None, "A folder opened, but the old search context remained"
    assert foreground().identity == window.identity, "The confirmed folder lost foreground focus"
    history = control._proposal.call_args.kwargs["history"]
    assert any("search results are visible" in entry["effect"] for entry in history)
    assert folder in history[-1]["effect"]
    assert control._await_review.call_count == 7
    assert not control.session.eis.mock_calls
    print("Verified Files launch, indexed search, cancelled folder review, first folder and empty results on GNOME")
    print("Verified live decisions across two real Files windows with a scripted Gemini provider")


if __name__ == "__main__":
    run_smoke()
