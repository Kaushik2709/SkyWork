"""Installed graphical app launches and read-only foreground evidence for Linux."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic

import gi
from gi.repository import Gio, GLib

try:
    gi.require_version("GioUnix", "2.0")
    from gi.repository import GioUnix
    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo


COMMAND_SURFACES = frozenset({
    "alacritty", "bash", "cmd", "dash", "deno", "dmenu", "env", "fish", "foot",
    "fuzzel", "ghostty", "gmrun", "gnome-console", "gnome-shell", "gnome-terminal",
    "gnome-terminal-server", "kgx", "kitty", "konsole", "krunner", "ksh",
    "lua", "node", "perl", "pkexec", "powershell", "ptyxis", "pwsh", "python", "python3",
    "rofi", "ruby", "sh", "st", "sudo", "terminal", "terminator", "tilix", "tmux",
    "ulauncher", "wezterm", "wezterm-gui", "wofi", "xfce4-terminal", "x-terminal-emulator",
    "xterm", "yakuake", "zellij", "zsh",
})
COMMAND_CATEGORIES = frozenset({"ConsoleOnly", "TerminalEmulator"})
ACCESS_ERRORS = (GLib.Error, ImportError, OSError, RuntimeError, AttributeError, TypeError, ValueError)
FOCUS_LOCK = Lock()


@dataclass(frozen=True)
class InstalledApp:
    id: str
    name: str
    aliases: frozenset[str]
    filename: str
    commandline: str
    browser: bool = False


@dataclass(frozen=True)
class ForegroundTarget:
    application: str
    pid: int
    bus: str
    path: str
    bounds: tuple[int, int, int, int] | None = None
    protected: bool = False
    editable: bool | None = None
    executable: str = ""
    dialog: bool = False

    @property
    def identity(self):
        return self.bus, self.path, self.pid


def _name(value):
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def _command_surface(value):
    name = _name(value)
    components = name.split(".")
    return (name in COMMAND_SURFACES or components[-1] in COMMAND_SURFACES
            or (len(components) > 1 and components[0] in COMMAND_SURFACES
                and all(part.isdecimal() for part in components[1:])))


def _display_alias(value):
    name = _name(value)
    name = re.sub(r"\s*\((?:beta|alpha|nightly|preview|canary)\)$", "", name)
    name = re.sub(r"\s+(?:web|desktop)$", "", name)
    name = re.sub(r"\s+\d+$", "", name)
    return name.strip()


def _browser_alias(value):
    name = _name(value)
    for suffix in (" web browser", " browser", "-browser-stable", "-browser"):
        if name.endswith(suffix):
            return name.removesuffix(suffix)
    return name


def _snapshot(info):
    if not isinstance(info, DesktopAppInfo) or not info.should_show() or info.get_is_hidden():
        return None
    app_id, name, filename = info.get_id(), info.get_display_name(), info.get_filename()
    if not app_id or not app_id.endswith(".desktop") or not name or not filename:
        return None
    categories = set((info.get_categories() or "").split(";"))
    if info.get_boolean("Terminal") or categories & COMMAND_CATEGORIES:
        return None
    commandline = info.get_commandline() or ""
    executable = info.get_executable() or ""
    if commandline:
        # Gio owns Exec expansion. Inspect only the installed application metadata.
        try:
            _, argv = GLib.shell_parse_argv(commandline)
            executable = argv[0]
        except (GLib.Error, IndexError):
            return None
    executable = Path(executable).name if executable else ""
    raw_aliases = (app_id, app_id.removesuffix(".desktop"), name, info.get_name(),
                   executable, info.get_startup_wm_class())
    if any(_command_surface(alias) for alias in raw_aliases):
        return None
    aliases = set(filter(None, map(_name, raw_aliases)))
    short_name = _display_alias(name)
    if short_name:
        aliases.add(short_name)
    words = _name(name).split()
    if len(words) == 3 and all(word.isalnum() for word in words):
        aliases.add(f"{words[0][0]}{words[1][0]} {words[2]}")
    browser = "WebBrowser" in categories
    if browser:
        aliases.update(filter(None, map(_browser_alias, raw_aliases)))
    return InstalledApp(app_id, name, frozenset(aliases), filename, commandline, browser)


class AmbiguousApp(ValueError):
    """More than one installed graphical app matches the requested name."""


def resolve_app(name):
    """Find one exact visible installed app by display name, desktop ID or local alias."""
    if not isinstance(name, str) or not name.isprintable() or not 0 < len(name) <= 100:
        raise ValueError("Use the name of an installed graphical app")
    query = _name(name)
    matches = {}
    for info in Gio.AppInfo.get_all():
        app = _snapshot(info)
        if app and (query in app.aliases or (query == "chrome" and app.id == "google-chrome.desktop")):
            matches[app.id] = app
    if not matches:
        raise ValueError("No installed graphical app matches that name")
    if len(matches) != 1:
        raise AmbiguousApp("Several installed apps match that name · specify the full app name")
    return next(iter(matches.values()))


def launch_app(app, context=None):
    """Request the reviewed installed app's normal activation with zero arguments."""
    if not isinstance(app, InstalledApp):
        raise ValueError("Resolve an installed app before launching")
    info = DesktopAppInfo.new(app.id)
    if _snapshot(info) != app:
        raise ValueError("The installed app changed · review it again")
    try:
        if not info.launch([], context):
            raise RuntimeError("The desktop did not accept the app launch")
    except GLib.Error:
        raise RuntimeError("The desktop could not launch the app") from None
    return True


def matches_app(target, app):
    """Compare independently observed app names and executable names with a local launch record."""
    if target is None or app is None:
        return False
    normalize = _browser_alias if app.browser else _name
    return any(normalize(value) in app.aliases for value in (target.application, target.executable))


def is_browser(target):
    if not target:
        return False
    for info in Gio.AppInfo.get_all():
        app = _snapshot(info)
        if app and app.browser and matches_app(target, app):
            return True
    return False


def _children(node, deadline, *, optional=False):
    count = node.get_child_count()
    if count < 0 and optional:
        return
    if not 0 <= count <= 128:
        raise RuntimeError("Unexpected accessibility tree")
    for index in range(count):
        if monotonic() >= deadline:
            raise RuntimeError("Accessibility inspection timed out")
        child = node.get_child_at_index(index)
        if child is None:
            if optional:
                continue
            raise RuntimeError("Accessibility tree changed")
        yield child


def _focused_control(window, atspi):
    collection = window.get_collection_iface()
    if collection is None:
        return None, False
    all_match = atspi.CollectionMatchType.ALL
    states = atspi.StateSet.new([atspi.StateType.FOCUSED])
    rule = atspi.MatchRule.new(states, all_match, {}, all_match, [], all_match, [], all_match, False)
    controls = collection.get_matches(rule, atspi.CollectionSortOrder.CANONICAL, 4, True)
    editable = []
    for control in controls:
        control.clear_cache()
        state = control.get_state_set()
        if not state.contains(atspi.StateType.FOCUSED) or state.contains(atspi.StateType.DEFUNCT):
            continue
        if control.get_role() in (atspi.Role.PASSWORD_TEXT, atspi.Role.TERMINAL):
            return False, True
        editable.append(state.contains(atspi.StateType.EDITABLE))
    return editable[0] if len(editable) == 1 else None, False


def _bounds(window, atspi, coordinate=None):
    component = window.get_component_iface()
    if component is None:
        return None
    try:
        rect = component.get_extents(atspi.CoordType.SCREEN if coordinate is None else coordinate)
        if 0 < rect.width <= 16384 and 0 < rect.height <= 16384:
            return rect.x, rect.y, rect.width, rect.height
    except ACCESS_ERRORS:
        pass
    return None


def _foreground(atspi, point, inspect=None):
    deadline = monotonic() + 0.8
    candidates = []
    roles = (atspi.Role.FRAME, atspi.Role.WINDOW, atspi.Role.DIALOG, atspi.Role.ALERT)
    required = (atspi.StateType.ACTIVE, atspi.StateType.SHOWING, atspi.StateType.VISIBLE)
    for app in _children(atspi.get_desktop(0), deadline):
        for window in _children(app, deadline, optional=True):
            window.clear_cache()
            states = window.get_state_set()
            role = window.get_role()
            if (role in roles and all(states.contains(flag) for flag in required)
                    and not states.contains(atspi.StateType.DEFUNCT)):
                candidates.append((app, window, role, states.contains(atspi.StateType.FOCUSED)))
    overlapping = len(candidates) > 1
    if overlapping:
        candidates = [candidate for candidate in candidates if candidate[3]]
    if len(candidates) != 1 or monotonic() >= deadline:
        return None
    app, window, role, _ = candidates[0]
    pid, bus, path = app.get_process_id(), app.app.bus_name, window.path
    if pid <= 0 or window.get_process_id() != pid or not bus.startswith(":") or not path.startswith("/"):
        return None
    bounds = _bounds(window, atspi)
    if point is not None:
        if bounds is None:
            return None
        x, y = point
        left, top, width, height = bounds
        if not (left <= x < left + width and top <= y < top + height):
            return None
    application = " ".join((app.get_name() or "").split())[:100]
    try:
        executable = Path(os.readlink(f"/proc/{pid}/exe")).name
    except OSError:
        executable = ""
    protected = _command_surface(application) or _command_surface(executable)
    editable = None
    if not protected:
        try:
            editable, protected = _focused_control(window, atspi)
        except ACCESS_ERRORS:
            pass
    window.clear_cache()
    states = window.get_state_set()
    if (not all(states.contains(flag) for flag in required)
            or states.contains(atspi.StateType.DEFUNCT)
            or (overlapping and not states.contains(atspi.StateType.FOCUSED))):
        return None
    target = ForegroundTarget(application, pid, bus, path, bounds, protected, editable, executable,
                              dialog=role == atspi.Role.DIALOG)
    return target if inspect is None else inspect(target, window, atspi)


def _observe(point=None, inspect=None):
    try:
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi

        with FOCUS_LOCK:
            Atspi.set_timeout(120, 120)
            return _foreground(Atspi, point, inspect)
    except ACCESS_ERRORS:
        return None


def foreground(point=None):
    """Observe one active AT-SPI window. Optional point bounds do not establish compositor hit testing."""
    return _observe(point)


def inspect_foreground(inspect):
    """Inspect descendants of the unique active window under the AT-SPI lock."""
    return _observe(inspect=inspect)
