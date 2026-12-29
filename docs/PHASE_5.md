# Phase 5 — Linux scoped mouse control

**Status** — The local broker, cooperating GTK fixture, AT-SPI semantic adapter, headless GNOME Shell 50.1 observer extension, opt-in RemoteDesktop/EIS handshake diagnostic, and a private wlroots 0.19 `wl_pointer` workspace (100/100 verified per action, 100 Stop trials at 1.025 ms p95, zero canary events or held buttons) are implemented and verified. The separate opt-in `--desktop-control` mode sends input to stock GNOME’s main desktop using a monitor grant. Its window targeting is best effort. See the [main desktop verification](../IMPLEMENTATION.md#gnome-main-desktop-control-verification--2026-12-27).

**Goal** — Let the user direct one mouse action at a time inside a supported window they opened and selected. The assistant proposes the target and action, the user approves it locally, and the assistant reports what it can verify afterward.

## 1. New thread handoff

Start the thread in the `desktop-assistant` project directory and use this prompt.

> Implement Phase 5 using docs/PHASE_5.md as the scope and acceptance plan. Read the project and native Linux AGENTS.md files first. Begin with the GNOME Wayland capability probe and the disposable fixture. Check the existing phase completion gate and record any user-authorized deferral. Enable hover, single left-click, double left-click and bounded scroll only where the window, target, input delivery and interruption checks pass. Keep unsupported configurations in Guide mode. Run the applicable tests and update the plan with evidence and remaining blockers.

Read [project instructions](../AGENTS.md), [native boundaries](../native/AGENTS.md), [Linux adapter instructions](../native/linux/AGENTS.md), [Rust instructions](../crates/AGENTS.md), and [security model](../SECURITY.md). Treat the broader scoped-input section in [IMPLEMENTATION.md](../IMPLEMENTATION.md) as the original architecture milestone. This document defines the revised Linux Phase 5 scope.

Work from the application directory and keep research archive files separate. The user confirmed physical microphone use after the Phase 4 fix. The [Phase 4 record](../IMPLEMENTATION.md#phase-4--linux-voice-interaction) still lists formal acceptance checks. Apply the existing phase completion gate and record any deferral the user explicitly authorizes.

## 2. What the assistant can do after Phase 5

The initial acceptance target is Ubuntu GNOME x86-64 on native Wayland using an already-open disposable GTK fixture. Add supported apps and configurations to the support matrix after native tests for those specific actions. Existing XWayland floating guidance remains available. Record XWayland-hosted targets, KDE, wlroots, mixed DPI, additional monitors and packaged builds independently.

| Action | Example user request | Expected result on a supported target |
|---|---|---|
| Hover | “Hover over the info icon.” | Move the actual pointer to the verified control. Verify the pointer or hover state where the adapter exposes it. Report a tooltip only if it appears. |
| Single left-click | “Click the Appearance tab.” | Activate an approved control with a known in-window effect. Verify the tab selection or a similarly observable state change. |
| Double left-click | “Double-click the word Example.” | Select the word in a supported text surface. Deliver one sequence of two left clicks and verify the selection. |
| Bounded scroll | “Scroll down a little in this list.” | Scroll the verified container a short distance along a supported axis. Verify that its position or visible contents changed. Report a confirmed edge of the container as already at the limit. |

The user can issue a supported request as text or submit an editable transcript through the existing F8 flow. Each request proposes one action. A new request and approval are required for the next action. Guide mode stays available for targets that the assistant can locate but cannot safely control.

**Scope exclusions** — Application launching, app switching by the assistant, new-window workflows, desktop and dock controls, right-click and context menus, drag-and-drop, typing, keyboard shortcuts, shell commands, and automatic or multi-step execution. A double-click that selects a word is in scope. A double-click on a file, shortcut or folder with a launch or navigation effect is outside the initial allowlist. Application launching and broader in-app work belong to a proposed later phase.

## 3. User flow

1. The user opens the application themselves and selects its window. The assistant starts in Guide mode and shows the selected application and window.
2. The user explicitly enables mouse control for that window. Request only the input and capture capabilities required by the platform. A screen share by itself grants guidance.
3. The user requests an action. The panel shows its action, target and expected outcome, such as **Click Appearance tab · Switches tabs in Mouse Control Test**. A guidance marker can help the user review the target.
4. The user approves once in the panel. If interacting with the panel changes focus, keep delivery disabled during the expected transition from the review panel back to the selected window. Reject an intervening focus change to any other application and revalidate when the user returns. Require a new approval if the proposal, grant, geometry or target changes, or the approval expires. Never raise or switch applications automatically.
5. The broker verifies the active grant, current target, position and input state immediately before dispatch. The adapter sends the approved event sequence. An independent observation checks the result.
6. The panel reports **Verified**, **Already at limit**, **Cancelled**, **Blocked**, **Failed**, or **Outcome unknown**, with a short reason where useful. An uncertain result requires a new review before another attempt.

Keep the selected scope, pending action and Stop visible and accessible. Stop, permission loss, unsafe focus change, physical takeover, screen lock or a broken control channel disarm the broker. Pending requests and unused approvals are invalidated. The only held input released by the broker is input it owns. When an event already reached the compositor, it may have taken effect. Report the observed or uncertain result and suppress the rest of the sequence.

Use a short, visible lease measured by a monotonic clock. Start with a proposed 60-second control lease and a 10-second approval window. Treat those values as implementation defaults to validate with the fixture, especially the time needed to return focus to the target. Expiry leaves guidance available when its separate capture grant remains valid.

## 4. Architecture and dispatch rules

| Layer | Responsibility |
|---|---|
| GTK panel | User intent, window selection, local consent, action review, status and Stop. Keep GTK mutations on the main context. |
| Existing recognition and guide path | Locate and display candidates. A returned point, OCR match or AT-SPI label is candidate evidence. It cannot grant control. |
| Local policy and broker | Own grants, typed action validation, approval consumption, interruption and event dispatch. Keep Stop independent of inference, capture and review queues. |
| Native adapter | Probe capability, resolve the actual target, map coordinates, enforce delivery scope, track physical interruption and release assistant-held input. |
| Result verifier | Check fresh target state or fixture instrumentation and return a bounded outcome. Store content-free status and timing only. |

### Proposed records

Use bounded typed records and existing geometry and session primitives where applicable. Keep authoritative time and permissions local.

- **Grant** carries a session and generation, trusted app and window identity, allowed pointer actions and expiry.
- **Observation** carries the stream and frame identity, capture time, geometry revision and the evidence identifying the control or scroll container.
- **Proposal** carries a request ID and revision, observation reference, action ID and one action. The payload is a hover, single click, double-click or scroll with direction, axis and bounded amount. Resolve targets locally. Reject unsupported verbs, extra steps, invalid amounts and out-of-bounds coordinates.
- **Approval** binds the exact action, target, generation, revision and expiry to a local consent event. Consume it before yielding control to platform dispatch. Duplicate and stale requests produce zero additional effects.
- **Receipt** carries the opaque action ID, terminal status, reason and timing. Report partial sequences and unknown outcomes. Never replay an action after a timeout, crash or missing acknowledgement.

Begin with deterministic local parsing and fixture-specific targets. Existing vision and accessibility readings may help locate a control after target verification is available. Keep the provider outside the grant, approval and broker channels. Any optional provider assistance uses the existing consent and masking path. Offline text and voice requests must work with networking disabled.

### Wayland scope and input isolation

- Probe portal versions, available pointer devices and source types without opening a permission prompt. Interface discovery establishes availability only. The development GNOME system previously advertised RemoteDesktop, ScreenCast, GlobalShortcuts and ConnectToEIS.
- For the real adapter, follow the Linux instructions. Create a RemoteDesktop session, select pointer devices and one window source through ScreenCast on that session, and start through RemoteDesktop. Verify the actual device grant, returned source and stream. Connect through EIS where supported or use documented portal methods if they satisfy the same acceptance checks. Close the session and descriptors on cancellation, startup failure, revocation and shutdown. See the [RemoteDesktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html) and [ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) interfaces.
- Prove window identity, that input reaches the approved window, and that physical takeover can be detected. Test overlapping windows, focus changes around dispatch, geometry changes and compositor cancellation with two controlled fixtures. A window capture grant, a screen coordinate or a title match alone cannot establish input delivery scope. A shortcut interface alone cannot establish physical takeover detection.
- Confirm a positive action and target allowlist. Use known controls whose effects remain inside the selected window. Reject unknown or ambiguous controls, launchers and desktop surfaces, actions that may open an application or switch windows, and sensitive or destructive controls. Recheck button and modifier state where it affects the action. Keep a capability in Guide mode if available APIs cannot prove its requirements.
- Map through the active source geometry using stream-local coordinates and the live crop and transform. Reject padding, ambiguity, stale geometry, and hidden or occluded targets. Verify the mapping on the actual backend. Test scale, rotation and display change as supported.
- Keep EIS ownership with the broker, disconnected from the inference worker. Authenticate the local control channel and disarm on peer loss. Use an input path independent of inference delays for Stop and physical takeover. Validate any emergency shortcut before relying on it.
- A compositor-independent window-control guarantee may be unavailable. A fixture that reports which events it received is sufficient for fixture coverage only. If the native adapter cannot prove live isolation or takeover for general apps, keep those apps in Guide mode and record the concrete blocker. Do not substitute a global input path.

### Action-specific behavior

- **Hover** moves to a verified in-window point. Test tooltips and hover-triggered menus. Skip controls where a hover could activate an out-of-scope surface.
- **Single click** resolves one allowlisted control and sends one press and release. Recheck state where clicking toggles a value. If the desired state is already known and no event is needed, report it as verified without sending a click.
- **Double-click** uses the desktop double-click timing on an allowlisted target. Recheck cancellation and target validity before the second click. If the first click changes focus, target or scope, suppress the second. Keep button-down ownership explicit so cancellation or cleanup cannot leave the button held.
- **Scroll** bounds the displacement and event count. Authorize one direction and one target container. Recheck between events if multiple events are used. Stop at the requested amount or a verified edge. Disable horizontal scrolling on targets without a proven horizontal path.

## 5. Implementation sequence

| Step | Work | Exit check |
|---|---|---|
| 5.1 — Baseline and probe | Check the phase gate and capture existing test results. Record GNOME, compositor, portal and input backend versions. Inspect the existing screen capture lifecycle, fresh-frame checks and read-only AT-SPI adapter. | Report actual capabilities separately from advertised interfaces. Identify how window identity, input delivery and takeover will be proven. |
| 5.2 — Policy and broker | Add typed action records, local grants, one-use approval, deadlines, cancellation, receipts and cleanup. Reuse existing session/geometry rules and add a fake input adapter. | Tests show denied, stale, repeated and malformed requests produce zero events. Stop and disconnect invalidate queued work. |
| 5.3 — Fixture and review | Add a disposable GTK window with a tooltip, safe tab control, known word and scroll pane, plus a second window that counts accidental events. Add an instrumented test adapter and connect the GTK review flow. | A full local request, approval, execution and result runs against synthetic data. Approval dismissal, expiry and wrong-target cases produce zero events. |
| 5.4 — Native hover and click | Implement real pointer scope and mapping, then enable hover and single click individually once verified. | The fixture observes the expected hover or click. Occlusion, focus changes, lock and portal closure block later events. |
| 5.5 — Native double-click and scroll | Add bounded sequences, verification and interruption between events. | Select the fixture word and scroll the intended pane. Interruption suppresses the next event and leaves no held input. |
| 5.6 — Integration and acceptance | Connect the supported typed commands and reviewed F8 transcripts. Regress existing guide, visibility, Stop and voice behavior. Run native acceptance and update documentation. | Publish a per-action support matrix, latency and event counts. List unverified combinations and leave them in Guide mode. |

### Mouse gesture expansion

1. Extend the private compositor and local broker to handle right and middle buttons, in-window drag, and horizontal scrolling. Check both drag endpoints against the approved surface and track the specific button so Stop can clear its hold.
2. Surface the reviewed pointer target and drag destination in the companion workspace. Verify each gesture by reading the fixture's resulting state. Gate supported actions by adapter.
3. Add verified click actions to the regular GNOME Text Editor adapter. Bind them to the selected window and the accessible control and confirm the opened state. Translate editor double-click word requests into word selection and state that effect in the review.
4. Run pointer acceptance in the private compositor and review-path tests on GNOME. Report actual pointer delivery and accessibility effects per configuration. Application launching belongs to the next phase.

The user expanded Phase 5 to include these pointer gestures. On stock GNOME Wayland, the regular editor path uses targeted accessibility operations. Workspace pointer events stay on the private seat. Desktop-wide controls and cross-window drags require a backend with window-bound delivery and takeover detection.

## 6. Acceptance and evidence

Use synthetic text and the disposable window pair. Count broker dispatch attempts and actual events received by each fixture. Use positive assertions for verified state plus negative assertions for wrong-window and unauthorized effects.

| Area | Required scenarios |
|---|---|
| Success | Hover exposes the expected state, one click changes a tab, double-click selects the sample word, and scroll changes position in the intended container. Check a verified scroll edge. |
| Approval | Denied or dismissed permission, expired grant and approval, duplicate delivery, malformed payload, altered target or amount, and a new user request while review is open. |
| Scope | Wrong window, wrong app instance, title collision, overlap, hidden target, pointer on launcher, window closes or moves, modal dialog appears, display changes, and uncertain coordinates. |
| Interruption | Mouse takeover, held button or modifier, Stop before and during event sequences, portal denial and revocation, display lock, inference stall, capture stall, broken broker channel, and clean shutdown twice. |
| Recovery | Adapter error before dispatch, failure after the first click, known effect with missing acknowledgement, unknown result, and restart. Confirm a fresh grant and approval are needed after disarm. |
| Regression | Ordinary Find, Follow, Wayland preview, XWayland floating guidance, typed input and F8 transcript review. Run the local flow with networking disabled. |

Apply the [roadmap measurement gates](../IMPLEMENTATION.md#7-measurement-and-release-gates) to the scoped actions. Target at least 95 verified completions per 100 valid native tasks per supported combination. Report outcomes per action and report unsupported tasks separately. Run 1,000 simulated cancellation races and 100 native interruptions per supported platform. Require zero wrong-window, unauthorized or post-cancellation dispatches, zero duplicate executions and zero held input after cleanup. Measure p95 from local Stop to broker disarm and require under 100 ms. Report actions already committed to the OS separately. A failed safety gate keeps the affected capability in Guide mode.

Run applicable project checks from `desktop-assistant`.

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo run --locked -p simulator
cargo build --workspace --release --locked
python3 -m unittest discover -s apps/companion
python3 -m unittest discover -s native/linux
python3 native/linux/smoke.py
python3 native/linux/smoke.py --floating
python3 native/linux/vision_smoke.py
python3 native/linux/vision_smoke.py --floating
```

Run `GDK_BACKEND=wayland python3 native/linux/companion.py --mouse-fixture smoke` for the cooperating review flow, `GDK_BACKEND=wayland python3 native/linux/mouse_acceptance.py` for the in-process GTK acceptance harness, and `python3 native/linux/mouse_probe.py` for prompt-free portal discovery. Record commit or build ID, distro, architecture, GNOME and compositor versions, portal versions, display and scale, requested and actual grants, adapter versions, per-action counts, Stop latency and defects. Record skipped or blocked commands explicitly. Test results belong in the implementation milestone. Keep personal captures, user text, credentials and recordings out of evidence.

Phase 5 is ready when the four declared actions pass on the initial supported configuration, the project's applicable acceptance threshold is met, and the documented safety checks pass for every enabled capability. Broader application coverage can be added per verified action. If the backend lacks required isolation, report which actions ran only in the fixture and which remain in Guide mode.
