"""Nautilus search and folder activation through its GNOME search provider."""

from collections import Counter
from dataclasses import dataclass
from time import monotonic

from gi.repository import Gio, GLib

from application_map import snapshot
from desktop_targets import _children, inspect_foreground

APP_ID = "org.gnome.Nautilus.desktop"
BUS = "org.gnome.Nautilus"
PATH = "/org/gnome/Nautilus/SearchProvider"
INTERFACE = "org.gnome.Shell.SearchProvider2"
DBUS = "org.freedesktop.DBus"
FILE_MANAGER = "org.freedesktop.FileManager1"
FILE_MANAGER_PATH = "/org/freedesktop/FileManager1"
MAX_RESULTS = 256
_CALL_FLAGS = Gio.DBusCallFlags.NO_AUTO_START


@dataclass(frozen=True)
class SearchResult:
    uri: str
    names: frozenset[str]
    folder: bool


@dataclass(frozen=True)
class FolderOffer:
    name: str
    uri: str
    row: str


class FilesSearch:
    def __init__(self, window, text, check, cancellable):
        self.text = text
        self.pid = window.pid
        self.a11y_bus = window.bus
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, cancellable)
        self.cancellable = cancellable
        self.owner = self._dbus("GetNameOwner", BUS, "(s)", check)[0]
        pid = self._dbus("GetConnectionUnixProcessID", self.owner, "(u)", check)[0]
        if pid != self.pid:
            raise RuntimeError("The Files search service does not own the confirmed window")

    def _dbus(self, method, name, result_type, check):
        check()
        return self.bus.call_sync(
            DBUS, "/org/freedesktop/DBus", DBUS, method, GLib.Variant("(s)", (name,)),
            GLib.VariantType.new(result_type), _CALL_FLAGS, 1000, self.cancellable,
        ).unpack()

    def _call(self, method, args, result_type, check):
        check()
        return self.bus.call_sync(
            self.owner, PATH, INTERFACE, method, args, GLib.VariantType.new(result_type),
            _CALL_FLAGS, 4000, self.cancellable,
        ).unpack()

    def owns(self, window):
        return window.pid == self.pid and window.bus == self.a11y_bus

    def existing_windows(self, expected):
        def inspect(target, root, _atspi):
            if target.identity != expected.identity or target.protected or not self.owns(target):
                return None
            return frozenset(
                (target.bus, window.path, target.pid)
                for window in _children(root.get_application(), monotonic() + .5)
            )

        identities = inspect_foreground(inspect)
        if not identities or expected.identity not in identities:
            raise RuntimeError("Could not confirm the Files windows before switching views")
        return identities

    def launch(self, check):
        self._call("LaunchSearch", GLib.Variant("(asu)", ([self.text], 0)), "()", check)

    def results(self, check):
        reply, = self._call("GetInitialResultSet", GLib.Variant("(as)", ([self.text],)), "(as)", check)
        if len(reply) > MAX_RESULTS:
            raise RuntimeError("Too many search results · narrow the search")
        results = []
        for uri in dict.fromkeys(reply):
            check()
            if len(uri) > 4096 or not uri.startswith("file:///"):
                continue
            file = Gio.File.new_for_uri(uri)
            if not file.is_native():
                continue
            name = file.get_basename()
            if not name or not name.isprintable() or name.startswith("."):
                continue
            try:
                info = file.query_info(
                    "standard::display-name,standard::type",
                    Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, self.cancellable)
            except GLib.Error:
                check()
                continue
            display = info.get_display_name()
            names = frozenset(label for label in (name, display) if label and label.isprintable())
            folder = info.get_file_type() == Gio.FileType.DIRECTORY
            results.append(SearchResult(uri, names, folder))
        return results

    @staticmethod
    def has_search_field(mapped):
        return any(control.role in {"entry", "search box"} and "editable" in control.states
                   for control in mapped.controls)

    @staticmethod
    def result_rows(mapped):
        # Nautilus exposes its result grid as cells and its sidebar as list items.
        return [control for control in mapped.controls if control.role == "table cell"]

    @classmethod
    def confirmed_results(cls, mapped, results):
        if not cls.has_search_field(mapped):
            return False
        labels = {row.name for row in cls.result_rows(mapped)}
        if not results:
            return not labels and any(control.name == "No Results Found" for control in mapped.controls)
        return any(
            labels & (result.names | {f"{name}. Folder" if result.folder else f"{name}. File"
                                      for name in result.names})
            for result in results
        )

    @classmethod
    def first_folder(cls, mapped, results):
        if not cls.has_search_field(mapped):
            raise RuntimeError("Return to the confirmed Files search results")
        folders = {}
        files = set()
        for result in results:
            for name in result.names:
                if result.folder:
                    for label in (name, f"{name}. Folder"):
                        folders.setdefault(label, []).append((name, result.uri))
                else:
                    files.update((name, f"{name}. File"))

        rows = cls.result_rows(mapped)
        counts = Counter(row.name for row in rows)
        for row in rows:
            candidates = folders.get(row.name, [])
            if not candidates:
                if row.name and row.name not in files:
                    raise RuntimeError("The visible results no longer match the search")
                continue
            if (row.name in files or len(candidates) != 1 or counts[row.name] != 1 or not row.object_path
                    or "sensitive" not in row.states):
                raise RuntimeError("The first matching folder is ambiguous or unavailable")
            name, uri = candidates[0]
            return FolderOffer(name, uri, row.object_path)
        raise RuntimeError("No matching folder is visible in Files")

    def open_folder(self, offer, check):
        check()
        self.bus.call_sync(
            self.owner, FILE_MANAGER_PATH, FILE_MANAGER, "ShowFolders",
            GLib.Variant("(ass)", ([offer.uri], "")), GLib.VariantType.new("()"),
            _CALL_FLAGS, 4000, self.cancellable,
        )

    def search_view(self, window, results, prior):
        if not self.owns(window) or window.identity in prior:
            return False
        mapped = snapshot(window)
        return bool(mapped and self.confirmed_results(mapped, results))

    def folder_view(self, window, offer, prior, check):
        if not self.owns(window) or window.identity in prior:
            return False
        mapped = snapshot(window)
        if mapped is None or mapped.title != offer.name or self.has_search_field(mapped):
            return False
        check()
        locations, = self.bus.call_sync(
            self.owner, FILE_MANAGER_PATH, "org.freedesktop.DBus.Properties", "Get",
            GLib.Variant("(ss)", (FILE_MANAGER, "OpenLocations")), GLib.VariantType.new("(v)"),
            _CALL_FLAGS, 1000, self.cancellable,
        ).unpack()
        return offer.uri in locations
