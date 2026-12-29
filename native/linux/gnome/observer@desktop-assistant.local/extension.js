import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const path = '/org/gnome/Shell/Extensions/DesktopAssistant';
const iface = 'org.gnome.Shell.Extensions.DesktopAssistant';
const xml = `<node><interface name="${iface}">
  <method name="Begin">
    <arg type="s" name="session" direction="out"/>
    <arg type="t" name="sequence" direction="out"/>
    <arg type="(iiii)" name="frame" direction="out"/>
  </method>
  <method name="Check">
    <arg type="s" name="session" direction="in"/>
    <arg type="i" name="frameX" direction="in"/>
    <arg type="i" name="frameY" direction="in"/>
    <arg type="b" name="hit" direction="out"/>
  </method>
  <method name="End"><arg type="s" name="session" direction="in"/></method>
  <signal name="Revoked"><arg type="s" name="session"/><arg type="s" name="reason"/></signal>
</interface></node>`;

function frame(window) {
    const {x, y, width, height} = window.get_frame_rect();
    return [x, y, width, height];
}

function available(window) {
    // Ignore the persistent Caps Lock and default Num Lock flags.
    const locks = Clutter.ModifierType.LOCK_MASK | Clutter.ModifierType.MOD2_MASK;
    return window && window === global.display.focus_window &&
        window.get_client_type() === Meta.WindowClientType.WAYLAND &&
        window.get_window_type() === Meta.WindowType.NORMAL &&
        window.showing_on_its_workspace() && !window.minimized &&
        !Main.sessionMode.isLocked && !Main.overview.visible && Main.modalCount === 0 &&
        (global.get_pointer()[2] & ~locks) === 0;
}

function deny(invocation) {
    invocation.return_dbus_error(`${iface}.Unavailable`, 'No eligible window observation');
}

export default class WindowObserver extends Extension {
    enable() {
        this._object = Gio.DBusExportedObject.wrapJSObject(xml, this);
        this._object.export(Gio.DBus.session, path);
    }

    disable() {
        this._revoke('disabled');
        this._object.unexport();
        this._object = null;
    }

    BeginAsync(_args, invocation) {
        const window = global.display.focus_window;
        console.warn('DBG', Boolean(window), window?.get_client_type(), window?.get_window_type(), window?.minimized, Main.modalCount, Main.overview.visible, Main.sessionMode.isLocked, global.get_pointer()[2]);
        if (this._session || this._pending || !available(window))
            return deny(invocation);

        const sender = invocation.get_sender();
        const boundObject = this._object;
        this._pending = true;
        // The caller owns the focused native window. Never accept a PID, a
        // title or a window handle supplied by an untrusted request.
        Gio.DBus.session.call('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'GetConnectionUnixProcessID',
            new GLib.Variant('(s)', [sender]), new GLib.VariantType('(u)'),
            Gio.DBusCallFlags.NONE, 500, null, (connection, result) => {
                this._pending = false;
                try {
                    const [pid] = connection.call_finish(result).deepUnpack();
                    if (this._object !== boundObject || !available(window) || pid !== window.get_pid())
                        return deny(invocation);
                    const token = GLib.uuid_string_random();
                    const bounds = frame(window);
                    this._session = {window, sender, token, bounds, handlers: [],
                        deadline: GLib.get_monotonic_time() + 10000000};
                    this._watch();
                    invocation.return_value(new GLib.Variant('(st(iiii))',
                        [token, window.get_stable_sequence(), bounds]));
                } catch (error) {
                    console.warn('OBSERR',error);
                    this._revoke('unavailable');
                    deny(invocation);
                }
            });
    }

    _watch() {
        const session = this._session;
        const listen = (source, signal, callback) => {
            session.handlers.push([source, source.connect(signal, callback)]);
        };
        listen(global.display, 'notify::focus-window', () => this._revoke('focus'));
        listen(Main.layoutManager, 'monitors-changed', () => this._revoke('display'));
        listen(Main.overview, 'showing', () => this._revoke('overview'));
        listen(Main.sessionMode, 'updated', () => this._revoke('session'));
        for (const signal of ['unmanaged', 'position-changed', 'size-changed', 'workspace-changed'])
            listen(session.window, signal, () => this._revoke('geometry'));
        // Conservative interruption. Never record contents, suppress an event,
        // or infer whether it came from hardware or an emulated device.
        listen(global.stage, 'captured-event', (_stage, event) => {
            if (![Clutter.EventType.ENTER, Clutter.EventType.LEAVE].includes(event.type()))
                this._revoke('activity');
            return Clutter.EVENT_PROPAGATE;
        });
        session.watch = Gio.DBus.session.watch_name(session.sender, Gio.BusNameWatcherFlags.NONE,
            null, () => this._revoke('disconnect'));
        session.expiry = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 10000, () => {
            session.expiry = 0;
            this._revoke('expired');
            return GLib.SOURCE_REMOVE;
        });
    }

    _owns(invocation, token) {
        return this._session && this._session.sender === invocation.get_sender() &&
            this._session.token === token;
    }

    CheckAsync([token, x, y], invocation) {
        if (!this._owns(invocation, token))
            return deny(invocation);
        const {window, bounds, deadline} = this._session;
        const [left, top, width, height] = bounds;
        let hit = false;
        try {
            if (GLib.get_monotonic_time() < deadline && available(window) &&
                frame(window).every((n, i) => n === bounds[i]) &&
                x >= 0 && y >= 0 && x < width && y < height) {
                const actor = window.get_compositor_private();
                const picked = global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,
                    left + x, top + y);
                hit = Boolean(actor?.mapped && picked && (picked === actor || actor.contains(picked)));
            }
        } catch {
            hit = false;
        }
        if (!hit)
            this._revoke('miss');
        invocation.return_value(new GLib.Variant('(b)', [hit]));
    }

    EndAsync([token], invocation) {
        if (!this._owns(invocation, token))
            return deny(invocation);
        this._revoke('closed');
        invocation.return_value(null);
    }

    _revoke(reason) {
        const session = this._session;
        if (!session)
            return;
        this._session = null;
        for (const [source, id] of session.handlers)
            source.disconnect(id);
        if (session.watch)
            Gio.DBus.session.unwatch_name(session.watch);
        if (session.expiry)
            GLib.Source.remove(session.expiry);
        if (reason !== 'disconnect')
            Gio.DBus.session.emit_signal(session.sender, path, iface, 'Revoked',
                new GLib.Variant('(ss)', [session.token, reason]));
    }
}
