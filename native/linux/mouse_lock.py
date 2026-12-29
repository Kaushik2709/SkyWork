"""Read-only GNOME session lock state for the cooperating fixture."""
from gi.repository import Gio, GLib

NAME = "org.gnome.ScreenSaver"
PATH = "/org/gnome/ScreenSaver"


class SessionLock:
    def __init__(self, changed):
        self.changed = changed
        self.unlocked = False
        self.generation = 0
        self.connection = None
        self.subscription = 0
        self.watch = Gio.bus_watch_name(Gio.BusType.SESSION, NAME, Gio.BusNameWatcherFlags.NONE,
                                       self.appeared, self.vanished)

    def appeared(self, connection, _name, owner):
        self.vanished()
        self.connection = connection
        self.subscription = connection.signal_subscribe(
            owner, NAME, "ActiveChanged", PATH, None, Gio.DBusSignalFlags.NONE, self.active_changed)
        generation = self.generation
        connection.call(owner, PATH, NAME, "GetActive", None, GLib.VariantType.new("(b)"),
                        Gio.DBusCallFlags.NO_AUTO_START, 1000, None, self.queried, generation)

    def queried(self, connection, result, generation):
        try:
            active, = connection.call_finish(result).unpack()
        except GLib.Error:
            return
        if generation == self.generation:
            self.set_state(not active)

    def active_changed(self, _connection, _sender, _path, _interface, _signal, args):
        self.generation += 1
        active, = args.unpack()
        self.set_state(not active)

    def set_state(self, unlocked):
        if self.unlocked != unlocked:
            self.unlocked = unlocked
            self.changed(unlocked)

    def vanished(self, *_):
        self.generation += 1
        if self.subscription:
            self.connection.signal_unsubscribe(self.subscription)
            self.subscription = 0
        self.connection = None
        self.set_state(False)

    def close(self):
        if self.watch:
            Gio.bus_unwatch_name(self.watch)
            self.watch = 0
        self.vanished()
