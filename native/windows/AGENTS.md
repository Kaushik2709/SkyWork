# Windows adapter

Use an interactive, standard-user session. Keep the native window, Windows.Graphics.Capture frame pool and UI Automation work on appropriate threads. Document COM apartment initialization, event revocation and shutdown order.

- Initialize the graphics picker with the owning HWND. On capture closure, resize, DPI or display change, retire prior observations and recreate affected surfaces.
- Bind a window to process lifetime and current foreground state. HWND reuse must invalidate earlier grants. Convert through per-monitor DPI and virtual-desktop geometry once.
- Prefer a verified UI Automation pattern. Check the target state before toggling. For permitted input fallback validate the entire SendInput result. Treat partial delivery as uncertain and pause. Respect integrity boundaries, protected prompts and secure desktop transitions.
- Keep named pipes restricted to the intended user session. Verify the expected peer before accepting privileged requests.

Test x64 and ARM64 separately. Cover mixed DPI, negative monitor origins, target restart, keyboard layout changes, lock, remote session transitions and a standard-user attempt against a protected window. Verify clean install, upgrade, rollback, uninstall and absence of leftover startup registrations in an MSIX test profile.

[Windows screen capture](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/screen-capture) · [SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)
