"""Check regular companion editor control against disposable real editor windows.

Run on an isolated D-Bus session for worker-level testing. The live panel test
requires the GNOME lock service and a compositor that allows GTK test focus.
"""
import os
from pathlib import Path
import subprocess
import tempfile
from time import monotonic

from companion import Panel, Gtk, LocalGuide, cursor, image
from app_actions import execute, inspect, parse, window_for, windows, Atspi
from app_control_panel import AppControl
from mouse_peer import wait_for


def start_editor(env, directory, name):
    folder = directory / name
    folder.mkdir()
    document = folder / "Sample.txt"
    document.write_text("Example control test.\n" + "Another line.\n" * 80)
    return subprocess.Popen(["gnome-text-editor", "--standalone", str(document)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def active(window):
    return window_for(window).get_state_set().contains(Atspi.StateType.ACTIVE)


def run():
    with tempfile.TemporaryDirectory(prefix="assistant-editor-") as path:
        root = Path(path)
        env = dict(os.environ, XDG_CONFIG_HOME=path, XDG_DATA_HOME=path, XDG_CACHE_HOME=path,
                   XDG_STATE_HOME=path, GSETTINGS_BACKEND="memory", GTK_A11Y="atspi",
                   GIO_USE_VFS="local", GTK_USE_PORTAL="0", GDK_BACKEND="wayland")
        excluded = start_editor(env, root, "excluded")
        target = None
        try:
            wait_for(lambda: any(w.pid == excluded.pid for w in windows()), 5)
            target = start_editor(env, root, "target")
            wait_for(lambda: any(w.pid == target.pid for w in windows()), 5)
            by_pid = {window.pid: window for window in windows()}
            selected, canary = by_pid[target.pid], by_pid[excluded.pid]
            wait_for(lambda: active(selected), 5)
            for raw in ("Select the word Example", "Scroll down a little", "Scroll up a little"):
                command = parse(raw)
                untouched = inspect(canary, command)[0]
                review = inspect(selected, command)[0]
                assert execute(review, lambda: False, lambda: True).startswith("Cancelled")
                assert inspect(selected, command)[0] == review
                calls = []
                def approve():
                    calls.append(True)
                    return True
                result = execute(review, approve, lambda: True)
                assert result.startswith("Verified") and len(calls) == 1, result
                assert inspect(canary, command)[0] == untouched
                print(f"{raw} · {result} · excluded window unchanged")

            # Exercise the regular companion review surface on the completed
            # target. Approval timing and focus handoff are tested separately.
            panel = Panel(None, LocalGuide(), False)
            try:
                control = panel.app_control = AppControl(panel, image, image(cursor()))
                control.box.show_all()
                control.box.show()
                control.listed([selected, canary])
                control.choices.set_active(0)
                control.lease = monotonic() + 10
                panel.voice.review("Scroll down a little")
                assert not control.offer and not control.future
                panel.entry.emit("activate")
                wait_for(lambda: control.offer is not None)
                proposal = control.offer
                assert control.map.get_visible() and control.approve.get_sensitive()
                panel.stop()
                assert not control.offer and not control.map.get_visible()
                print("Regular companion displayed the cursor and cleared approval on Stop")
                wait_for(panel.is_active, 5)
                assert not active(selected)
                deadline = monotonic() + .2
                attempts = []
                result = execute(proposal, lambda: attempts.append(True), lambda: monotonic() < deadline)
                assert result.startswith("Cancelled") and not attempts, result
                print("A different active window blocked an approved action before dispatch")
                panel.destroy()
                panel = None
                wait_for(lambda: active(selected), 5)
                for raw in ("Click Document Properties", "Click Main Menu"):
                    command = parse(raw)
                    untouched = inspect(canary, command)[0]
                    review, control_node = inspect(selected, command)
                    assert execute(review, lambda: True, lambda: True).startswith("Verified")
                    assert inspect(canary, command)[0] == untouched
                    print(f"{raw} · Verified · excluded window unchanged")
                    # Close only our disposable popover between test cases.
                    assert control_node.get_action_iface().do_action(0)
                    wait_for(lambda: not inspect(selected, command)[0].current)

            finally:
                if panel is not None:
                    panel.destroy()
        finally:
            for process in (target, excluded):
                if process is not None:
                    process.terminate()
                    process.wait(timeout=3)


if __name__ == "__main__":
    run()
