# Linux adapter

Build guide mode on Wayland first. Record the desktop, compositor, portal implementation and interface versions alongside test results.

1. Resolve the user session bus and portal capabilities. Keep request handles, portal session lifetime and PipeWire stream lifetime explicit. Handle cancellation and Closed signals even during startup.
2. For guide mode use ScreenCast CreateSession, SelectSources, Start and OpenPipeWireRemote. Restrict capture to granted nodes. Offer a marked in-app preview if absolute overlay placement is unavailable.
3. For control use a RemoteDesktop session and SelectDevices with ScreenCast SelectSources on that session. Start through RemoteDesktop. Check actual devices and streams. Use ConnectToEIS with libei where supported or supported portal methods within the grant.
4. Keep PipeWire callbacks bounded. Transfer a safe reference or copy before requeuing. Handle format changes, cursor metadata, stream-local coordinates, scaling, rotation and output removal. Keep GTK updates on its main context.
5. Treat AT-SPI as a separate semantic capability. Require a reliable target match. Provide guide-only fallback when input isolation, target identity or takeover detection cannot be established. Keep X11 a separate explicit backend.

Test GNOME and KDE Wayland separately, then a named wlroots compositor. Test the packaged Flatpak as well as development builds. Record cancellation, portal restart, screen lock, changed monitor scale and missing permissions. Keep each backend's status independent.

[ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) · [RemoteDesktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html)

The initial shell uses GTK 3 because it provides the X11 window positioning and click-through APIs used by the opt-in overlay. Keep the default preview available under native Wayland. Read the root README for commands. Run both GTK smoke checks on a composited GNOME session after changing panel behavior. Keep the guide data in apps/companion independent of GTK, event injection and provider SDKs. The visual marker must never grab the keyboard, intercept the mouse or be interpreted as permission to act.

## Screen search

ScreenCast owns the portal session, PipeWire FD and GStreamer pipeline. Search owns lookup lifetime and frame validation. Keep all GTK mutations on the main loop. Each replacement must invalidate pre-request frames and old workers. Use the portable Locator contract in apps/companion/vision.py for new providers. Keep local OCR the default. Require an explicit choice for any network provider and validate its output as data. Preserve normalized geometry, local privacy masks, cancellation, deadlines and the in-panel fallback. Run the vision smoke checks and record which real portal and provider combinations were exercised.
