# macOS adapter

Use an original bundle identifier and an explicit deployment target. Record Xcode, SDK, target OS and hardware. Keep SwiftUI and AppKit window state on the main actor. Place capture and encoding on bounded queues.

- Use ScreenCaptureKit with content filtering and a visibly selected target. Exclude hint windows from the observed surface. Invalidate frame identity when the display, Retina scale, orientation or selected window changes.
- Separate screen, microphone and Accessibility permissions. Query status again on return from System Settings. A dismissed panel is never a grant. Keep typed guidance usable when mic access is denied.
- Prefer Accessibility actions for a verified control. Revalidate the frontmost app and target window. Pause on protected input or ambiguous focus. Allow event synthesis only for eligible interactive targets.
- Use an app-scoped shortcut first. If a login helper becomes necessary, register it visibly through ServiceManagement, verify the peer on XPC, resolve shortcut collisions with the user and exercise removal after upgrade.

Test a signed build with a clean profile, denial, revocation, shortcut conflict, multiple displays, Spaces changes, sleep, quit and relaunch. Check signature, entitlements, notarization and stable consent behavior after update. Report Apple Silicon and Intel results independently.

[ScreenCaptureKit](https://developer.apple.com/documentation/screencapturekit) · [ServiceManagement](https://developer.apple.com/documentation/servicemanagement/smappservice)
