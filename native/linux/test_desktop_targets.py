from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

from desktop_targets import (
    DesktopAppInfo, ForegroundTarget, _foreground, _snapshot, launch_app, matches_app,
    resolve_app,
)


class InstalledAppTests(unittest.TestCase):
    def desktop_entry(self, app_id, name, extra="", program="/usr/bin/true"):
        temporary = self.enterContext(TemporaryDirectory())
        path = Path(temporary, app_id)
        path.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec={program}\n{extra}")
        return DesktopAppInfo.new_from_filename(str(path))

    def test_resolves_unique_installed_name_and_desktop_id(self):
        app = self.desktop_entry("org.example.Browser.desktop", "Sample Web Browser",
                                 "Categories=Network;WebBrowser;\n")
        with patch("desktop_targets.Gio.AppInfo.get_all", return_value=[app]):
            self.assertEqual(resolve_app("Sample").id, "org.example.Browser.desktop")
            self.assertEqual(resolve_app("org.example.Browser.desktop").name, "Sample Web Browser")
            installed = resolve_app("Sample Web Browser")
        target = ForegroundTarget("Sample Browser", 42, ":1.42", "/frame")
        self.assertTrue(matches_app(target, installed))
        self.assertFalse(matches_app(ForegroundTarget("Other Browser", 42, ":1.42", "/frame"), installed))

    def test_rejects_ambiguity_hidden_entries_and_command_launchers(self):
        first = self.desktop_entry("org.example.First.desktop", "Sample")
        second = self.desktop_entry("org.example.Second.desktop", "Sample")
        with patch("desktop_targets.Gio.AppInfo.get_all", return_value=[first, second]):
            with self.assertRaisesRegex(ValueError, "Several installed apps"):
                resolve_app("Sample")
        for arguments in ({"extra": "NoDisplay=true\n"}, {"extra": "Terminal=true\n"},
                          {"extra": "Categories=TerminalEmulator;\n"},
                          {"program": '/usr/bin/sh -c "true"'}):
            app = self.desktop_entry("org.example.Blocked.desktop", "Sample", **arguments)
            self.assertIsNone(_snapshot(app))

    def test_installed_display_name_can_supply_an_abbreviation(self):
        editor = self.desktop_entry("org.example.Editor.desktop", "Sample Studio Editor")
        with patch("desktop_targets.Gio.AppInfo.get_all", return_value=[editor]):
            self.assertEqual(resolve_app("SS Editor").id, "org.example.Editor.desktop")

    def test_chrome_short_name_uses_installed_entry_without_relaxing_window_match(self):
        chrome = self.desktop_entry("google-chrome.desktop", "Google Chrome", "Categories=WebBrowser;\n")
        with patch("desktop_targets.Gio.AppInfo.get_all", return_value=[chrome]):
            app = resolve_app("Chrome")
            self.assertEqual(app, resolve_app("Google Chrome"))
            self.assertFalse(matches_app(ForegroundTarget("Other", 42, ":1.42", "/frame", executable="chrome"), app))

    def test_display_suffix_aliases_preserve_ambiguity_rejection(self):
        preview = self.desktop_entry("org.example.Tool.desktop", "Sample Tool (Beta)")
        web = self.desktop_entry("org.example.SuiteWeb.desktop", "Sample Suite Web")
        desk = self.desktop_entry("org.example.SuiteDesk.desktop", "Sample Suite Desktop")
        numbered = self.desktop_entry("org.example.Db.desktop", "SampleDB 4")
        with patch("desktop_targets.Gio.AppInfo.get_all", return_value=[preview, web, desk, numbered]):
            self.assertEqual(resolve_app("Sample Tool").id, "org.example.Tool.desktop")
            self.assertEqual(resolve_app("SampleDB").id, "org.example.Db.desktop")
            with self.assertRaisesRegex(ValueError, "Several installed apps"):
                resolve_app("Sample Suite")

    def test_launch_sends_no_arguments_and_rejects_changed_descriptor(self):
        info = self.desktop_entry("org.example.Sample.desktop", "Sample")
        reviewed = _snapshot(info)
        original = Mock()
        original.launch.return_value = True
        context = object()
        with patch.object(DesktopAppInfo, "new", return_value=original), patch(
                "desktop_targets._snapshot", side_effect=[reviewed, None]):
            self.assertTrue(launch_app(reviewed, context))
            with self.assertRaisesRegex(ValueError, "changed"):
                launch_app(reviewed, context)
        original.launch.assert_called_once_with([], context)


class ForegroundTests(unittest.TestCase):
    def node(self, role, states=(), children=(), pid=42):
        node = Mock()
        node.get_role.return_value = role
        node.get_state_set.return_value.contains.side_effect = set(states).__contains__
        node.get_child_count.return_value = len(children)
        node.get_child_at_index.side_effect = tuple(children).__getitem__
        node.get_process_id.return_value = pid
        return node

    def desktop(self, roles, active_windows=1):
        controls = [self.node(role, (Atspi.StateType.FOCUSED, Atspi.StateType.EDITABLE))
                    for role in roles]
        window = self.node(Atspi.Role.FRAME, (Atspi.StateType.ACTIVE, Atspi.StateType.SHOWING,
                                             Atspi.StateType.VISIBLE))
        window.path = "/frame"
        window.get_component_iface.return_value.get_extents.return_value = SimpleNamespace(
            x=60, y=30, width=800, height=500)
        window.get_collection_iface.return_value.get_matches.return_value = controls
        app = self.node(Atspi.Role.APPLICATION, children=[window] * active_windows)
        app.get_name.return_value = "Sample"
        app.app = SimpleNamespace(bus_name=":1.42")
        return self.node(Atspi.Role.DESKTOP_FRAME, children=[app]), window

    def test_unique_active_window_identity_and_optional_bounds(self):
        desktop, _ = self.desktop([Atspi.Role.ENTRY])
        with patch.object(Atspi, "get_desktop", return_value=desktop), patch(
                "desktop_targets.os.readlink", return_value="/usr/bin/sample"):
            target = _foreground(Atspi, (61, 31))
            self.assertIsNone(_foreground(Atspi, (20, 31)))
        self.assertEqual(target.identity, (":1.42", "/frame", 42))
        self.assertTrue(target.editable)
        self.assertFalse(target.protected)
        self.assertFalse(target.dialog)

    def test_marks_active_dialog_from_accessibility_role(self):
        desktop, window = self.desktop([])
        window.get_role.return_value = Atspi.Role.DIALOG
        with patch.object(Atspi, "get_desktop", return_value=desktop):
            target = _foreground(Atspi, None)
        self.assertTrue(target.dialog)

    def test_ambiguous_focus_cannot_be_resolved_by_point(self):
        desktop, window = self.desktop([], active_windows=2)
        with patch.object(Atspi, "get_desktop", return_value=desktop):
            self.assertIsNone(_foreground(Atspi, (61, 31)))
        window.get_collection_iface.assert_not_called()

    def test_unique_focused_window_resolves_overlapping_active_reports(self):
        desktop, first = self.desktop([])
        app = desktop.get_child_at_index(0)
        flags = (Atspi.StateType.ACTIVE, Atspi.StateType.SHOWING, Atspi.StateType.VISIBLE, Atspi.StateType.FOCUSED)
        second = self.node(Atspi.Role.DIALOG, flags)
        second.path = "/dialog"
        second.get_component_iface.return_value = None
        second.get_collection_iface.return_value = None
        app.get_child_count.return_value = 2
        app.get_child_at_index.side_effect = (first, second).__getitem__
        with patch.object(Atspi, "get_desktop", return_value=desktop):
            target = _foreground(Atspi, None)
        self.assertEqual(target.path, "/dialog")
        self.assertTrue(target.dialog)
        first.get_state_set.return_value.contains.side_effect = set(flags).__contains__
        with patch.object(Atspi, "get_desktop", return_value=desktop):
            self.assertIsNone(_foreground(Atspi, None))

    def test_unreadable_other_app_does_not_hide_unique_active_window(self):
        desktop, _ = self.desktop([Atspi.Role.ENTRY])
        unready = self.node(Atspi.Role.APPLICATION)
        unready.get_child_count.return_value = -1
        desktop.get_child_count.return_value = 2
        desktop.get_child_at_index.side_effect = [unready, desktop.get_child_at_index.side_effect(0)]
        with patch.object(Atspi, "get_desktop", return_value=desktop), patch(
                "desktop_targets.os.readlink", return_value="/usr/bin/sample"):
            target = _foreground(Atspi, None)
        self.assertIsNotNone(target)
        self.assertEqual(target.application, "Sample")

    def test_protects_passwords_and_terminals(self):
        for role in (Atspi.Role.PASSWORD_TEXT, Atspi.Role.TERMINAL):
            desktop, _ = self.desktop([role])
            with patch.object(Atspi, "get_desktop", return_value=desktop), patch(
                    "desktop_targets.os.readlink", return_value="/usr/bin/sample"):
                self.assertTrue(_foreground(Atspi, None).protected)
        desktop, window = self.desktop([])
        with patch.object(Atspi, "get_desktop", return_value=desktop), patch(
                "desktop_targets.os.readlink", return_value="/usr/bin/ptyxis"):
            self.assertTrue(_foreground(Atspi, None).protected)
        window.get_collection_iface.assert_not_called()
