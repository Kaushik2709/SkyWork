"""ScreenCast portal and latest-only PipeWire frame delivery on the GTK context."""
import math
import os
import secrets
import time
import threading

import gi
gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import Gio, GLib, Gst, GstApp, GstVideo
from PIL import Image
from platform_contract import CaptureCapabilities, MAX_EDGE, MAX_PIXELS

BUS = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
CAST = "org.freedesktop.portal.ScreenCast"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"
FLAGS = Gio.DBusCallFlags.NONE


def token():
    return "guide_" + secrets.token_hex(12)


def stream_target(node, properties):
    """Prefer the persistent PipeWire object serial on ScreenCast v6."""
    if "pipewire-serial" in properties:
        serial = properties["pipewire-serial"]
        if type(serial) is not int or not 0 < serial < 2**64:
            raise ValueError("Invalid stream serial")
        return f"target-object={serial}"
    if type(node) is not int or not 0 < node < 2**32 - 1:
        raise ValueError("Invalid stream node")
    return f"path={node}"


def mask_regions(frame, masks):
    for left, top, right, bottom in masks:
        frame.paste("black", (int(left * frame.width), int(top * frame.height),
                              math.ceil(right * frame.width), math.ceil(bottom * frame.height)))


def read_frame(sample, masks=()):
    info = GstVideo.VideoInfo.new_from_caps(sample.get_caps())
    width, height = info.width, info.height
    if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 17000000):
        raise ValueError("Unsupported source dimensions")
    buffer = sample.get_buffer()
    meta = GstVideo.buffer_get_video_meta(buffer)
    layout = meta or info
    stride, offset = layout.stride[0], layout.offset[0]
    # Padding after the last scanline is optional. Bound the copy even
    # when a source advertises an unusually large row stride.
    length = stride * (height - 1) + width * 3
    if (info.finfo.name != "RGB" or stride < width * 3 or stride > 65536
            or length > 64 * 1024 * 1024 or offset + length > buffer.get_size()):
        raise ValueError("Invalid frame layout")
    raw = buffer.extract_dup(offset, length)
    frame = Image.frombytes("RGB", (width, height), raw, "raw", "RGB", stride)
    # Mask before resampling so private pixels cannot bleed past a scaled edge.
    mask_regions(frame, masks)
    scale = min(MAX_EDGE / max(width, height), math.sqrt(MAX_PIXELS / (width * height)))
    if scale < 1:
        frame = frame.resize((max(1, int(width * scale)), max(1, int(height * scale))),
                             Image.Resampling.LANCZOS)
    return frame, (width, height)


def sample_time(sample, running_time, now):
    """Map stream presentation time to the local monotonic clock."""
    pts = sample.get_buffer().pts
    segment = sample.get_segment()
    if (running_time == Gst.CLOCK_TIME_NONE or pts == Gst.CLOCK_TIME_NONE
            or not segment or segment.format != Gst.Format.TIME):
        return None
    timestamp = segment.to_running_time(Gst.Format.TIME, pts)
    if timestamp == Gst.CLOCK_TIME_NONE or timestamp > running_time + Gst.SECOND // 10:
        return None
    return now - max(0, running_time - timestamp) / Gst.SECOND


class ScreenCast:
    def __init__(self, on_frame, on_error, needs_frame=lambda: True, masks=()):
        self.masks = tuple(masks)
        self.needs_frame = needs_frame
        self.accept_after = 0
        self.epoch = 0
        self.owner_subscription = 0
        self.decoding = False
        self.last_pts = None
        self.on_frame = on_frame
        self.on_error = on_error
        self.closed = False
        self.bus = self.session = self.pending = None
        self.subscription = self.close_subscription = 0
        self.pipeline = self.sink = self.fd = None
        self.timer = 0
        self.dimensions = None
        self.properties = {}
        self.capabilities = None
        self.window_only = False

    def start(self, window_only=False):
        self.window_only = window_only
        Gst.init(None)
        self.timer = GLib.timeout_add_seconds(60, self.timeout)
        Gio.bus_get(Gio.BusType.SESSION, None, self.connected)

    def timeout(self):
        self.timer = 0
        self.fail("Sharing timed out")
        return False

    def connected(self, _, result):
        if self.closed:
            return
        try:
            self.bus = Gio.bus_get_finish(result)
            self.owner_subscription = self.bus.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                "/org/freedesktop/DBus", BUS, Gio.DBusSignalFlags.NONE, self.owner_changed)
            self.bus.call(BUS, ROOT, "org.freedesktop.DBus.Properties", "GetAll",
                          GLib.Variant("(s)", (CAST,)), GLib.VariantType.new("(a{sv})"),
                          FLAGS, 5000, None, self.probed)
        except GLib.Error:
            self.fail("Desktop portal unavailable")

    def owner_changed(self, bus, sender, path, interface, signal, params):
        name, previous, current = params.unpack()
        if name == BUS and previous and previous != current:
            self.fail("Desktop portal restarted · share again")

    def probed(self, bus, result):
        if self.closed:
            return
        try:
            properties, = bus.call_finish(result).unpack()
            types = properties["AvailableSourceTypes"]
            self.capabilities = CaptureCapabilities(properties["version"], bool(types & 1), bool(types & 2))
            if self.window_only and not self.capabilities.window:
                self.fail("Window sharing unavailable")
                return
            if not (self.capabilities.monitor or self.capabilities.window):
                self.fail("No supported screen source")
                return
            self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
            session_id = token()
            self.session = f"{ROOT}/session/{self.sender}/{session_id}"
            self.request("CreateSession", "", (), {
                "session_handle_token": GLib.Variant("s", session_id)}, self.created)
        except (GLib.Error, KeyError, TypeError, ValueError):
            self.fail("ScreenCast capability unavailable")

    def request(self, method, signature, args, options, callback, portal=CAST):
        request_id = token()
        path = f"{ROOT}/request/{self.sender}/{request_id}"
        self.pending = path
        options["handle_token"] = GLib.Variant("s", request_id)

        def response(bus, sender, object_path, interface, signal, params):
            if self.closed or self.pending != path:
                return
            self.pending = None
            bus.signal_unsubscribe(self.subscription)
            self.subscription = 0
            code, values = params.unpack()
            if code:
                self.fail("Sharing cancelled" if code == 1 else "Sharing denied")
                return
            try:
                callback(values)
            except (GLib.Error, KeyError, TypeError, ValueError, OSError):
                self.fail("Unsupported portal response")

        def acknowledged(bus, result):
            if self.closed:
                return
            try:
                actual, = bus.call_finish(result).unpack()
                if actual != path:
                    self.close_object(actual, REQUEST)
                    self.fail("Unsupported portal version")
            except GLib.Error:
                self.fail("Screen sharing unavailable")

        self.subscription = self.bus.signal_subscribe(
            BUS, REQUEST, "Response", path, None, Gio.DBusSignalFlags.NONE, response)
        self.bus.call(BUS, ROOT, portal, method,
                      GLib.Variant("(" + signature + "a{sv})", (*args, options)),
                      GLib.VariantType.new("(o)"), FLAGS, 10000, None, acknowledged)

    def created(self, results):
        if results["session_handle"] != self.session:
            raise ValueError("Unexpected session")
        self.close_subscription = self.bus.signal_subscribe(
            BUS, SESSION, "Closed", self.session, None, Gio.DBusSignalFlags.NONE,
            lambda *_: self.fail("Sharing ended"))
        self.request("SelectSources", "o", (self.session,), {
            "types": GLib.Variant("u", 2 if self.window_only else int(self.capabilities.monitor) | (2 * int(self.capabilities.window))),
            "multiple": GLib.Variant("b", False),
        }, self.selected)

    def selected(self, _):
        self.request("Start", "os", (self.session, ""), {}, self.started)

    def started(self, results):
        (stream,) = results["streams"]
        node, self.properties = stream
        if self.window_only and self.properties.get("source_type") != 2:
            self.fail("Expected a window share")
            return
        self.target = stream_target(node, self.properties)
        self.bus.call_with_unix_fd_list(
            BUS, ROOT, CAST, "OpenPipeWireRemote", GLib.Variant("(oa{sv})", (self.session, {})),
            GLib.VariantType.new("(h)"), FLAGS, 10000, None, None, self.opened)

    def opened(self, bus, result):
        if self.closed:
            return
        try:
            reply, descriptors = bus.call_with_unix_fd_list_finish(result)
            self.fd = descriptors.get(reply.unpack()[0])
            self.stream(f"pipewiresrc fd={self.fd} {self.target} do-timestamp=true keepalive-time=500")
        except (GLib.Error, OSError, RuntimeError, ValueError, AttributeError):
            self.fail("Check PipeWire and GStreamer")

    def stream(self, source):
        self.pipeline = Gst.parse_launch(
            source + " ! queue max-size-buffers=1 leaky=downstream ! "
            "videorate drop-only=true max-rate=8 ! "
            "videoconvert ! video/x-raw,format=RGB ! "
            "appsink name=frames max-buffers=1 drop=true sync=false enable-last-sample=false")
        self.sink = self.pipeline.get_by_name("frames")
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Could not start stream")
        if self.timer:
            GLib.source_remove(self.timer)
        self.last_frame = time.monotonic()
        self.timer = GLib.timeout_add(150, self.poll)

    def poll(self):
        if self.closed:
            return False
        try:
            message = self.pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if message or time.monotonic() - self.last_frame > 6:
                self.fail("Screen stream interrupted")
                return False
            sample = self.sink.try_pull_sample(0)
            if sample:
                caps = sample.get_caps().get_structure(0)
                size = (caps.get_value("width"), caps.get_value("height"))
                if self.dimensions and self.dimensions != size:
                    self.fail("Source resized · share again")
                    return False
                self.dimensions = size
                now = time.monotonic()
                captured = sample_time(sample, self.pipeline.get_current_running_time(), now)
                if captured is None or captured < self.accept_after or now - captured > 1:
                    return True
                pts = sample.get_buffer().pts
                if self.last_pts is not None and pts <= self.last_pts:
                    return True
                self.last_pts = pts
                self.last_frame = now
                if not self.decoding and self.needs_frame():
                    self.decoding = True
                    threading.Thread(target=self.decode, args=(sample, captured, self.epoch),
                                     daemon=True).start()
            return not self.closed
        except Exception:
            self.fail("Cannot read selected source")
            return False

    def invalidate(self):
        self.epoch += 1
        self.accept_after = time.monotonic()
        if self.sink:
            self.sink.try_pull_sample(0)

    def decode(self, sample, captured, epoch):
        # Keep the GstSample reference alive until read_frame owns a copy of its pixels.
        try:
            frame, _ = read_frame(sample, self.masks)
        except Exception:
            frame = None
        GLib.idle_add(self.deliver, frame, captured, epoch)

    def deliver(self, frame, captured, epoch):
        self.decoding = False
        if self.closed or epoch != self.epoch or captured < self.accept_after:
            return False
        try:
            if frame is None:
                self.fail("Cannot decode screen frame")
            elif time.monotonic() - captured <= 1 and self.needs_frame():
                self.on_frame(frame, self.properties)
        except Exception:
            self.fail("Screen guidance failed")
        return False

    def close_object(self, path, interface):
        self.bus.call(BUS, path, interface, "Close", None, None, FLAGS, 2000, None, None)

    def fail(self, reason):
        if not self.closed:
            callback = self.on_error
            self.close()
            callback(reason)

    def close(self):
        if self.closed:
            return
        self.closed = True
        # Release bound Search callbacks immediately, including when a
        # queued decode owns this capture until its idle delivery.
        self.on_frame = self.on_error = self.needs_frame = None
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.bus:
            for subscription in (self.subscription, self.close_subscription, self.owner_subscription):
                if subscription:
                    self.bus.signal_unsubscribe(subscription)
            if self.pending:
                self.close_object(self.pending, REQUEST)
            if self.session:
                self.close_object(self.session, SESSION)
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = self.sink = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
