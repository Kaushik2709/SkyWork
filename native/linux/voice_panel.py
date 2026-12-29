"""Push-to-talk controls. Speech never invokes a command directly."""
import threading
from gi.repository import Gtk, Gdk, GLib
from voice_io import DEFAULT_UNLOAD, UNLOAD_OPTIONS, Listener, Narrator, devices, installed


def _unload_label(seconds):
    return f"{seconds // 60}m"


class VoiceControls:
    def __init__(self, panel, button, describe):
        self.panel = panel
        self.describe = describe
        self.device = self.held = None
        self.enabled = False
        self.wait_timer = 0
        self.draft = False
        self.listener = Listener(self.report, self.review, unload_timeout=DEFAULT_UNLOAD)
        self.narrator = Narrator(self.report)
        self.mic = button("audio-input-microphone-symbolic", "Choose microphone (Shift+F8)", self.click)
        self.mic.connect("button-press-event", self.press)
        self.mic.connect("button-release-event", self.release)
        self.unload_btn = Gtk.Button(label=_unload_label(self.listener.unload_timeout))
        self.unload_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.unload_btn.get_style_context().add_class("unload")
        self.unload_btn.set_valign(Gtk.Align.CENTER)
        self.unload_btn.connect("clicked", lambda *_: self.cycle_unload())
        self._update_unload_button()
        self.sound = button("audio-volume-muted-symbolic", "Read Gemini explanations aloud", self.toggle)
        panel.controls.add(self.mic)
        panel.controls.add(self.unload_btn)
        panel.controls.add(self.sound)
        self.label = Gtk.Label(xalign=0, name="voice")
        self.label.set_no_show_all(True)
        panel.box.add(self.label)
        panel.connect("focus-out-event", self.blur)
        panel.connect("key-release-event", self.key_up)
        panel.entry.connect("changed", self.edited)

    def report(self, text):
        if self.panel.destroying:
            return
        self.label.set_text(text)
        self.label.set_visible(bool(text))
        style = self.mic.get_style_context()
        if self.listener.turn and self.listener.turn.phase == "recording":
            style.add_class("recording")
        else:
            style.remove_class("recording")
        if self.panel.desktop_control:
            turn = self.listener.turn
            self.panel.desktop_control.show_voice_state(turn.phase if turn else None)
        if not self.panel.search and not self.panel.playback:
            active = bool(self.listener.turn)
            icon = "media-playback-stop-symbolic" if active else "go-up-symbolic"
            self.panel.go.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            self.describe(self.panel.go, "Stop voice input (Escape)" if active else "Show pointer")
        if not text:
            self.panel.resize(1, 1)

    def _update_unload_button(self):
        current = self.listener.unload_timeout
        next_index = (UNLOAD_OPTIONS.index(current) + 1) % len(UNLOAD_OPTIONS)
        following = UNLOAD_OPTIONS[next_index]
        self.unload_btn.set_label(_unload_label(current))
        self.describe(
            self.unload_btn,
            f"Voice model and paused mic timeout: {current // 60} min "
            f"(click to switch to {following // 60} min)")

    def cycle_unload(self):
        current = self.listener.unload_timeout
        next_index = (UNLOAD_OPTIONS.index(current) + 1) % len(UNLOAD_OPTIONS)
        self.set_unload_timeout(UNLOAD_OPTIONS[next_index])
        if not self.listener.turn:
            self.report(f"Release model and paused mic after {self.listener.unload_timeout // 60} min idle")

    def set_unload_timeout(self, seconds):
        self.listener.set_unload_timeout(seconds)
        self._update_unload_button()

    def click(self):
        if not self.device:
            self.choose()

    def choose(self):
        self.listener.close_paused()
        self.cancel()
        if not installed():
            self.report("Run python3 native/linux/setup_voice.py first")
            return
        dialog = Gtk.Dialog(title="Voice input", transient_for=self.panel, modal=True)
        dialog.add_button("Disable", Gtk.ResponseType.REJECT)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        accept = dialog.add_button("Use microphone", Gtk.ResponseType.OK)
        accept.set_sensitive(False)
        box = dialog.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)
        box.add(Gtk.Label(label="Hold F8 or the mic for up to 12 seconds.\n"
                          "English speech is transcribed locally. Review before Enter.\n"
                          "Submitted text uses your selected vision provider."))
        choices = Gtk.ComboBoxText()
        box.add(choices)
        unload_row = Gtk.Box(spacing=8)
        unload_row.add(Gtk.Label(label="Release model and paused mic after:"))
        unload_choice = Gtk.ComboBoxText()
        for seconds in UNLOAD_OPTIONS:
            unload_choice.append(str(seconds), f"{seconds // 60} minutes")
        unload_choice.set_active_id(str(self.listener.unload_timeout))
        unload_row.add(unload_choice)
        box.add(unload_row)
        info = Gtk.Label(label="Checking available microphones…")
        box.add(info)
        closed = threading.Event()

        def fill(items):
            if closed.is_set():
                return False
            for key, name in items:
                choices.append(key, name)
            if items:
                choices.set_active(0)
                if self.device:
                    choices.set_active_id(self.device)
                accept.set_sensitive(True)
            info.set_text("Right-click the mic to change or disable it." if items else
                          "No unmuted input available · check pactl and audio settings")
            return False

        def probe():
            try:
                items = devices()
            except Exception:
                items = []
            GLib.idle_add(fill, items)

        threading.Thread(target=probe, daemon=True).start()
        dialog.show_all()
        response = dialog.run()
        closed.set()
        if response == Gtk.ResponseType.OK:
            self.device = choices.get_active_id()
            selected = unload_choice.get_active_id()
            if selected:
                self.set_unload_timeout(int(selected))
        elif response == Gtk.ResponseType.REJECT:
            self.device = None
        dialog.destroy()
        self.describe(self.mic, "Hold to speak (F8) · right-click for settings" if self.device
                      else "Choose microphone (Shift+F8)")
        if self.device:
            self.report("Hold F8 or the mic to speak")

    def press(self, _, event):
        if event.button == 3:
            self.choose()
            return True
        if event.button == 1 and self.device:
            self.begin("mouse")
        return False

    def release(self, _, event):
        if event.button == 1:
            self.finish("mouse")
        return False

    def key_down(self, event):
        if not self.held:
            if not self.device or event.state & Gdk.ModifierType.SHIFT_MASK:
                self.choose()
            else:
                self.begin("key")
        return True

    def key_up(self, _, event):
        if event.keyval == Gdk.KEY_F8:
            self.finish("key")
            return True
        return False

    def begin(self, origin):
        p = self.panel
        if self.held or not self.device or p.compact or p.destroying:
            return
        if p.entry.get_text():
            self.report("Clear the entry before speaking")
            return
        if p.search and (p.search.follow or not p.search.expiry):
            self.report("Finish Follow or source selection first")
            return
        self.cancel()
        if p.search:
            p.search.interrupt()
            p.sharing("Sharing · voice input")
        elif p.playback:
            p.stop()
        self.held = origin
        if self.narrator.lock.locked():
            self.report("Stopping readout · keep holding")
            self.wait_timer = GLib.timeout_add(40, self.wait_quiet, GLib.get_monotonic_time())
        else:
            self.listen()

    def wait_quiet(self, start):
        if self.narrator.lock.locked():
            if GLib.get_monotonic_time()-start < 1000000:
                return True
            self.report("Readout still active · try again")
        elif self.held:
            self.listen()
        self.wait_timer = 0
        return False

    def listen(self):
        try:
            self.listener.start(self.device)
        except (ImportError, ValueError):
            self.cancel()
            self.report("Check GStreamer audio support")

    def finish(self, origin):
        if self.held == origin:
            self.held = None
            if self.wait_timer:
                self.cancel()
            else:
                self.listener.release()

    def review(self, text):
        if self.panel.destroying or self.panel.entry.get_text():
            return
        self.panel.entry.set_text(text)
        self.draft = True
        self.panel.entry.grab_focus()
        self.panel.entry.set_position(-1)
        self.report("Review · Enter to submit or edit")

    def edited(self, *_):
        self.draft = False
        if self.listener.turn or self.label.get_visible():
            self.cancel()
        if self.panel.entry.get_text():
            self.narrator.cancel()

    def blur(self, *_):
        self.listener.close_paused()
        if self.listener.turn or self.held:
            self.cancel()
            self.report("Voice cancelled · focus changed")
        return False

    def toggle(self):
        self.enabled = not self.enabled
        icon = "audio-volume-high-symbolic" if self.enabled else "audio-volume-muted-symbolic"
        self.sound.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        self.describe(self.sound, "Mute explanations" if self.enabled else "Read Gemini explanations aloud")
        if not self.enabled:
            self.narrator.cancel()
        elif self.panel.answer.get_visible():
            self.speak(self.panel.answer.get_text())

    def speak(self, text):
        if self.enabled and not self.held and not self.listener.turn and not self.panel.entry.get_text():
            self.narrator.read(text)

    def cancel(self):
        self.held = None
        if self.wait_timer:
            GLib.source_remove(self.wait_timer)
            self.wait_timer = 0
        self.listener.cancel()
        self.narrator.cancel()
        if self.label.get_visible():
            self.report("")

    def shutdown(self):
        self.cancel()
        self.listener.shutdown()
