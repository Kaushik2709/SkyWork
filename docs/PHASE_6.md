# Phase 6 · Linux application-aware control

SkyDive launches installed graphical apps, confirms the active window, and uses live accessibility data and masked screenshots for desktop tasks. Each fresh lookup is tied to the confirmed window. Stop, permission loss, or a new launch clears saved application context.

## Dynamic requests

Start `python3 native/linux/companion.py --desktop-control --floating --gemini`, click **Control**, and choose the monitor in GNOME's picker. In **Review**, try **Open Settings, check whether Bluetooth is on, and turn it on only if it is off**.

SkyDive retains the goal, constraints, and completion criteria. Gemini chooses one action using the current window, its visible controls and states, a masked window image when available, and the effects observed so far. SkyDive rechecks the window before sending input. If the interface changes, the companion can read it again and choose a new action. Completion requires an available source of evidence. A request that opens a document in another app can continue after you approve the newly confirmed window.

The live loop has a 16-decision limit and runs within the desktop task deadline. Each decision can use the Gemini API. The picker notice describes the images and accessibility data that may be shared. If the initial Gemini request fails, SkyDive can fall back to a complete offline command sequence in Review. If a provider failure interrupts the live loop, SkyDive reports it and stops the task.

When a Wayland app reports unusable pointer coordinates and offers no matching accessibility action, SkyDive can replan using a keyboard route in the confirmed window or ask you to open the required control.

If a click or keypress opens an unexpected dialog, SkyDive can ask to continue when AT-SPI confirms that the dialog belongs to the same process and accessibility connection. Approval is required before SkyDive reads the dialog or sends input to it.

When apps briefly report overlapping active windows, SkyDive requires a unique focused candidate and rechecks its state before accepting it. A closed window from a previous task can be reopened through a new reviewed launch. The floating panel leaves launched apps free to use the desktop session's configured graphics backend.

## Use the Files workflow

1. Start `python3 native/linux/companion.py --desktop-control` and click **Control**. Approve the GNOME picker when prompted.
2. Enter **Open Files and search for invoices**. Approve opening Files, then approve the indexed search. Nautilus searches its indexed locations and opens a results window.
3. After SkyDive confirms the results, enter **Open the first matching folder**. Review the named folder. SkyDive checks visible results again and confirms both the new active window and the folder URI reported by Files.

Files uses Nautilus's search provider and file manager interfaces on the session bus. SkyDive checks that the provider belongs to the confirmed Files window and compares its local search results with the visible order. Duplicate names or changed rows require a new request. File URIs and accessibility handles stay local. Gemini mode can share eligible visible file names as accessibility labels.

## General application controls

| Capability | Behavior |
|---|---|
| Launch | Resolve a unique installed app with Gio. Reuse its active window when possible and verify a newly launched window before follow-up input. |
| Live map | Read visible roles, labels, states and available geometry from the confirmed window. Rebuild after input and before the next decision. Omit masked and off-monitor controls from Gemini observations. |
| Screen understanding | Check matched labels against OCR and crop the masked frame to the verified window for visual lookup and outcome checks. Report ambiguous targets. |
| Semantic actions | When an app reports unreliable screen coordinates, supported buttons, menu items and tabs can use their targeted AT-SPI action after review. Verify a changed accessibility state when the control exposes one. |
| Other operations | Reuse the reviewed pointer, scroll, drag and keyboard paths where the adapter can establish scope. If the result cannot be confirmed, report it as unverified. |

Nautilus on the tested Wayland session reported search controls at screen origin despite nonzero window-relative offsets. Positional actions on those coordinates are blocked. Its indexed search and folder opening use targeted D-Bus operations and generate no virtual pointer or keyboard input.

## Verification

The native Files smoke uses an isolated D-Bus session, a disposable profile and synthetic indexed files. It runs the actual Desktop Control task path, with simulated approvals and monitor frames. Nautilus, its search provider and AT-SPI are live.

```sh
dbus-run-session -- env SKYDIVE_ISOLATED_FILES_SMOKE=1 GDK_BACKEND=wayland python3 native/linux/files_search_smoke.py
```

On Ubuntu 26.04.1 x86-64, GNOME Shell 50.1, Nautilus 50.2.2 and GTK 4.22.4, the Files smoke verified indexed search, cancellation at folder review, opening the first visible matching folder, and the empty-results state. A separate disposable GTK 4 fixture verified that a semantic toggle changed its AT-SPI state and invalidated a stale review. The fixture ran 100 cancellations before AT-SPI dispatch and observed no state change. The earlier Calculator probe verified a Gio launch and an accessibility map of 63 controls.

The live Gemini worker chose the correct branch on two synthetic Settings screens. It proposed clicking Bluetooth when off and reported completion when already on. Scripted Gemini decisions carried a conditional task across the real Files search and folder windows, using simulated approvals and frames. Controller fixtures also exercised a document opening in another app, a dialog appearing during inference, and provider loss on a compound Brave request.

The portable Python suite passed 117 tests and the Linux suite passed 158 tests. GTK and offline vision smoke checks passed in native Wayland and XWayland floating mode. The in-process dispatch fixture ran 1,000 simulated cancellation races and measured 0.004 ms p95 disarm. The existing shared simulator binary passed. The pinned Rust toolchain was unavailable for fresh checks.

An isolated X11/Xvfb third-party app matrix (disposable profiles and synthetic pages/PDFs, live Gemini, simulated approvals and frames) verified 8 of 10 runs across Brave (`B5`, `B6`), Google Chrome (`C4`, `C5`, `C6`), qpdfview (`Q1`, `Q3`), and VLC (`V3`). Normalizing Chromium's volatile `page tab` memory-usage suffix eliminated false `TargetChanged` retries in Brave (`B5`: 6→4 requests) and Chrome's completion check (`C4`: 6→5 requests). The remaining Chrome retry reflected a genuine post-launch focus change (`0→15` controls). `V4` opened VLC's Help menu, then Gemini clicked through to the `About` dialog without `opens_window: true` and the focus guard stopped further input. `X1` (Cursor) hit genuine post-launch animation/map churn followed by Gemini `503` on `gemini-3.5-flash-lite` and a 14s timeout on `gemini-3.6-flash`. On this key, `gemini-3.5-flash-lite` serves most live requests (with intermittent `429`/`503`), while `gemini-3.6-flash` and `gemini-3.5-flash` frequently time out or return `503`.

The dialog handoff fix passed 117 portable and 162 Linux tests. An isolated X11 trial with real VLC and scripted decisions verified that both clicks landed, the About dialog required its own approval, and the next decision used the approved dialog. A live Gemini trial on the same fixture reached and observed the approved dialog. Both Gemini models returned HTTP 503 on the request to read the version.

After the launch and focus fixes, 117 portable and 164 Linux tests passed. The isolated X11 fixture published its AT-SPI bus address before launch. Live Gemini completed cold starts for VLC and Brave with simulated approvals. It read VLC 3.0.23 Vetinari from About and read the heading of a synthetic page in Brave. A headless GNOME Wayland probe confirmed a qpdfview cold start through Gio. The same probe did not confirm Brave via its default launcher, and native Wayland VLC provided no accessible window in the fixture.

## Remaining acceptance

Apply the [roadmap measurement gates](../IMPLEMENTATION.md#7-measurement-and-release-gates) to additional app workflows and supported desktop configurations. Compare the static and live planners with the same Gemini model across paraphrased requests, delayed responses, unexpected dialogs, and workflows that span apps. Score verified completions, unintended actions, and clarifications. The full browser, Settings, VS Code and Text Editor matrix still needs verified task runs through the real permission picker. Stock GNOME global EIS delivery and physical takeover remain open from Phase 5. The native Files and GTK checks establish application effects and cancellation before dispatch for their tested paths. The roadmap also requires end-to-end native interruption timing and at least 95 verified completions per 100 valid tasks for each supported configuration.
