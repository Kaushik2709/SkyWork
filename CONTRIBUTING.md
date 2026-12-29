# Contributing

Start with the [delivery sequence](IMPLEMENTATION.md#6-delivery-sequence). Use the simulator for a reproducible baseline and limit a change to one testable behavior. If a design decision affects consent, transport, storage or packaging, describe the alternatives and the evidence behind the choice.

## Local checks

Run in the project root. The toolchain file pins Rust, rustfmt and Clippy. Keep Cargo.lock under version control.

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo run --locked -p simulator
cargo build --workspace --release --locked
```

Use `cargo fmt --all` to apply formatting. Add a regression case for behavior the existing suite would miss. The simulator must remain deterministic on all supported CI hosts. Keep remote or hardware-dependent tests explicitly opt-in.

## Contribution evidence

- Name the user-visible behavior, responsible component and failure outcome.
- Record which permissions or data flows changed. Include capture and network behavior, review policy and Stop handling when relevant.
- List the commands and results. For native changes give OS, architecture, compositor or SDK, target app and grant states tested. State any remaining hardware gaps.
- Keep recordings synthetic. Do not attach personal screenshots, auth material, local profiles or private logs.
- For a new dependency, explain why it is needed, how its version is pinned, platform support and license. Include lockfile changes.
- Update instructions when setup or supported capabilities change. Preserve the dated research context as a historical reference.

Before opening the repository to contributions, the project owner must choose the distribution license and publish a private security contact.

## Visual guide checks

Run the first command with stock Python 3.10 or newer. The remaining commands open short-lived test windows on a real interactive Linux display. Use both on GNOME with XWayland. The floating check requires compositing and an X display.

```sh
python3 -m unittest discover -s apps/companion
python3 native/linux/smoke.py
python3 native/linux/smoke.py --floating
```

Confirm text input, corner placement, drag, collapse and restore at each scale supported by the release. Check clicks through the marker against a disposable local editor. Verify the physical cursor never moves during a tour. The automated test inspects the GTK pass-through flag, exercises controls and simulates a monitor change. It cannot substitute for a real hotplug or compositor-specific click test.

## Screen guidance verification

Install the runtime packages in README and DejaVu Sans for the synthetic editor. The Python suite needs Pillow and a local socket for a one-request fixture server. Run both desktop checks inside a GNOME session with XWayland.

```sh
python3 -m unittest discover -s apps/companion
python3 native/linux/vision_smoke.py
python3 native/linux/vision_smoke.py --floating
```

The smoke checks push generated RGB frames through a live GStreamer source, worker process, English OCR and the actual panel. They verify a masked canary, replacement of pending work and Stop. For real portal verification, share a disposable editor showing “Settings”, find that label, correct a query, stop from the system indicator and verify the panel clears. Repeat with a monitor and inspect the pointer location under fractional scaling. Record picker cancellation, resize and stale-frame results separately.
