"""Read-only portal discovery. No permission requests or input delivery."""
import json
from xml.etree import ElementTree

from gi.repository import Gio, GLib

BUS = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
PROPERTIES = {
    "RemoteDesktop": ("version", "AvailableDeviceTypes"),
    "ScreenCast": ("version", "AvailableSourceTypes"),
    "GlobalShortcuts": ("version",),
    "InputCapture": ("version", "SupportedCapabilities"),
}


def probe():
    result = {
        "advertised": {},
        "actual_grant": "not requested",
        "control": "guide only",
        "reason": "Selected-window delivery and physical takeover are unverified",
    }
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        result["reason"] = "Session bus unavailable"
        return result

    def call(interface, method, args=None):
        return bus.call_sync(BUS, ROOT, interface, method, args, None,
                             Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]

    for name, allowed in PROPERTIES.items():
        interface = "org.freedesktop.portal." + name
        try:
            data = call("org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (interface,)))
        except GLib.Error:
            data = {}
        result["advertised"][name] = {key: data[key] for key in allowed if type(data.get(key)) is int}
    try:
        xml = ElementTree.fromstring(call("org.freedesktop.DBus.Introspectable", "Introspect"))
        result["advertised"]["RemoteDesktop"]["ConnectToEIS"] = any(
            method.get("name") == "ConnectToEIS"
            for method in xml.findall("./interface[@name='org.freedesktop.portal.RemoteDesktop']/method")
        )
    except (GLib.Error, ElementTree.ParseError):
        pass
    return result


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
