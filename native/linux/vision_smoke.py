"""Real video pipeline and OCR with synthetic pixels only. Requires an interactive desktop."""
import os
import sys
import time
import traceback

if "--floating" in sys.argv:
    os.environ["GDK_BACKEND"] = "x11"

from companion import Panel, LocalGuide, GLib, mask_rect
from search import Search
from nvidia_vision import DEFAULTS
from layout import intersects
from screencast import Gst
from PIL import Image, ImageDraw, ImageFont


def check():
    Gst.init(None)
    errors = []
    sys.excepthook = lambda *info: errors.append(traceback.format_exception(*info))
    floating = "--floating" in sys.argv
    obstructed = "--obstructed" in sys.argv
    if obstructed and not floating:
        raise ValueError("Obstruction fixture requires floating mode")
    explain_live = "--gemini-explain" in sys.argv
    if explain_live:
        from providers import GEMINI
        model = {"models": GEMINI}
    else:
        model = {"models": DEFAULTS} if "--nvidia" in sys.argv else None
    panel = Panel(None, LocalGuide(), floating, model)
    panel.masks = [mask_rect("0,0,50,50")]
    canary = Image.new("RGB", (100, 100), "red")
    panel.mask_panel(canary, None)
    assert canary.getpixel((49, 49)) == (0, 0, 0)
    assert canary.getpixel((50, 50)) == (255, 0, 0)
    panel.masks = []
    if model:
        panel.find_share_seconds = 900
    session = Search(panel, model)
    panel.search = session
    capture = session.capture
    session.ask("Hidden Orion" if obstructed else ("Find the Settings text" if model else "Where is the Settings button?"))
    if floating:
        bounds = panel.display.get_primary_monitor().get_geometry()
        capture.properties = dict(source_type=1, position=(bounds.x, bounds.y),
                                  size=(bounds.width, bounds.height))
        height = 960 * bounds.height // bounds.width
    else:
        capture.properties = dict(source_type=2)
        height = 540
    try:
        capture.stream(f"appsrc name=fixture is-live=true format=time do-timestamp=true "
                       f"caps=video/x-raw,format=RGB,width=960,height={height},framerate=5/1")
        source = capture.pipeline.get_by_name("fixture")
        frame = Image.new("RGB", (960, height), "white")
        draw = ImageDraw.Draw(frame)
        if obstructed:
            loop = GLib.MainLoop()
            GLib.timeout_add(240, loop.quit)
            loop.run()
            px, py, pw, ph = panel.panel_rect()
            sx, sy = 960 / bounds.width, height / bounds.height
            font = ImageFont.truetype("DejaVuSans.ttf", 15)
            cx, cy = (px+pw/2-bounds.x)*sx, (py+ph/2-bounds.y)*sy
            label = "Hidden Orion"
            draw.text((cx, cy), label, anchor="mm", fill="black", font=font)
            expected = draw.textbbox((cx, cy), label, anchor="mm", font=font)
            target = (int(expected[0]/sx)+bounds.x, int(expected[1]/sy)+bounds.y,
                      int((expected[2]-expected[0])/sx)+1, int((expected[3]-expected[1])/sy)+1)
            assert intersects(panel.panel_rect(), target)
        else:
            draw.text((320, height//2), "Settings", fill="black",
                      font=ImageFont.truetype("DejaVuSans.ttf", 36))
        if explain_live:
            draw.text((300, height//2+70), "Open application preferences and adjust configuration.",
                      fill="black", font=ImageFont.truetype("DejaVuSans.ttf", 20))
        loop = GLib.MainLoop()
        GLib.timeout_add(240, loop.quit)
        loop.run()
        original_position = tuple(panel.get_position())
        raw = frame.tobytes()
        if model:
            session.frame(Image.new("RGB", frame.size), capture.properties)
            session.started -= .5
            session.frame(Image.new("RGB", frame.size), capture.properties)
            assert session.worker is None and not session.closed
        deadline = time.monotonic() + (65 if model else 8)
        while not panel.playback and not panel.snapshot and not session.closed and time.monotonic() < deadline:
            if obstructed and not panel.capture_hidden:
                obscured = frame.copy()
                x,y,w,h = panel.panel_rect()
                ImageDraw.Draw(obscured).rectangle(((x-bounds.x)*sx, (y-bounds.y)*sy,
                                                    (x+w-bounds.x)*sx, (y+h-bounds.y)*sy), fill="#20283c")
                source.emit("push-buffer", Gst.Buffer.new_wrapped(obscured.tobytes()))
            else:
                source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
            loop = GLib.MainLoop()
            GLib.timeout_add(200, loop.quit)
            loop.run()
        assert not errors, errors
        assert not session.closed, panel.status.get_text()
        if floating:
            assert panel.playback and panel.marker.window.get_visible(), panel.status.get_text()
            target = panel.playback.guide.points[0]
            if obstructed:
                assert expected[0] <= target.x*960 <= expected[2]
                assert expected[1] <= target.y*height <= expected[3]
                loop = GLib.MainLoop()
                GLib.timeout_add(250, loop.quit)
                loop.run()
                assert not intersects(panel.panel_rect(), (
                    int(expected[0]/sx)+bounds.x, int(expected[1]/sy)+bounds.y,
                    int((expected[2]-expected[0])/sx)+1, int((expected[3]-expected[1])/sy)+1))
                panel.stop()
                print("Verified simulated covered target was revealed, found and panel moved away")
                stalled = Search(panel, None)
                panel.search = stalled
                stalled.ask("Hidden Orion")
                stalled.frame(frame.copy(), capture.properties)
                assert panel.capture_hidden
                loop = GLib.MainLoop()
                GLib.timeout_add(2000, loop.quit)
                loop.run()
                assert stalled.closed and panel.get_mapped() and not panel.capture_hidden
                assert not panel.search and "did not refresh" in panel.status.get_text()
                assert panel.entry.get_text() == "Hidden Orion"
                panel.entry.set_text("New request")
                panel.offer_retry("Old request")
                assert panel.entry.get_text() == "New request"
                print("Verified clean capture timeout restores the interface")
                return
            assert .38 < target.x < .47 and .5 < target.y < .62
            assert tuple(panel.get_position()) == original_position
        else:
            assert panel.snapshot and panel.preview_image.get_pixbuf(), panel.status.get_text()
        print("Verified synthetic RGB stream →", panel.engine or "OCR", "→", "desktop marker" if floating else "preview")
        if explain_live:
            grant = session.expiry
            # Simulate a final local transcript. No audio or personal pixels leave this test.
            from unittest.mock import Mock
            panel.voice.narrator = Mock()
            panel.voice.sound.clicked()
            panel.voice.review("What does that button do?")
            assert not session.question and not panel.answer.get_visible()
            panel.entry.emit("activate")
            deadline = time.monotonic()+28
            while session.question and not session.closed and time.monotonic() < deadline:
                source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
                loop = GLib.MainLoop()
                GLib.timeout_add(150, loop.quit)
                loop.run()
            assert not errors, errors
            assert panel.search is session and session.expiry == grant
            assert panel.engine in GEMINI and panel.answer.get_visible(), panel.status.get_text()
            panel.voice.narrator.read.assert_called_once_with(panel.answer.get_text())
            panel.voice.narrator.reset_mock()
            panel.voice.sound.clicked()
            panel.voice.narrator.cancel.assert_called_once()
            text = panel.answer.get_text().lower()
            assert "preferences" in text or "configur" in text or "setting" in text
            panel.stop()
            assert not panel.answer.get_visible() and not panel.answer.get_text() and not session.reference
            print("Verified live Gemini explanation, same grant and answer cleanup")
            return
        if model:
            # A real NVIDIA miss or outage must not tear down the grant.
            grant = session.expiry
            pipeline = capture.pipeline
            for query in ("Find Arctic Lighthouse", "Find the Settings text"):
                panel.entry.set_text(query)
                panel.entry.emit("activate")
                deadline = time.monotonic()+65
                while session.question and not session.closed and time.monotonic() < deadline:
                    source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
                    loop = GLib.MainLoop()
                    GLib.timeout_add(200, loop.quit)
                    loop.run()
                assert panel.search is session and session.expiry == grant and grant
                assert capture.pipeline is pipeline and not session.closed and not session.question
                assert not errors, errors
                if query.startswith("Find Arctic"):
                    assert not session.needs_frame()
                    assert panel.entry.get_text() == query
                    assert "Enter to retry" in panel.status.get_text()
                    print("Live negative lookup", panel.status.get_text())
                else:
                    assert panel.playback or panel.snapshot
                    print("Reused stream and saved key, result engine", panel.engine)
            panel.stop()
            return
        panel.clear_hint()

        def feed(search):
            search.frame(frame.copy(), capture.properties)
            if search.visibility_timer:
                assert panel.capture_hidden
                loop = GLib.MainLoop()
                GLib.timeout_add(390, loop.quit)
                loop.run()
                search.frame(frame.copy(), capture.properties)
                assert not panel.capture_hidden

        if floating:
            # Exercise the normal Enter handler repeatedly against an active
            # share, including result rendering and a non-overlapping recheck.
            mapped_window = panel.get_window()
            repeats = 100 if "--repeat-100" in sys.argv else 3
            for index in range(repeats):
                # Renew the synthetic share in batches without overriding the
                # normal 90-second expiration or the six-second stall watchdog.
                if index and index % 25 == 0:
                    properties = capture.properties.copy()
                    panel.stop()
                    session = Search(panel, None)
                    panel.search = session
                    capture = session.capture
                    capture.properties = properties
                    capture.stream("appsrc name=fixture is-live=true format=time do-timestamp=true "
                                   f"caps=video/x-raw,format=RGB,width=960,height={height},framerate=5/1")
                    source = capture.pipeline.get_by_name("fixture")
                panel.entry.set_text("Find it again" if index == 0 else "Find the Settings button")
                panel.entry.emit("activate")
                assert panel.search is session and not panel.playback
                deadline = time.monotonic() + 5
                while not panel.playback and not session.closed and time.monotonic() < deadline:
                    source.emit("push-buffer", Gst.Buffer.new_wrapped(raw))
                    loop = GLib.MainLoop()
                    GLib.timeout_add(100, loop.quit)
                    loop.run()
                    assert not errors, errors
                    assert tuple(panel.get_position()) == original_position
                assert panel.playback, (index, panel.status.get_text())
                point = panel.playback.guide.points[0]
                assert .38 < point.x < .47 and .5 < point.y < .62
                assert panel.playback and panel.get_window() == mapped_window
                assert not panel.capture_hidden
                assert tuple(panel.get_position()) == original_position
            panel.clear_hint()
            print(f"Verified {repeats} repeated Enter searches preserve the mapped panel position")

        # Reuse the verified Settings target as a reference on a fresh frame.
        with_save = frame.copy()
        label_y = height//2+82
        ImageDraw.Draw(with_save).text((320, label_y), "Save As", fill="black",
                                      font=ImageFont.truetype("DejaVuSans.ttf", 30))
        previous_request = session.request
        panel.entry.set_text("What did you find?")
        panel.entry.emit("activate")
        assert "Last verified request" in panel.status.get_text()
        assert session.request == previous_request
        panel.entry.set_text("Now find Save As below it")
        panel.entry.emit("activate")
        deadline = time.monotonic() + 6
        while session.question and not session.closed and time.monotonic() < deadline:
            source.emit("push-buffer", Gst.Buffer.new_wrapped(with_save.tobytes()))
            loop = GLib.MainLoop()
            GLib.timeout_add(100, loop.quit)
            loop.run()
        assert not errors, errors
        assert panel.search is session and not session.closed and not session.question
        assert session.conversation.last_query.casefold() == "find save as below settings"
        if floating:
            result = panel.playback.guide.points[0]
            assert label_y <= result.y*height <= label_y+35
        else:
            assert panel.snapshot and panel.preview_image.get_pixbuf()
        print("Verified same-source recap and relative follow-up")
        panel.clear_hint()

        session.ask("Another target")
        feed(session)
        old = session.worker
        assert old
        session.ask("Correction")
        session.finished(old, frame, {"x": .5, "y": .5})
        assert session.pending is None
        feed(session)
        assert session.worker
        panel.stop()
        assert capture.closed and not capture.pipeline and not session.worker
        assert not panel.snapshot and not panel.playback and not panel.search

        # Simulate the inference worker dying during a request. A subsequent
        # capture session must work without a stale marker or replay.
        def await_state(predicate):
            deadline = time.monotonic() + 5
            while not predicate() and time.monotonic() < deadline:
                loop = GLib.MainLoop()
                GLib.timeout_add(50, loop.quit)
                loop.run()
            assert predicate(), panel.status.get_text()

        failed = Search(panel, None)
        panel.search = failed
        failed.ask("Settings")
        feed(failed)
        failed.terminate(failed.worker)
        await_state(lambda: failed.closed)
        assert not panel.playback and not panel.snapshot
        fresh = Search(panel, None)
        panel.search = fresh
        fresh.ask("Settings")
        feed(fresh)
        await_state(lambda: fresh.pending is not None)
        feed(fresh)
        assert panel.playback or panel.snapshot
        start = time.monotonic()
        panel.stop()
        assert time.monotonic() - start < .2
        assert not panel.playback and not panel.snapshot and fresh.closed
        print("Verified inference worker crash, new-session recovery and local Stop")
    finally:
        panel.destroy()
        sys.excepthook = sys.__excepthook__


if __name__ == "__main__":
    check()
