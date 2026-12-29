# Implementation plan for a cross-platform desktop assistant

**First useful release** — Select an editor window, ask where Bold is, see a labeled hint, authorize a single change and watch the result. Moving the pointer, changing the instruction or pressing Stop prevents queued actions from proceeding. This scenario exercises latency, accessibility, privacy, geometry, user intent and observable completion with a reversible action.

## Phase 2.5 · Linux provider integration · 2026-12-24

**Deferred validation.** The user directed work to proceed to Phase 3 with the outstanding Phase 2.5 tests deferred. The table records the remaining checks and does not certify the 95% gate.

| Sprint | Implemented and tested | Outstanding |
|---|---|---|
| 2.5.1 | Gemini credential reuse, catalog 200, direct sample and restricted worker | Rotate exposed key before deployment |
| 2.5.2 | Shared provider registry and grounding utilities, mixed lists rejected | No automatic third-party credential sharing |
| 2.5.3 | Local accessibility, shape and text checks before Gemini, actual worker hit | Larger mixed workload |
| 2.5.4 | Bounded Gemini model retries and persistent cooldown tests | Failover verified by simulation only. Other companies require separate consent |
| 2.5.5 | Bounds, overlap and fresh-frame validation | Broad high-resolution application accuracy |
| 2.5.6 | Source-resolution crop with magnification and coordinate remapping | More tiny controls, latency tuning |
| 2.5.7 | Token accounting, cooldowns and request limits. Live median passed | Broader latency distribution |
| 2.5.8 | Secret Service reuse, existing 15-minute optional Find grant and 90-second Follow | Full physical 15-minute grant unverified |
| 2.5.9 | In-app provider and model selectors, key management and consent checks on both surfaces | |
| 2.5.10 | 100 recovery sessions and 40 live cases on two real applications | Full cloud benchmark and sustained load |

Gemini live budget limited by user to six generated direct cases and a worker check plus one additional worker attempt. The direct sample placed all five positive points inside their respective rectangles and rejected the masked target. Times in category order were 2469, 2344, 4776, 4150, 6674 and 3118 ms, median 3634 ms excluding pacing. The first restricted worker answer was incomplete or blocked. After increasing the output limit from 512 to 1536 and clarifying the request, Gemini 3.5 Flash Lite placed the marker inside the close icon in 5.559 s. The sample preceded the output-limit change. Neither test establishes 95% general accuracy.

Ubuntu GNOME x86_64 local verification passed 64 portable and 38 Linux Python tests. Both GTK modes, Find, Follow, obstruction and recovery passed. Offline synthetic recognition scored 500/500 with 98 ms median. Dense GTK controls scored 100/100 at 126 ms median. Zenity and Xmessage each scored 50/50 in Xvfb with 89 ms combined median and DRI3 warnings. In 100 synthetic sessions, 70 lookups passed, 20 were cancelled and 10 workers deliberately crashed. Stop p95 was 3.22 ms. RSS rose from 106.6 to 127.7 MiB between the first and last ten-session samples. This short test does not establish long-term stability.

### Phase 2.5 latency and real application verification

Gemini 3.5 Flash Lite and 3.6 Flash request minimal thinking using the documented model setting. The first valid box can proceed to the existing fresh-frame comparison when its smallest source edge is at least 11 pixels. Smaller targets can use a second magnified crop and must pass overlap validation. The change fixes an error where the crop decision compared thousandths of the frame against pixels and commonly incurred a second request for readable controls.

On Ubuntu GNOME x86_64, the direct Gemini adapter passed **40/40** cases from real Zenity and Xmessage windows with generated labels on a private Xvfb display. The two applications each produced 15 accurate points and five correct absent-target rejections. Median was **1.530 s** and p95 was **2.912 s**, excluding capture setup and intentional pacing. The initial eight-case run passed 8/8 with a 1.777 s median. The 40-case run includes those eight fixtures. The command is `python3 native/linux/benchmark_labels.py --gemini --full`. The provider used the existing keyring entry. No live desktop content was sent.

The optimized direct six-case sample passed 6/6 with a 1.652 s median, compared with 3.634 s before the optimization on the same fixtures. Its text case took 3.098 s. The live restricted worker placed its hint inside the generated close icon using Gemini 3.5 Flash Lite in 1.758 s, including worker startup and local routing.

The gear button selects an alternate provider before starting a grant. GTK validation on Wayland and XWayland verified provider selection without key access or capture and cancellation before either operation. A Linux lifecycle test confirms that a failed lookup and a subsequent Find reuse the same 900-second timer, and expiration discards a late result. This checks the timer and grant lifecycle in a fixture. Separate validation of a full physical portal share is still open.

Portable and Linux suites passed 65 and 39 tests. Find preview and floating regression checks passed. A recovery run verified 70 lookups, 20 cancellations and 10 injected crashes in 57.5 seconds with 5.43 ms p95 Stop. The latency requirement passed on the real application label benchmark. Keep the overall phase open for the broader application and cloud benchmark, physical grant duration and sustained-load evidence.

## Phase 3 · Conversation and session context

**Linux acceptance passed on the scoped suite.** Require at least 19 of 20 live Gemini cases, a correct absent-target response, successful explanation delivery on both GTK surfaces, and passing automated checks for stale responses, consent, and session cleanup.

The latest verified Find request and a small masked patch remain in memory for the active share. Repeat and spatial follow-ups run a fresh lookup. Broader supported phrasing includes polite prefixes, “that one”, “What about” and “How about”. “What did you find?” recaps locally. Relative pointing requires a simple named reference. A prior relative result can be replayed by its complete query.

Gemini explains a named control, the latest verified target, or the visible screen. Explanations send the current masked frame and an explicit question to the selected Gemini model. References also include the previous query and position after the current patch passes validation. The response is a separately validated, plain-text worker reply. The panel waits for a new frame and discards the answer if the reference or screen changed. Stop, expiry, pause, and permission loss clear context and pending replies.

| Validation | Result |
|---|---|
| Live Gemini explanations through the restricted worker | 10/10, including the absent control |
| Live Gemini pointing with resolved follow-up queries | 9/10. “Find Save right of Settings” landed outside the expected box |
| Live benchmark total | 19/20, 95%, 2.19 s median |
| End-to-end live Gemini explanation | Wayland preview and XWayland floating, using synthetic GStreamer sources. Same grant and answer cleanup verified |
| Portable and Linux automated tests | 73 and 42 passed. Coverage includes stale targets, late delivery after Stop, provider response shape, and answer separation from point replies |
| Local preview, floating, and Follow regression checks | Passed |

The live suite uses generated English controls and measures the implemented commands. Explanations are scored against expected concepts and pointing against target rectangles. It does not establish a 95% result across arbitrary applications or phrasing. Native Windows and macOS have separate gates.

## Phase 4 · Linux voice interaction

**Implemented on Linux x86-64, physical acceptance open.** The user directed Phase 5 to proceed on 2026-12-26 with the remaining physical checks deferred. The scoped push-to-talk workflow uses final reviewed transcripts and the existing Phase 3 session. It does not include wake words, duplex streaming or unattended control. Broader streaming work remains in milestone 7.

| Check | Evidence on Ubuntu GNOME, 2026-12-24 |
|---|---|
| Microphone selection and interruption | One eligible desktop input detected without recording. Virtual PipeWire capture, simulated denial, focus loss, unplug, repeated cancellation and typed correction tested |
| Offline transcription | Whisper.cpp `b5907` (`ggml-small.en-q5_1.bin`) with Silero VAD v6.2.0 in a Landlock/seccomp worker (upgraded 2026-12-26 from Vosk 0.15). Fixed unit-range peak normalization (`[-1, 1]`), full audio context (`audio_ctx = 0`), temperature fallback (`temperature_inc = 0.2`), 100 ms VAD speech padding, and whitespace normalization. Verified on JFK, digit fixture (`1 0 0 0 1` / `10001, 90210, 01803.`), command clips including −36 dB speech, silence, DC offset, noise, gaps, overflow, stale replies and timeouts |
| Command and follow-up routing | F8 handlers through virtual capture, unedited transcript submission, spaced-digit edit (`10001`) through local OCR, fresh frame and pointer in a generated window preview on both surfaces. Repeat used an injected final transcript |
| Gemini and readout | Both GTK modes passed live Gemini explanations with generated pixels and an injected reviewed question. Readout dispatch and mute used a test double. The real local Speech Dispatcher accepted connection and client cancellation |
| Timing | Single short-phrase runs measured 1.84 s Wayland and 1.84 s XWayland release to review (Whisper.cpp + Silero VAD). Stop returned in 5.7 and 5.8 ms respectively. These are samples, not percentile bounds |
| Regression | 78 portable and 52 Linux tests passed. Both `voice_smoke.sh` runs (Wayland preview and XWayland floating) passed on 2026-12-26. Earlier GTK, offline vision and Follow smoke checks passed on 2026-12-24 |

**2026-12-26 microphone reuse check.** Ubuntu 26.04 x86-64, GNOME Shell 50.1, PipeWire 1.6.2, isolated virtual input only. The service reported the paused stream corked between turns. F8 reused the same pipeline and worker, reaching Listening in 29 ms on Wayland and 33 ms on XWayland. Digit fixture release to review took 1.66 s and 1.71 s respectively. A separate real-time check found the paused stream and worker retained at 117 s and released by 122 s. The 5 and 10 minute choices had simulated expiry coverage only. Both GTK checks, 78 portable tests, 59 Linux tests and the existing debug simulator passed. Cargo was unavailable for a fresh simulator build.

The startup filter now preserves clean audio after a clipped transient. For clips up to two seconds with a minimum token probability below 0.20, Whisper retries once with an English desktop dictation prompt and uses the retry only if its minimum reaches 0.30. These thresholds are experimental. A synthetic US English eSpeak NG check improved from 5/7 to 6/7 phrases. “To quote” improved, “to code” and “two coats” remained correct, and “to quit” still failed. Physical microphone startup after hardware suspension and real speech accuracy remain unverified.

The user confirmed that the microphone works in hands-on use after the reuse fix. This confirms basic operation. Physical startup timing, recognition accuracy and the full acceptance checklist remain open.

Before accepting the 95% target, run 20 physical English commands per mode across Find, repeat, relative targets and explanations. Record correct unedited intent counts and release latency without retaining speech or transcripts. Require at least 19/20 each and zero unauthorized submissions. Verify noisy-room rejection, actual device switching, mute, unplug, session lock, access denial and Stop during every stage. Listen for feedback and confirm readout interruption on speakers and headphones. Native Windows, macOS, packaged builds and other desktops remain independent. See [voice setup and smoke checks](README.md#phase-4--push-to-talk-on-linux-x86-64).

## Groq evaluation · 2026-12-24

Groq Qwen 3.8 27B is an experimental opt-in fallback after local checks. Its direct six-image benchmark on seed 20261222 using pixel boxes hit the search field and rejected the hidden target. Four pointers missed (label, close icon, menu item and relative target). Completed requests took 698–1099 ms excluding pacing. Earlier attempts hit quota and invalid responses. This fails the recognition gate. Both GTK modes passed consent cancellation. Keep cloud results separate from offline scores.

## NVIDIA integration

The Linux companion uses NVIDIA Nemotron 3.5 Super VL as its sole cloud model. Launch with `python3 native/linux/companion.py --floating --nvidia`. Offline operation remains available without a cloud flag. Earlier provider names and measurements below are historical and do not apply to NVIDIA. Use the current [README](README.md) for commands.

On Ubuntu GNOME x86_64 the NVIDIA catalog returned HTTP 200 and listed the selected model. Image inference returned HTTP 503 because NVIDIA reported a temporary screening outage. The synthetic floating pipeline used local OCR successfully in NVIDIA mode. Cloud accuracy and live tile support remain unverified. Consent cancellation passed on Wayland and XWayland.

### NVIDIA Find session reuse

Live tests with the keyring credential reached the NVIDIA model catalog (200). Image requests for a generated icon and field received 503 because NVIDIA reported a screening outage. The direct benchmark stopped without an accuracy score. Both GNOME Wayland preview and XWayland floating tests ran three searches on one synthetic GStreamer stream with NVIDIA enabled. The absent target retained the same grant, and two Settings pointers came from local fallback. The smoke test checks the pipeline identity and retry behavior. A physical portal session lasting 15 minutes is unverified.

### Dense desktop recognition regression

On a synthetic 1920×1080 page with 48 lines, “Find me the cross button” previously exhausted the ten-second OCR budget. After normalizing the request and raising bounded edge and candidate limits, two phrasings landed inside the 14 px cross in 0.26–0.28 seconds in the restricted offline worker. A missing phrase returned a miss in 3.14 seconds. Pages with over 300 recognized word rows skip expensive rescue passes after a miss. This can reduce recall on faint labels. Manual NVIDIA mode checks supported icons locally before upload. The icon benchmark passed 100/100 and the Python suites passed 56 portable and 38 Linux tests.

**Starting point** — The workspace contains a shared Rust coordinator and an in-memory editor simulator. The simulator uses a single active observation and process-local identity. A separate GTK 3 panel implements Linux portal capture, local OCR and opt-in Gemini or local Ollama adapters. The Linux shell supervises one persistent Rust guide coordinator per selected capture session. The coordinator tracks observations, expiry, cancellation and normalized hint geometry. The shell owns the portal permission, fresh-frame verification and display placement. Cross-platform adapters and installers remain planned. The [research reference](docs/RESEARCH.md) provides the evidence and uncertainties behind these decisions.

## Phase completion gate

Complete the current phase and all earlier phases to 90–100% of their defined acceptance criteria before opening a later phase. Use actual implementation and verification evidence to determine the score. Fix regressions and address remaining criteria before advancing. If a criterion cannot be verified because of an external dependency, record it as open and continue actionable work in the current or earlier phases. Only the user may authorize advancing below the threshold.

The immediate priority is to consolidate the existing Linux guidance phases before adding autonomous desktop control or additional platforms. The user approved platform-specific acceptance. The first supported configuration is Ubuntu GNOME x86_64 with one 1920×1080 monitor at 1×, native Wayland preview and XWayland floating guidance. KDE, wlroots, physical multi-monitor and mixed-DPI configurations, Windows and macOS each require independent native acceptance before advertising support. Publication and signed distribution remain deferred.

Maintain the original checklist as historical evidence. The active Linux gate considers its applicable checks only. Do not mark deferred platform checks complete, and record both the active gate and the original checklist results.

## Phase 1 · Continuous screen intelligence

The revised Linux roadmap uses Phase 1 for following one requested target. The older numbered milestones below describe the original architecture sequence. Follow is a separate local gesture from Find. A grant starts with a new Linux portal selection and expires after 90 seconds from the first frame. Native Wayland uses a window preview. XWayland supports a matched monitor overlay.

The local detector keeps a masked overview at most 320 pixels per side and a 96×48 target patch. It samples more frequently during changes, clears changed hints, waits 220 ms for stability and bounds automatic lookup starts to one per second within a tracking sequence. The worker receives a full masked source for global ambiguity checks. Automatic Gemini calls share a database limit of two per rolling minute. Each returned point passes coordinator validation and a fresh patch and scene comparison before display.

### Verification · Ubuntu GNOME x86_64, 2026-12-22

- The final run passed 45 portable Python tests, 36 Linux Python tests and 11 Rust tests. Formatting, Clippy, simulator and locked release build passed. In four Wayland preview cycles the old hint cleared in 273–276 ms. In the XWayland floating cycle it cleared in 277 ms. These are synthetic feed-to-removal measurements. Reacquisition includes recognition time and can take longer.
- Both GTK surfaces exercised synthetic GStreamer input, local OCR, target displacement, disappearance and recovery, private regions, pause, resume and Stop. Tests check no duplicate lookup on unchanged frames, stale-hint removal under 500 ms and coordinator cleanup.
- Simulated tests exercise scrolling, scene replacement, slow replies, permission loss, ambiguous sources, correction, and automatic request reservations across model changes. Two hours of synthetic timestamps exercised 48,000 ticks with 120 expected lookups. This checks scheduling logic only.
- A live automatic Gemini 3.5 Flash Lite request through the restricted worker placed the marker inside a generated close icon. The direct portal check timed out awaiting a source grant. Verify the moving label with `python3 native/linux/follow_smoke.py --portal`. The two-hour real-time stability check is open. Phase 1 stays at 9/11. The user explicitly authorized Phase 2 with both checks deferred.

## Phase 2 · Advanced visual understanding

The Linux acceptance scope is visual guidance on generated English interfaces. The phase uses six functional groups and an automated benchmark. The gate requires at least 500 cases with at least 95% correct overall, at least 90% per group, and no pointers for missing or ambiguous targets. Evaluate the returned point against the ground-truth rectangle in original pixels. Missing targets count only when the recognizer declines to point. A timeout, invalid response or busy service cannot count as a correct rejection. Record cloud results separately.

### Implementation

- `apps/companion/spatial.py` ranks OCR rectangles against a single reference or a requested extreme. Equal or near-equal candidates remain ambiguous. Literal matching for paired window titles stays separate. `vision.py` rejects out-of-frame words and widely separated phrase fragments and adds a high-contrast rescue pass for outlined buttons within the existing deadline.
- `apps/companion/controls.py` links adjacent contrast edges, bounds the work on dense scenes and matches normalized monochrome silhouettes against original geometric patterns. Input lookup checks the long edges of candidate fields near a label. A magnifier alone can only identify a field if the outline encloses it. Shape detection is heuristic and has no knowledge of application state.
- `locate_worker.py` uses local recognition by default and before Gemini during Follow. Manual Gemini Find keeps its provider choice. The Gemini instructions distinguish visible menu and dialog items, reference labels, requested targets and occlusion. Only normalized points reach the guide. No new capture or input authority is granted.

### Linux evidence · Ubuntu 26.04.1 GNOME x86_64

Run `python3 native/linux/benchmark_recognition.py` from this directory. Repeat with `--seed 731945`. The two runs use the same generator and vary placement, theme, distractors, font styling and sizes. A hit requires a point inside the expected box. Menu and dialog cases are drawn fixtures with visible text. These tests do not prove understanding of arbitrary window hierarchies.

| Functional group | Seed 20261222 | Seed 731945 |
|---|---:|---:|
| Text and labels | 100/100 | 100/100 |
| Fields and buttons | 100/100 | 99/100 |
| Unlabeled icons from system Adwaita | 100/100 | 100/100 |
| Menus and dialogs | 75/75 | 75/75 |
| Relative and ambiguous queries | 75/75 | 75/75 |
| Missing and masked targets | 50/50 | 50/50 |

The second run missed one Update button. Each seed includes 15 ambiguous queries and 50 negative cases. Six additional cases passed through the restricted Linux worker. The previous dense GTK benchmark passed 100/100 with a 117 ms median and 123 ms p95. The Python suites passed 55 portable and 37 Linux tests. Rust formatting, Clippy, 11 Rust tests, simulator and locked release build passed. Synthetic GStreamer Find and Follow, preview and floating GTK, repeated Enter, panel obstruction and worker recovery passed. No personal screen capture or new portal grant was used.

The approved live Gemini sample used `--gemini --sample` with retries of incomplete cases only. Five visible targets landed inside their boxes. Gemini Auto reported service busy on several attempts, including the masked case. Repeating that case with `--category missing --model gemini-3.5-flash-lite` correctly returned no target. This checks six distinct cases after retries. No full cloud benchmark or first-attempt reliability claim is included.

The six Linux functional groups meet the synthetic gate. Real application coverage, non-English text, arbitrary icon themes, borderless controls, additional display setups and native Windows and macOS behavior remain unverified. The benchmark uses the installed librsvg pixbuf API, which emits a deprecation warning on this Ubuntu version. This dependency is confined to test fixtures.

## Active Linux acceptance

The initial support gate is the user's GNOME configuration. All five-check work areas remain subject to the 90% threshold. Deferred criteria are recorded explicitly and will be required when the associated platform or release is pursued.

| Area | Verified | Applicable | Active status | Open requirements |
|---|---:|---:|---:|---|
| Foundation | 3 | 3 | 100% | Hosted cross-platform builds, identity and license scheduled separately |
| Shared core | 4 | 5 | 80% | Eight-hour coordinator endurance; Windows/macOS probes deferred |
| Floating interface | 5 | 5 | 100% | Additional display configurations deferred |
| Capture | 3 | 3 | 100% | Physical mixed-DPI, KDE and wlroots deferred |
| Gemini integration | 5 | 5 | 100% | Broader service reliability tracked with recognition |
| Recognition | 5 | 5 | 100% | Passed scoped Linux fixtures and GNOME pairing. Broader application accuracy remains unmeasured |
| Release hardening | 3 | 4 | 75% | Sustained-load checks; signed installation deferred |

Phase 0 reached 28/30 checks (93.3%). The user directed progression to Phase 1 after the proposed endurance deferral. The coordinator stopped at 3,720 seconds and the mixed session at 2,744 seconds. Both eight-hour requirements carry forward to Phase 9 unverified. The eight-hour coordinator test is also only one layer of the mixed-session endurance requirement. Exercise capture and worker lifetimes separately before counting release hardening complete.

### Phase 0 verification · 2026-12-22

Ubuntu 26.04.1 GNOME x86_64, 1920×1080 at 1×. This record supersedes the earlier incomplete pairing and dense benchmark results below. The user stopped both endurance services before the full duration.

- The real GNOME window picker returned a 1920×1080 canvas containing the 640×420 test window at (0,0). Colored corners confirmed its extent and the other window's markers were absent. The worker checks a black-padded 1× window against the exact accessible title and geometry, corroborates visible text and returns coordinates relative to the original canvas. The real portal test selected Apply via AT-SPI. This check supports guidance only.
- On four GTK forms, local contrast normalization reduced median OCR lookup from 291 to 119 ms and p95 from 340 to 128 ms. All 100 markers landed inside their controls. This measures lookup alone. The benchmark now fails at a median of 200 ms or greater. The divided-image experiment was removed after small-text regressions.
- Twelve new unlabeled toolbar icons exercised the live Gemini API. The first run encountered service cooldown. A paced run scored 10/12 with Back confused with Undo and Forward with Play. After adding navigation shape distinctions the repeat scored 12/12 with mean center error 0.9 px and maximum 1.4 px. Provider variability remains a risk. This sample does not establish arbitrary desktop accuracy.
- The pinned Rust build, formatting, Clippy, simulator and 11 Rust tests passed. The Linux dependency probe and 68 Python tests passed. A Wayland smoke test once observed the previous cursor allocation after 220 ms. The test now allows up to five GTK settling intervals while retaining the one-pixel placement limit. Both GTK modes passed, including the obstruction and timeout recovery scenarios.
- The final regression ran 100 Enter searches across four synthetic shares with the actual floating GTK handler and GStreamer frames. All 100 retained the same mapped panel and position and placed the pointer inside the expected target. Zenity and Xmessage in Xvfb scored 50/50 each with 82 ms median and 89 ms p95. Xvfb reported no DRI3 acceleration.
- The previous coordinator run ended without a final summary at 2,400 seconds. The fresh run writes to `target/checks/phase0-core.log`. The preliminary mixed test is in `target/checks/phase0-mixed.log`. The final 20-session preflight verified 14 searches, four cancellations and two worker crashes, with 2.48 ms p95 Stop. The eight-hour mixed run writes to `target/checks/phase0-validation.log`. Only successful final summaries count. These are isolated generated streams, with simulated network loss. They do not exercise real account data or a microphone.

## Linux guide checklist (historical baseline)

The Linux checklist uses five equally weighted checks per work area. Each completed item separated by a comma counts once. With five checks per area, a 90% threshold requires all five checks. The 27 completed items out of 35 give 77% rounded. This measures selected Linux work, excludes future platforms and automation, and does not measure recognition accuracy. Earlier informal percentages used a different denominator.

| Area | Completed | Remaining | Score |
|---|---|---|---|
| Foundation | Locked workspace, local release build, CI configuration | Three hosted OS runs, publication identity and license | 3/5 |
| Shared core | Session revisions, expiry and revocation, coordinate transforms, live single-point Rust validation | Cross-platform native capability probes and complete action adapter contracts | 4/5 |
| Floating interface | Orb and panel, keyboard controls, pointer placement, click-through, physical occlusion on GNOME | Further display configurations tracked under capture | 5/5 |
| Capture | GNOME portal stream, pre-export masks, mapped marker and preview | Mixed-DPI hardware validation, KDE and wlroots testing | 3/5 |
| Gemini | Keyring, consent and model choice, fallback and deadlines, structured replies, usage metering and per-model cooldowns | Broader service reliability testing | 5/5 |
| Recognition | Label lookup, visual localization, detail recovery, 100 offline label searches in two real apps | End-to-end window pairing through the portal | 4/5 |
| Release hardening | Cancellation and replay tests, malformed message rejection, Linux lookup worker sandbox | Sustained load tests, signed installation | 3/5 |

Sprint 4 adds monitor-scoped AT-SPI matching with visible-label corroboration. Selected-window identity binding still needs a documented platform mechanism. Use synthetic forms and an unrelated canary window. Retain Gemini for visually identified controls. Test 100 searches across applications and record misses, incorrect targets, latency and provider failures separately. The proposed target is at least 95 correct results. The earlier repeated-label run found nine of ten synthetic targets, including one quota failure. The user's estimate was four of ten in ordinary use.

### Linux consolidation results (earlier runs)

Ubuntu GNOME x86_64 with XWayland floating output and native Wayland preview. The existing Linux work stays open under the phase gate. Publication choices were deferred by the user. The checkout has no repository remote for hosted CI.

- Foundation checks passed locally with the pinned Rust 1.93.1 tools, locked release build, formatting, Clippy, 11 Rust tests, simulator and Linux dependency probe. A separate clean target directory also built successfully with --locked --offline. Hosted builds remain unverified.
- The coordinator completed 16,329 mixed acceptance and cancellation cycles with 16 forced process exits over 180 seconds. Eight-hour endurance and physical mixed-DPI testing remain open.
- The real GNOME portal test found a covered generated label using local OCR, placed the marker inside its bounds and moved the panel clear. The GTK checks also covered three Enter requests, cancellation, crash recovery and restoration after stalled capture.
- The stream drops duplicate and regressing timestamps. On stream loss, resize or portal replacement, the panel restores an unanswered query when the entry is empty. Enter starts a fresh picker and consent flow.
- Two isolated Xvfb applications rendered 50 generated labels each. Offline Tesseract found 50/50 in Zenity and 50/50 in Xmessage. The first run measured 84 ms median and 90 ms p95 for lookup alone. The benchmark checks the row band and label column. It excludes Gemini, other controls, physical capture and application interaction.
- A live synthetic Gemini search timed out across three models. TLS probes succeeded with and without restrictions. After bounding connection setup, the repeat reached the desktop marker through Flash Lite and reported 2,889 tokens. Quota and service cooldowns were exercised with scripted responses.
- The lookup worker applies Landlock filesystem restrictions, seccomp, a reduced environment and resource limits. Offline tests verified denial of private file reads, writes, deletion and Internet socket creation. A live Flash Lite lookup of synthetic pixels passed through the restricted worker. Unix-domain services remain available. Broker isolation and signed installation remain open.
- The latest regression run passed 64 Python and 11 Rust tests. The ScreenCast adapter prefers the PipeWire serial when supplied and rejects malformed stream targets. The GNOME session exposed one 1920×1080 monitor at 1×. Mixed-DPI hardware, KDE and wlroots acceptance remain open.
- A new four-form GTK benchmark exercised 100 requests across light/dark themes, 12/16 px text, buttons, check boxes and labels. The first version revealed missing OCR compound-role parsing. After the fix, 100/100 returned inside the expected bounds, with zero misses and zero incorrect targets. Median lookup was 287 ms and p95 was 308 ms. The final regression run again passed 100/100 with 291 ms median and 340 ms p95, leaving the dense-form 200 ms median target open. These are local rendered fixtures without cloud models. The old two-app label benchmark remains separate.
- The GTK form benchmark also preserves literal visible phrases before stripping role qualifiers. Scaled window pairing now uses the compositor's logical source dimensions if supplied, requires proportional frame geometry, and checks controls in window-relative coordinates. Unit tests exercise 2× scaling and reject an incompatible aspect ratio.
- Two runs of 100 synthetic GTK/GStreamer capture sessions each completed 80 searches and 20 cancellations, verified worker and coordinator termination, and measured p95 Stop at 4.16 ms and 4.28 ms. Removing closed capture callbacks breaks the retained Search reference cycle. In the second run resident memory after ten sessions was 90.9 MiB, peaked at 94.4 MiB and ended at 94.2 MiB. These are short, generated-stream tests. The eight-hour gate remains open.
- Live Gemini Flash Lite detected 3/4 controls on the original dense fixture, missing its stylized gear. A clearly shaped 31 px cog was detected with 0.7 px center error. A separate generated screen with eight unlabeled GTK theme icons passed 8/8, with 0.4 px mean and 0.8 px worst center error. Keep the original miss in the record.
- A full-HD window portal stream did not match the 640×420 fixture. The adapter correctly used visual fallback. The result did not establish the selected fixture's identity. End-to-end window pairing remains open.
- The eight-hour coordinator run writes aggregate progress to `target/checks/endurance.log`. A progress line is an interim result. The final summary requires successful shutdown. This run exercises the coordinator independently of desktop capture.
- The optional `--pair-window` path grants one local lookup with a user-supplied window title. A full-line OCR match, unique accessible window title, matching dimensions, exact role and visible control label are required. The picker requests windows only for an explicit title, rejects monitor responses before connecting to PipeWire, and the worker uses window-relative coordinates. Two GTK app processes with different Apply buttons passed the rendered-image test. The live GNOME window-only run returned no clear match. A later change added a 400 ms settling delay and the rendered test passed again. Physical portal acceptance remains open. The title check cannot authenticate a window for input.

## 1. Product decisions

| Decision | Initial choice | Revisit when |
|---|---|---|
| Product identity | Working directory name desktop-assistant, original shell and icons | Choose public name, signing IDs and registry namespaces before the first installed build |
| Delivery order | Linux Wayland guide mode, Linux scoped control, Windows, macOS, then wider automation | Run early platform feasibility checks in milestone 1 to detect portability issues |
| Core | Rust 2024 workspace, platform-neutral messages and deterministic state transitions | A native dependency requires changes to IPC or memory ownership |
| Native surface | GTK 3 on Linux for this first build, WinUI 3 on Windows, SwiftUI with AppKit on Mac | Benchmark time to first hint, keyboard navigation and GPU cost |
| First provider | Scripted editor followed by a documented image-and-text API chosen after an evaluation | Add continuous media only after measuring quality, cancellation and total cost |
| Trust | Separate user-session processes for external inference, capture and input. The broker is the sole writer of desktop input | Any new endpoint can directly or indirectly cause side effects |
| Storage | Session state in memory, OS credential storage, opt-in metadata history | Durable receipts required before external side effects |
| Distribution | Source builds first. Flatpak, MSIX and signed Mac bundle after platform checks | Resolve project license, third-party notices, signing and upgrade tests before release |

## 2. Repository layout

Paths marked with a plus are planned. Create them with their first working implementation. Current directories contain the buildable starting point and scoped instructions.

```text
desktop-assistant/
├── README.md                    getting started and current capabilities
├── AGENTS.md                    repository-wide agent instructions
├── IMPLEMENTATION.md            delivery order and acceptance criteria
├── CONTRIBUTING.md              development workflow
├── SECURITY.md                  trust boundaries and private disclosure
├── Cargo.toml, Cargo.lock       shared configuration and dependency lock
├── rust-toolchain.toml          pinned Rust, Clippy and rustfmt
├── .github/workflows/ci.yml     deterministic project checks on three OS families
├── docs/
│   ├── RESEARCH.md              single-file study and evidence index
│   ├── + decisions/             dated choices, alternatives, evidence and consequences
│   └── + support.md             tested OS/build/backend/capability matrix
├── apps/
│   ├── simulator/src/main.rs    executable editor scenario
│   ├── companion/               portable guide model, local commands and motion tests
│   ├── + coordinator/           consent lifecycle and process supervision
│   ├── + broker/                authorized effect dispatch and emergency stop
│   ├── + capture/               local pixels, scope enforcement, masking and encoding
│   └── + inference/             provider adapters, network and usage limits
├── crates/
│   ├── AGENTS.md                invariants for shared code
│   ├── session/src/lib.rs       mode, single-use observation and dispatch checks
│   ├── protocol/              versioned messages and limits
│   ├── geometry/              coordinate transforms and target identity
│   ├── + policy/                allowed action kinds, approvals and reasons
│   ├── + media/                 timestamps, jitter handling and frame selection
│   ├── + providers/             capability negotiation and scripted replay
│   ├── + diagnostics/           bounded counters and redacted traces
│   └── + test-support/          fake time, virtual targets and deterministic faults
├── native/
│   ├── AGENTS.md                platform boundary rules
│   ├── linux/                   GTK companion, Cairo art, CSS, smoke checks and AGENTS.md
│   ├── windows/AGENTS.md        capture, UI Automation and DPI instructions
│   ├── macos/AGENTS.md          ScreenCaptureKit, AX and consent instructions
│   └── + each platform          shell, capture, input, overlay, permissions and tests
├── + fixtures/                  synthetic editor and media, paired expected outcomes
├── + tests/                     process integration, replay, performance, installation
├── + packaging/                 flatpak/, deb/, msix/, macos/ and release metadata
└── + tools/                     fixture generator, benchmark runner and release checks
```

Keep the public contracts in Rust. Let native shells talk to the coordinator over framed local IPC. Where a Swift or Windows component embeds a library, keep the FFI bridge in that platform directory. Use explicit buffers with lengths, document allocation and release ownership, and convert errors to tagged results. Keep device handles on the side that created them. Keep unsafe operations confined to separately reviewed platform bindings. The existing Rust packages forbid unsafe code.

## 3. Runtime responsibilities

```mermaid
flowchart LR
  UI[Native shell] -->|intent and scope| S[Coordinator]
  UI -->|local Stop| B[Input broker]
  UI -->|revoke capture| C[Capture worker]
  S -->|scoped request| C
  C -->|masked observations| P[Inference worker]
  C -->|local frame identity| S
  P -->|proposal| S
  S -->|hint| UI
  S -->|single reviewed step| B
  B -->|OS action| A[Target app]
  A -->|visible result| C
  B -->|receipt| S
  B -->|status| UI
```

| Component | Owns | Error behavior |
|---|---|---|
| Shell | Target picker, consent, mic and capture indicators, keyboard focus, hint preview, review and Stop | Emergency shortcut delivered locally to broker. Broker disarms on shell channel loss. |
| Coordinator | Current intent, session generation, in-flight work, request deadline, step budget, history policy | Worker loss invalidates outstanding proposals. Relaunch starts disarmed. |
| Capture | Source selection, compositor tokens, frame timestamps, geometry, masks, ownership of GPU buffers | Dropped lease or ambiguous source terminates export. A new stream requires a new generation. |
| Inference | Documented API access, cancellation, bounded decoding and usage reporting | Timeout cancels the step. Late delivery is discarded. Local-only mode blocks remote requests. |
| Broker | Local grant, independent target checks, action policy, cancellation, held state and receipts | Missing focus proof, stale context or user takeover blocks dispatch. Clean up injected input. |
| Target adapter | OS-specific identity, semantic query and event delivery | Explicit unsupported, denied, transient failure or uncertain outcome. No silent escalation. |

Use Unix-domain sockets in an owner-only runtime directory on Linux, XPC with client identity verification on macOS and ACL-restricted named pipes on Windows. Bind each channel to the expected peer and session. Give the provider worker only its request context and masked media. Give only the broker input privileges. Route Stop and revocation independently of bulk media queues. A native capability requiring capture and input on one OS session can share a platform process behind separate logical interfaces. Record that exception and test failure isolation.

## 4. Interaction and state

Model task, microphone, consent, connectivity and panel visibility independently. Let the local UI display their combination. A collapsed panel can coexist with active work, so show a persistent capture indicator, Stop and mute while sharing. On first use default to typed, guide-only input and no microphone. Require a local user gesture to arm control for a displayed window and expiry. Preserve keyboard-only access, readable focus, accessible status announcements and reduced motion.

| Event | Preconditions | State change and effects |
|---|---|---|
| Select target | User picks one valid surface | Allocate fresh session identity and observation grant. Enter Guide. |
| Ask or correct | Valid grant | Advance revision, cancel previous generation of inference, clear hints and outstanding approvals, collect a fresh frame. |
| Receive hint | Live observation and allowed bounds | Draw noninteractive hint, record the revision, expire when target changes. |
| Arm control | User gesture, supported input, target verified | Create scoped grant and invalidate prior proposals. Collect a fresh observation. |
| Receive proposed effect | Active grant and matching observation | Classify locally. Deny, request review or dispatch one eligible step. |
| Review | Local surface shows actual action and effect | Bind confirmation to exact arguments and current context. Dismissal, timeout or changed context cancels. |
| Verify | Receipt or uncertain OS result | Observe the target again. Confirm expected state, report failure or pause with unknown outcome. |
| Physical input, focus loss, screen lock, worker loss | Any active state | Invalidate pending work, disarm, release only agent-held input, clear hints. Require user-directed restart. |
| Mute | Any microphone state | Close the stream, invalidate callbacks, clear queued samples, keep typed mode available. |
| Stop or quit | Any state | Latch cancellation, disarm locally, invalidate grants, stop capture and mic, clear pending frames, close provider, show last receipt. Quit also tears down the shell. |

A pause or Stop is terminal for the current simulator session. Start a fresh session to resume. In the production coordinator use a single ordered event loop per session and a separate local interrupt path. Serialize dispatch permission and cancellation at the broker. An action that crossed the OS boundary before cancellation can already have taken effect. Report that possibility, suppress subsequent steps and leave uncertain results for review.

## 5. Messages and data ownership

Design the following contracts in milestone 1. Use a small versioned control envelope, length-prefixed UTF-8 JSON for initial local IPC, and separate bounded media buffers. Reject messages over 64 KiB before allocation. Enforce a schema version, allowlisted kinds, bounded identifiers and strict numeric ranges. Use a fresh random session ID per start. Keep capability handles and authoritative times local. Negotiate optional features at connection time. Reject incompatible major versions.

| Record | Required data | Authority |
|---|---|---|
| CapabilitySet | Capture, cursor, keyboard, semantic action, mic, overlay, shortcut, supported scopes and denial reason | Local adapter after actual permission probe |
| Scope | Session, generation, app instance, target window, allowed actions, expiry, owner | Local broker after consent |
| Frame | Stream ID, generation, frame ID, capture monotonic time, source bounds, orientation, viewport, geometry revision, privacy revision | Trusted capture worker |
| Request | Request ID, instruction revision, frame reference, supported actions, remaining steps and deadline | Coordinator |
| Proposal | Request ID, action ID, one typed action, target reference, expected observable result | Untrusted provider output |
| Approval | Proposal digest, target, argument preview, revision, generation, expiry, single-use status | Local review UI bound to broker |
| Receipt | Action ID, outcome, observed state, reason code and monotonic timing | Broker plus independent verifier |

One guidance proposal for the synthetic editor might look like this.

```json
{
  "version": 1,
  "request_id": "request-17",
  "action_id": "hint-1",
  "action": {"kind": "point", "x": 0.41, "y": 0.28},
  "expected": {"role": "button", "label": "Bold"}
}
```

Resolve the request ID to an immutable local observation. Derive permissions from the broker's live scope. Reject provider-supplied authorization fields and raw command strings. Restrict online providers to the public adapter contract. Keep prompt templates versioned and treat pixels, OCR and accessible text as untrusted data.

**Geometry example.** A 1600×900 source in a 1000×1000 preview has vertical padding of 218.75 pixels. Compute normalized coordinates relative to the content rectangle, reject padding, then map through the inverse view rotation and native scale. Use half-open bounds [0,1), reject NaN and infinities. Center maps to source (800,450). A preview event at y=100 is invalid. Preserve fractional precision until native dispatch and include negative desktop origins. Use explicit stream-space and desktop-space types.

**Freshness and replay.** Begin testing with one pending proposal, one active encode and a latest-frame slot. Reject expired or superseded requests. With interactive model latency, reacquire a local frame and revalidate target semantics before acting. Start with a 250 ms maximum age for the final local check and measure rejection rates. A fresh timestamp cannot establish semantic equivalence. Mark each attempt consumed before dispatch. Maintain a bounded receipt cache and reject IDs from retired generations. Start with at most 10 steps and 60 seconds per task. Let the user extend deliberately.

**Crash boundary.** For externally visible actions, durably mark an opaque operation ID as pending before dispatch. Persist the terminal outcome without message bodies. After a crash, treat missing terminal receipts as unknown. Reconcile against independently observable state or require manual review. Never automatically replay a send, payment, publish, delete or uncertain input event. Keep these operations disabled until recovery and explicit approval tests pass.

## 6. Delivery sequence

Each milestone ends with a reproducible demonstration and recorded evidence. Scope a pull request to one observable behavior with its rejection path. The primary path is 0 → 1 → 2 → 3 → 4. Windows and macOS share the milestone 4 contracts. Voice can proceed after 3. A supported release must also pass 8 and 9 for its advertised platforms.

### 0 · Reproducible foundation

- [x] Establish the Rust workspace, lockfile, agent guidance and deterministic editor simulation.
- [x] Exercise hint, local grant, reversible edit, observed state and late reply after Stop.
- [ ] Run hosted CI on each OS. Record runner architecture and toolchain. Keep local Linux results distinct from hosted results.
- [ ] Select a public project name, maintainer contact and open-source license before public distribution. Apache-2.0 is the working proposal.

### 1 · Portable session, geometry and adapter contracts

#### Sprint 1 — persistent guide coordination

- [x] One supervised Rust process per active capture session, reused across corrections and searches.
- [x] Central guide observation identity, revision, generation, one-use acceptance, cancellation and expiry. Reordered and replayed messages cannot invalidate newer pending work.
- [x] Strict versioned pipe protocol and source pixel mapping. A validated guide result still undergoes the shell's fresh-frame check.
- [x] Worker and coordinator error handling. A dead coordinator rejects its outstanding proposal. A new observation may start a fresh helper, without replaying the failed request.
- [x] Background command serialization with a 32-command admission limit and reserved Stop slot, two-second reply deadline, and no coordinator wait in GTK.
- [x] Portable guide surface and capture adapter contracts, existing model-independent Locator contract, and Linux ScreenCast capability discovery before requesting consent.
- [ ] Native Windows and macOS capability probes and future action adapters. Those platforms require their native environments.
- [ ] Eight-hour mixed-session endurance and native multi-monitor geometry testing. Short stress tests do not establish endurance.

DAG2 supersedes DAG1. Rebuild the guide helper before launching the updated shell. The shell sends a 7-byte header (ASCII DAG2, u8 command, big-endian u16 payload length). Begin (1) has 48 bytes of session ID, generation, revision, request and source dimensions. Accept (2) has 56 bytes containing the same ID fields and two normalized f64 values. Cancel (3) has the 40-byte ID. Stop (4) has no payload. Each response is a status byte followed by 16 bytes reserved for the accepted normalized point. Status values are 0 success, 1 stale, 2 expired or clock regression, 3 invalid, 4 stopped. Only Accept success carries a point. Unknown commands, invalid lengths and truncated frames close the pipe. The helper never receives pixels, query text, credentials or provider configuration. The JSON worker protocol remains version 1.

Verified on Ubuntu GNOME x86_64, ScreenCast version 5, monitor and window capabilities present. 27 Python tests and 10 Rust tests passed, along with Clippy, release build, simulator, both local GTK modes, both synthetic OCR streams and synthetic Gemini guide streams. A 1,000-cycle coordinator cancellation stress test passed. Both GTK modes also recovered from a killed inference worker in a new session, with no stale hint. Local panel Stop completed in under 200 ms in both synthetic runs. The coordinator was killed during a pending observation and successfully restarted on a fresh request. The test asserts that local coordinator shutdown submission takes under 200 ms. Physical multi-monitor behavior and eight-hour endurance remain unmeasured.


- [x] Rust session tests exercise injected time, expiry, clock regression, revision correction, independent simulated microphone and control grants, replay and Stop. Geometry fixtures exercise rotations, negative origins, padding and monitor scaling.
- [x] Historical checkpoint before Sprint 1. Built and verified the one-shot Rust guide path. The Python worker receives versioned big-endian length-prefixed JSON with a separate RGB buffer. Its Rust child receives only a fixed DAG1 header, the 16-byte session and three big-endian u64 identifiers, two u32 source dimensions, then the matching identifiers and two f64 coordinates. EOF seals a proposal. A mismatch, truncation or trailing input produces no hint. The process consumes one ticket. The shell continues to own the final fresh-frame check. No external Cargo dependencies were added.
- [x] Linux GNOME x86_64 verification passed with 26 Python tests, eight Rust tests, the editor simulator, release build, both GTK modes, both synthetic OCR streams and one synthetic Flash Lite stream through the desktop marker. Hardware beyond this host remains unverified.

- [ ] Add protocol and geometry crates. Implement the records above with strict decoding, deterministic fixtures and cross-language examples. Preserve single-use ticket checks while introducing IPC identifiers.
- [x] Introduce a fake monotonic clock, explicit cancellation generations, independent mic and control grants, and typed failure reasons. Test clock jumps, replay, revocation and delayed acknowledgements.
- [ ] Define interfaces for probe, request access, capture, focused target, show hint, dispatch one, cancel and close. Make unsupported capabilities visible. Create one real capability probe per OS before freezing the interface.
- [x] Exercise rotation 0/90/180/270, 1/1.25/1.5/2 scaling, mixed DPI coordinate math, window movement, negative origins and letterboxing using synthetic geometry. Physical mixed-DPI validation remains in milestone 2.

Exit when two fresh processes can exchange a guide proposal and terminate safely on a malformed frame or disconnect. Geometry round-trips should stay within one source pixel for valid points.

### 2 · Linux observation and hints

#### Sprint 2 — floating interface and cursor

- [x] Clean monitor observations briefly conceal the assistant, invalidate queued samples after 320 ms, and restore before provider inference. The floating XWayland panel stays mapped with zero opacity and temporary pointer pass-through. The fresh-frame recheck conceals it only for overlapping verification patches or unknown source geometry. A 1.8-second watchdog restores the panel and stops a stalled search. Static user masks still apply.
- [x] Floating panel relocation selects the shortest available move clear of the verified target, including other monitors. With no clear placement, the result uses the annotated preview. Monitor add/remove, geometry, workarea and scale notifications invalidate guidance. Negative origins and off-screen saved positions have deterministic layout tests.
- [x] Atomic local preferences for motion reduction and manual panel position, bounded parsing, default recovery and GTK round-trip verification. Improved pointer contrast, stable status width, readable full-text tooltip and visible failure styling.
- [x] Synthetic covered-label fixture exercises the GStreamer stream, actual floating GTK panel concealment, OCR worker, Rust coordinator, fresh-frame recheck and relocation. GTK tests also verify restoration, five repeated concealment cycles and three consecutive Enter searches with unchanged mapped window and position, edge hotspot alignment and preferences in GNOME XWayland and Wayland preview.
- [x] Physical monitor obstruction acceptance passed in the consolidation run after earlier inconclusive attempts.
- [ ] Physical multi-monitor and mixed-DPI behavior, KDE/wlroots and native Wayland overlay policies remain unverified.


#### Sprint 3 — Linux capture freshness and recognition

- [x] Reject pre-concealment and delayed frames using GStreamer presentation time mapped through the stream segment. Invalidate in-flight decodes on replacement or recheck. Drop samples without usable timing. Close the session on portal owner replacement, stream stall, end of stream or resize. Recovery requires a fresh selection.
- [x] Flush the display connection after hiding the panel. Treat unknown source types as potentially including the panel. Apply user masks before image resampling and again before worker transfer. Check for blank or fully masked frames after concealment. Added an interactive monitor test in `native/linux/portal_obstruction.py`. The Sprint 3 monitor picker timed out. The later consolidation run passed.
- [x] Preserve landscape and portrait pixels within an 8,294,400-pixel limit and a 4096-pixel edge. Bound the stride copy and accept a final row without trailing padding. Updated both worker and Rust helper limits. Gemini sees a bounded overview with higher-resolution detail and overlapping crops available on smaller windows. Local OCR retries with contrast adjustment and magnification only after a miss.
- [x] Ubuntu 26.04.1 x86_64, GNOME Shell 50.1, xdg-desktop-portal-gnome 50.0, GStreamer 1.28.2. Local synthetic tests exercised timestamp and cancellation races, masking, dimensions, stream interruption, portal owner replacement, simulated obstruction, worker recovery and both GTK display modes. The previous portal capability probe reported ScreenCast v5. Actual portal restart, lock, mixed-DPI, 4K hardware and other compositors still require testing.
- [x] Offline OCR located 12/12 synthetic light and dark labels and buttons at 10, 12 and 14 px and declined duplicate buttons. On the dense full-HD synthetic fixture, Gemini 3.5 Flash Lite found close, minimize and search within one source pixel of their centers in two runs. It missed the gear twice. Auto found the same three and reported a busy service for the gear. The separate live Gemini floating worker check passed with synthetic pixels.
- [ ] Broader real application trials, provider availability and icon recall remain open.

- [x] Single-source portal capture through PipeWire, latest-only RGB sampling, user-defined masks, verified monitor mapping and annotated snapshot fallback. GNOME live window selection and OCR preview exercised. Physical monitor alignment, KDE, wlroots, mixed DPI and revocation across compositor versions still need hardware testing.

- [x] Visual guide with typed locations, normalized points, animation, collapse, manual Stop, automatic cleanup and an explicit XWayland overlay option. Tested on Ubuntu GNOME Wayland and XWayland. Native preview and desktop marker have separate scopes.
- [ ] Connect guidance to the coordinator via versioned messages. Carry a request ID and grant generation outside the visual payload. Represent points as an ordered list of normalized x/y values in [0,1), capped at eight. Validate before constructing a Guide and keep the clock, motion and cancellation local. Remote work must stay off the GTK thread. Reuse these constraints for the Windows and Mac views.


- [ ] Complete cross-compositor validation of the Linux guide path in [native/linux](native/linux/AGENTS.md). Extend the GTK preview with the OS window picker, a masked frame and a capture Stop control.
- [ ] Bind the user-selected PipeWire node. Add pre-export masking, visible capture state and immediate handling of portal closure. Use a synthetic editor with an excluded window containing a canary.
- [x] Draw a marker via an overlay when supported and an in-app preview otherwise. Test keyboard navigation and verify the marker cannot intercept clicks.

Exit when GNOME and KDE Wayland each demonstrate picker acceptance, refusal, hint placement, stream loss and Stop. Save compositor versions and scope details. Report wlroots and X11 separately.

#### Sprint 4 — accessibility-assisted Linux guidance

- [x] Read-only AT-SPI adapter in the cancellable lookup worker. Match exact accessible names and requested roles against controls wholly inside verified monitor geometry and outside masks. Reject overlapping inactive window candidates, duplicates, hidden controls and password fields. Active window candidates must still pass OCR corroboration. Corroborate the label using OCR of the masked frame before returning a normalized point.
- [x] Route uncertain or unavailable accessibility matches to the selected recognition provider. Report AT-SPI when a local match succeeds. Preserve coordinator validation, fresh-frame recheck and Stop.
- [x] Synthetic regressions for scope, masking, role, duplication, absent labels, fallback and worker routing. On GNOME XWayland, a disposable GTK window exposed its actual button role, name and screen coordinates, and the live AT-SPI registry query returned one matching control. The full portal-to-semantic path still requires an interactive monitor selection.
- [x] Exercise local window pairing and canary exclusion with rendered GTK pixels and real AT-SPI.
- [ ] Verify real applications and window-share identity. Add native Wayland semantic mapping and broader toolkit and icon coverage. The label-only benchmark passed. A named accessible control without visible corroboration still needs visual localization.

### 3 · First model-backed guide session

- [x] Added a repeated-label benchmark and recovery with four overlapping source regions, strict region validation and temporary DNS retry. Flash Lite pinned, five synthetic full-HD targets twice each. Baseline 9/10 with one missed label. One interrupted run had seven DNS failures. Final run 9/10 with one quota failure. Direct region lookup located the rare label inside its expected bounds. No conclusion about general recall on personal screens follows from these runs.

- [x] Gemini Auto checks a second model after an initial missing target. Explicit ambiguity stops the lookup. Expanded target types to include plain text, headings and files. Added a short settling delay and filters for blank frames. On GNOME x86_64, synthetic video through the real Linux worker, saved credential and Flash Lite reached both XWayland marker and Wayland preview. Retry behavior was verified with scripted responses. The user-reported repeated misses on an unknown application remain unverified.

- [x] Gemini-only route with a masked PNG, explicit per-session consent, keyring, selectable model, bounded fallback and local validation of normalized Gemini boxes. Ubuntu GNOME x86_64 tests included synthetic preview and XWayland overlay, cancelled Gemini consent, isolated Secret Service dummy credentials and mocked errors. The first point prompt missed the close control. With box coordinates a live pinned gemini-3.5-flash-lite run found close (7.51 s), found search (1.55 s) and declined missing print (1.82 s). One synthetic image cannot establish real desktop accuracy.
- [x] Measured actual GTK cursor hotspot placement at five positions in each display mode on Ubuntu GNOME. A first-show regression exposed GTK ignoring the initial move before mapping. Moving after show corrected it. The updated checks align within one logical pixel at each of those positions. Gemini 3.5 Flash Lite found both simple targets within 0.8 source pixels and declined a missing control. On the dense 1920×1080 fixture it found three out of four targets, with a worst center error of 3.4 pixels among found targets, and declined the settings icon. Added an exact hotspot dot and regression checks. Results describe individual synthetic runs.
- [x] Real 1920×1080 GNOME monitor portal capture matched a locally checked calibration target and rendered the cursor at the exact expected desktop coordinate. A disposable real GTK window screenshot passed all six initial Flash Lite controls. Added Gemini detail crops for small controls with overlap checking and input-field-specific prompts. The dense synthetic run then localized close, minimize and search within 0.7 source pixels of their centers and declined the gear. Four real GTK widget retests passed. These are limited fixtures, and no personal screenshot was exported during the monitor mapping test.
- [ ] Validate the combined portal → Gemini → pointer flow with user-selected apps, mixed DPI and more compositors. Measure repeated latency, quota and accuracy under load.

- [x] Offline English OCR locator, cancelable process, local Ollama adapter, bounded response decoding and target recheck. The model adapter passed a loopback contract test. A real Ollama accuracy run remains open.
- [ ] Evaluate an installed vision-language model on ambiguous and icon-only fixtures, collect latency and localization errors, then decide which models to advertise.

- [ ] Implement scripted replay and one documented provider supporting images and typed requests. Evaluate candidate models on the same synthetic editor set before committing to a default. Measure button localization, hallucinated controls, latency, data handling and cost.
- [ ] Add cancellation, deadlines, backoff for safe observation requests, metering and a visible provider selector. Enforce network-off mode locally. Store provider secrets in OS credential storage.
- [ ] Validate one structured action per response. Reject unknown actions, invalid geometry, huge responses and instructions originating in screen content. Ask for clarification on ambiguous targets.

Exit when the real adapter can point to Bold, decline a missing control, handle an offline provider and discard a delayed response after an instruction correction.

### 4 · Linux scoped input and verification

The revised [Phase 5 plan](docs/PHASE_5.md) defines hover, single left-click, double left-click and bounded scroll inside an already-open window selected by the user.

#### Phase 5 fixture and Linux evidence · 2026-12-26

The user authorized starting Phase 5 with the Phase 4 physical checks still open. Steps 5.1–5.3 have a prompt-free portal probe, an in-process broker and a disposable GTK review flow. The review uses the companion entry for typed requests and reviewed F8 transcripts. It consumes one local approval, rechecks the fixture scope and layout before each event, and verifies a fresh widget state. The 60-second lease and 10-second review window are fixture defaults. Scope loss and Stop invalidate unused approvals and clear any fixture-owned hold. The fixture bounds vertical scroll to one modeled step of 48 logical pixels.

| Configuration | Hover | Single left-click | Double left-click | Vertical scroll |
|---|---|---|---|---|
| Ubuntu GNOME Wayland synthetic GTK fixture | Verified in-process | Verified in-process | Verified in-process | Verified in-process, including edge |
| Ubuntu GNOME Wayland cooperating GTK target, separate process | Verified in fixture | Verified in fixture | Verified in fixture | Verified in fixture |
| Private wlroots 0.19 Wayland compositor, real `wl_pointer` to GTK pair | Verified (100/100) | Verified (100/100 + idempotent) | Verified (100/100) | Verified (100/100 + edge) |
| AT-SPI semantic adapter, disposable GTK child | Unavailable (no hover API) | Verified (tab select + idempotent) | Verified (word select) | Verified (vertical + edge) |
| Real desktop pointer input on stock GNOME Wayland (Mutter 50.1) | Guide | Guide | Guide | Guide |
| XWayland targets, KDE, host wlroots, mixed DPI, multiple monitors and packaged builds | Unverified | Unverified | Unverified | Unverified |

- Ubuntu 26.04.1 x86-64, GNOME Shell 50.1, Mutter 50.1-0ubuntu2.5, xdg-desktop-portal 1.21.1+ds-1ubuntu3.1, GNOME portal 50.0-0ubuntu1, libei 1.5.0-3, GTK 3.24.52, Python 3.14.4. One 1920×1080 Wayland display at scale 1. Source snapshot without Git metadata. The broker file SHA-256 begins `862cbc98f132` and the fixture begins `c874be0f811f`.
- The probe advertised RemoteDesktop v2 with device mask 7 and ConnectToEIS, ScreenCast v5 with source mask 7, GlobalShortcuts v1 and InputCapture v1 with capability mask 15. The fixture requested and received zero portal device or capture grants. The existing ScreenCast path owns permission and fresh frames for guidance. Its read-only AT-SPI title and geometry checks provide candidate evidence.
- Native input remains blocked at steps 5.4–5.5. Mutter 50.1 maps portal and EIS absolute motion through a stream or viewport, then submits it to a virtual pointer. Button events go through that virtual device without any window parameter. This interface cannot establish that hit testing and dispatch remain bound to the approved window across occlusion or concurrent focus changes. InputCapture activation through boundary barriers is a separate interface and does not prove physical takeover detection for a RemoteDesktop sender. A window-bound path and independent interruption signal are still required before any desktop action can be enabled. [Mutter portal implementation](https://github.com/GNOME/mutter/blob/50.1/src/backends/meta-remote-desktop-session.c) · [Mutter EIS implementation](https://github.com/GNOME/mutter/blob/50.1/src/backends/meta-eis-client.c) · [InputCapture contract](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.InputCapture.html)
- `unshare -Urn env GDK_BACKEND=wayland python3 native/linux/mouse_fixture.py --smoke` passed with no networking. One run verified one task per action, with 1, 3, 5 and 2 modeled events and approval-to-receipt times of 11.6, 59.7, 233.7 and 24.6 ms respectively. The scroll edge, dismissal, pre-dispatch Stop and changed layout produced zero new events. The second window received zero modeled events. Double-click submitted via an injected final F8 transcript through the existing review path.
- 86 portable and 59 Linux tests passed. The 1,000 simulated dispatch/Stop races observed zero new dispatches after disarm, zero held input and 0.002 ms p95 disarm. Both GTK presentation, offline vision and Follow smoke modes passed. The existing debug simulator passed. The pinned Cargo toolchain was unavailable and its download endpoint timed out, so formatting, Clippy, Rust tests and fresh locked builds remain unverified. The Phase 4 physical rerun was stopped at the user's direction.
- The native 95/100 task gate, 100 interruption trials, real focus handoff and Stop latency, portal lifecycle, transformed mapping and packaged acceptance are open. Fixture results provide no credit for native event delivery.

#### Cooperating GTK target

The review launches the fixture with one endpoint of a private Unix socket pair. The child owns the broker, grant, target identity, observation and event delivery. The panel sends allowlisted command IDs and one-use approval IDs. Socket messages are bounded and have no coordinates or surface handles. The child drains pending messages before stepping the broker. Target-local input, target hide, Stop, peer loss and a 500 ms heartbeat deadline revoke control. App-owned widget effects require no portal permission or shared desktop pointer.

Five consecutive network-disabled Wayland smoke runs verified all four operations, with 1, 3, 5 and 2 modeled events per run. The second GTK window shared the target title and received zero modeled events. Stop was acknowledged in 10.2–10.9 ms with zero events committed in those cancellation runs. These samples are round-trip fixture measurements. An earlier run alongside another graphical smoke did not pass the double-click assertion. Subsequent fixture runs used the display serially. Eight additional Linux tests cover message ordering, bounded packets, peer closure, heartbeat expiry and target activity. The updated totals are 86 portable and 67 Linux tests.

This path covers the disposable cooperating application. System pointer dispatch, global takeover, arbitrary external applications and the native acceptance gates remain open.

#### Phase 5 step results

| Step | Evidence | Remaining work |
|---|---|---|
| 5.1 Baseline and probe | Prompt-free live GNOME probe completed. Upstream Mutter 50.1 routes portal and EIS motion, button and scroll through a virtual pointer. | A supported compositor or app API must prove window-bound desktop delivery and independent physical takeover before requesting pointer permission. |
| 5.2 Policy and broker | One-use approval, deadlines, scope and geometry checks, owned-input cleanup and 1,000 simulated Stop races passed. | Revalidate these properties with a native dispatch adapter when an eligible API is available. |
| 5.3 Fixture and review | The regular launcher now opens the cooperating GTK review through `--mouse-fixture review`. Typed requests and edited F8 transcripts use the same entry. GNOME lock monitoring is read-only. A lock signal or loss of its service revokes the lease and unlock requires new consent. | Physical lock testing remains open. The live run obtained initial unlocked state. Automated tests covered lock notification, service loss and stale query results. |
| 5.4 Native hover and single click | Fixture hover and click verified. | Native hover, left-click, session lifecycle, mapping, occlusion and focus tests are blocked by the window-delivery and takeover requirements. No portal input grant was requested. |
| 5.5 Native double-click and scroll | Bounded fixture sequences and owned-button cleanup verified. | Desktop sequences and native interruption evidence depend on 5.4. |
| 5.6 Integration and acceptance | Network-disabled fixture entry point and acceptance harness verified. The ordinary companion displays Guide mode for recognized fixture action requests from the entry. | Native workflows, native acceptance and independent configurations remain open. |

On the same GNOME Wayland x86-64 configuration, the network-disabled GTK harness verified 100/100 trials per action. Hover, click, double-click and scroll each produced 100, 300, 500 and 200 modeled events respectively. Approval-to-receipt p95 was 0.60, 1.22, 51.87 and 0.63 ms inside the in-process harness. The 100 fixture Stop trials measured 0.002 ms p95 disarm, 150 modeled events committed before disarm and 25 fixture-owned button cleanups. There were zero canary events, duplicate executions, dispatches after disarm or remaining button holds. These counts do not satisfy the native pointer gates. The repeat run passed 86 portable and 71 Linux Python tests, the existing debug simulator, and the GTK, offline vision and Follow smoke checks on both Wayland preview and XWayland floating. Fresh Cargo checks remain open. Both the upstream and Ubuntu package downloads failed to finish within the verification window.

#### Hybrid GNOME and private wlroots `wl_pointer` evidence · 2026-12-26

Implemented and verified the remaining Phase 5 components across the hybrid GNOME-native track (5.4A–5.4C) and a real `wl_pointer` private wlroots 0.19 compositor track (5.4D–5.6), while keeping arbitrary already-open desktop windows on stock GNOME Wayland in Guide mode because Mutter 50.1 routes RemoteDesktop/EIS events through a global virtual pointer without atomic window-bound delivery or an independent physical takeover signal.

- **5.4A — GNOME Shell observer extension (`native/linux/gnome/observer@desktop-assistant.local`, `native/linux/mouse_gnome.py`).** Read-only D-Bus observer verifying the caller PID owns the focused native Wayland window (`GetConnectionUnixProcessID` vs `window.get_pid()`), frame-local `Clutter.PickMode.REACTIVE` hit test, and conservative revocation on focus change, resize/move, monitor change, overview, session mode update, stage event activity, sender disconnect, or 10 s expiry. `bash native/linux/gnome/smoke.sh` passed inside a disposable headless GNOME Shell 50.1 profile, verifying own focused surface hit testing, wrong-PID rejection, resize revocation, and same-title focus revocation. Added 7 unit tests in `native/linux/test_mouse_gnome.py` (all passing). Note: an extension observation is point-in-time and cannot atomically bind portal/EIS delivery.
- **5.4B — AT-SPI semantic adapter (`native/linux/mouse_semantic.py`).** Consented read/verify AT-SPI operations against a disposable GTK child process with strict PID, window accessible ID, role, visibility, non-editable text, and vertical axis checks, plus lock/activity/heartbeat interruption and independent readback verification. `python3 native/linux/mouse_semantic.py --smoke` passed: tab select (`Verified`, 1 call, 33.0 ms), already-selected tab (`Verified`, 0 calls, 36.0 ms), word select (`Verified`, 1 call, 15.4 ms), scroll down (`Verified`, 1 call, 15.0 ms), scroll up (`Verified`, 1 call, 16.4 ms), and scroll up at top edge (`Already at limit`, 0 calls, 4.0 ms), with 0 excluded-window changes. Hover is unavailable via AT-SPI.
- **5.4C — RemoteDesktop + libei diagnostic (`native/linux/mouse_portal.py`, `native/linux/test_mouse_portal.py`).** Opt-in permission-check lifecycle that requests pointer-only `RemoteDesktop` + single window `ScreenCast`, verifies actual returned grant and stream, connects `ConnectToEIS` via `libei.so.1`, reads seat capabilities without binding or emitting input, and closes cleanly on completion, denial, cancellation, revocation, lock loss, or portal owner replacement. Covered by unit tests including a real local `libei`/`libeis` socket handshake. Live interactive user picker acceptance remains unrun.
- **5.4D / 5.5 / 5.6 — Private wlroots 0.19 `wl_pointer` workspace (`native/linux/mouse_workspace.c`, `mouse_workspace.py`, `mouse_surface.py`).** Runs two disposable GTK 3 Wayland surfaces (same title, zero host input, zero listening socket, zero XWayland) on a private headless wlroots 0.19 compositor enforcing per-event surface hit testing and rejecting overlap/occlusion (`second_x`). Fixed the `wlr_xdg_shell.c:134` shutdown listener assertion by removing `new_top`/`popup` listeners in `workspace_close()`, and switched preview rendering from `cairo.Context` (`python3-gi-cairo` absent) to `GdkPixbuf.Pixbuf` + `Gtk.Image` with explicit `ctypes` signatures, `workspace_copy_rgba`, `workspace_is_held`, and `workspace_is_retired`. Compiled cleanly with `-std=c11 -Wall -Wextra -Werror` into an external build directory (`PHASE5_BUILD=/tmp/phase5-wayland.3xBx008P/build`).
  - `unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/mouse_workspace.py --smoke` passed (exit 0, double-close clean): hover, single click, already-selected idempotency (0 events), double-click, scroll down/up, verified top scroll edge (`Already at limit`, 0 events), dismissal and duplicate approval (0 events), pre-dispatch Stop (0 events), stale geometry invalidation (0 events), and compositor overlap rejection (`second_x = 0`, 0 events on both target and canary).
  - Real GTK/Wayland finding: repeating a double-click on the same widget coordinates within `gtk-double-click-time` (400 ms) triggers GTK's multi-press sequence (selection resets on the 3rd press); the broker correctly reported `Outcome unknown · Expected state was not observed` without auto-retrying.
  - `unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/mouse_workspace.py --acceptance --trials 100` passed (exit 0, 1m13s, double-clicks spaced past `gtk-double-click-time`):
    - Hover: **100/100** verified, **100** `wl_pointer` events, p95 **40.55 ms**
    - Single left-click: **100/100** verified, **300** `wl_pointer` events, p95 **103.06 ms**
    - Double left-click: **100/100** verified, **500** `wl_pointer` events, p95 **184.05 ms**
    - Scroll down: **100/100** verified, **200** `wl_pointer` events, p95 **71.15 ms**
    - **100** real `wl_pointer` Stop trials: p95 **1.025 ms** disarm, **150** events before disarm, **25** compositor-held button cleanups, **25** retired sessions, **0** canary events, **0** duplicate executions, **0** dispatches after Stop, **0** held buttons.
- **Regression and unit checks:** 86 portable + 90 Linux Python tests passed (176 total; 1,000 simulated Stop races p95 0.004 ms). Cooperating fixture smoke passed (Stop ack 10.2 ms, canary 0) and in-process GTK acceptance passed (100/100 per action; 100 Stop trials p95 0.003 ms, 25 owned cleanups). Both `smoke.py` and `vision_smoke.py` passed on native Wayland preview and XWayland floating. Prompt-free `mouse_probe.py` matched the advertised portal surface. Existing `target/debug/simulator` passed. `cargo`/`rustc` are not installed on this host (`~/.cargo/bin` absent), so fresh Cargo fmt/clippy/test/release checks remain unverified.
- **Remaining desktop blockers:** Arbitrary already-open GNOME Wayland desktop windows remain in Guide mode until a Mutter/compositor integration enforces atomic window-bound dispatch and independent physical takeover detection. Physical session lock, live user RemoteDesktop picker prompt, KDE, XWayland targets, host wlroots, mixed DPI, multi-monitor, and Flatpak builds remain unverified.

#### GNOME Text Editor control in the regular companion

`companion.py --app-control` enables an experimental editor selector, a visible window map, and single-use review for word selection and one-step vertical scrolling. The local AT-SPI adapter checks the application executable, PID, accessibility bus and window object, and rechecks the control, geometry and requested effect after the user returns focus to the selected editor. It sends one semantic operation and reads back its result. Commands can be typed or submitted by editing and confirming an F8 transcript. Approval expires after at most ten seconds and the control lease after sixty seconds. Stop invalidates pending approval independently of accessibility reads. An operation already handed to the editor can have an unknown outcome.

Live verification on Ubuntu GNOME Wayland with GNOME Text Editor 50.1 used two disposable editor processes and synthetic documents on a private session bus. Word selection and bounded scrolling in both directions succeeded with no excluded-window changes. A different active window yielded zero dispatches. The regular companion test verified window-map visibility and removal on Stop. A separate headless GNOME 50.1 test verified the full panel path for word selection and scrolling, including local approval and a focus handoff. It used synthetic focus changes on a private compositor seat and an unlocked-state test double. Six targeted tests cover parsing, stale targets, focus loss, approval consumption, Stop during revalidation, and missing acknowledgement.

The adapter covers GNOME Text Editor selection and scroll. GTK 4 tabs exposed no verified selection operation in the installed version. Generic buttons, a desktop overlay, other applications, global physical takeover, and broader acceptance still require separate work. The private Wayland workspace remains the real pointer test path.

#### Phase 5 mouse gesture expansion

The private wlroots workspace now exposes right and middle clicks, in-window drag, and horizontal scroll alongside hover, left click, double-click, and vertical scroll. The preview marks the reviewed target and both drag endpoints. The compositor checks the live surface before each event. The broker revokes pending actions and clears its own left, right, or middle button hold on Stop. The fixture reports whether the context menu opened, its item ran, a middle click arrived, the handle dropped, or either scroll position changed. Each context operation requires its own approval.

The regular GNOME Text Editor companion adds **Click Document Properties** and **Click Main Menu**. The adapter matches a visible toggle with the expected action, invokes it once after approval, and reads back the pressed state. If the popover is already open, approval leaves it open. **Double-click the word Example** selects the word through the editor's text interface and reports the actual selection. The two-editor test used synthetic documents and observed zero changes in the excluded editor. Real pointer delivery on stock GNOME Wayland still requires compositor-enforced window scope and independent physical takeover detection.

Verified results after the final gesture-expansion edits (2026-12-27):

- **Unit tests:** 86/86 portable (`apps/companion`, 1,000 simulated Stop races p95 0.002 ms) and 97/97 Linux (`native/linux`, including 7/7 `test_app_actions.py`).
- **GNOME Text Editor smoke (`dbus-run-session -- python3 native/linux/app_control_smoke.py`):** exit 0 — verified word selection, vertical scroll down/up, regular companion map preview & Stop clearing, different-active-window blocking before dispatch, Document Properties click, and Main Menu click, with zero excluded-window changes.
- **Expanded wlroots 0.19 workspace smoke (`unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/companion.py --mouse-workspace smoke`):** exit 0 — all 10 gestures verified (plus repeat double-click, context-menu gating, scroll edge limit, dismissal, Stop, stale geometry, overlap rejection, canary 0). Fixed a spurious automated-mode abort in `mouse_workspace.py` by routing host focus/pointer signals through `user_interrupt()` so they only fire in interactive mode (Stop, lock loss, disconnect, and stale-state revocation remain active in both modes).
- **Expanded 100-trial real `wl_pointer` acceptance (`unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/mouse_workspace.py --acceptance --trials 100`, 2m28s, exit 0):**
  - Hover: 100/100 (100 events, p95 47.91 ms) · Left click: 100/100 (300, p95 109.37 ms) · Double-click: 100/100 (500, p95 208.45 ms)
  - Scroll down: 100/100 (200, p95 79.47 ms) · Scroll right: 100/100 (200, p95 78.10 ms) · Scroll left: 100/100 (200, p95 80.37 ms)
  - Right-click: 100/100 (300, p95 109.67 ms) · Middle-click: 100/100 (300, p95 108.49 ms) · Drag: 100/100 (400, p95 146.51 ms) · Context menu click: 100/100 (300, p95 118.60 ms)
  - 100 real `wl_pointer` Stop trials (including right/middle/drag mid-press): p95 **1.242 ms**, 150 events before disarm, 25 compositor-held cleanups, 25 retired sessions, 0 canary events, 0 duplicate executions, 0 dispatches after Stop, 0 held buttons.

#### GNOME main desktop control verification · 2026-12-27

On Ubuntu 26.04.1 x86-64, GNOME Shell 50.1, RemoteDesktop v2, ScreenCast v5 and libei 1.5.0, the user approved monitor, mouse and keyboard access through the GNOME picker. The floating companion located a labelled button in a native GTK app on the main desktop, marked it, clicked it with libei after approval and typed `Example 123` into the field focused by the button. The app recorded both events on two runs. One earlier lookup reported a miss and sent no input. Chrome, VS Code, Settings, Files and additional monitor layouts remain unverified.

The desktop locator uses request IDs that match the worker protocol and surfaces lookup errors. Pointer dispatch requires a unique EIS region for the shared monitor and a fresh match for the reviewed visual target. Keyboard-only requests wait for the companion to lose focus. Tests against libeis cover cancellation between motion and button press and rejection of an unmatched monitor. GNOME’s global virtual pointer provides best-effort window targeting.

The offline worker resolved `search field` to the visible Brave address bar in a user-supplied screenshot using the full placeholder text.

The user subsequently confirmed that the companion clicked Brave’s address bar and typed `ChatGPT`. The shared AT-SPI locator now recognizes generic search requests through accessible roles and names such as “Find files,” “Filter extensions,” and “Search settings,” with visible OCR corroboration. Synthetic fixtures cover those labels, a named search-box role, ambiguity, and a search-like button that should not match an editable field. Live recognition in other apps remains unverified.

Keyboard-first commands now wait for GTK top-level keyboard focus to leave the companion, with a 15-second Alt+Tab handoff and a short settling period. Regression tests exercise focus leaving while the window remains active and timeout while the companion retains keyboard focus.

#### Gemini desktop tasks and action cursor

`--desktop-control --gemini` uses structured Gemini proposals for task interpretation and uses the existing locator for accessibility, OCR and masked visual grounding. Review binds local approval to each resolved action. The controller observes the screen after input, rechecks each target against a fresh frame, and checks the result when the screen shows a change. A moved target requires fresh review, and recovery only redescribes a target before action. Recent instructions stay in memory for the grant. Offline mode keeps the local command parser.

The XWayland floating companion uses an original click-through cursor with a durable review target, movement and click feedback, and Deliberate, Balanced and Fast speeds. The native Wayland panel uses a marked preview. The mode menu offers Guide, Review and Auto. Pause or Cancel can interrupt tasks and Stop revokes the grant. Launch proposals use the installed desktop entry and a local GTK launch context. Keyboard steps check available AT-SPI focus evidence and retain the Alt+Tab handoff when GNOME needs it.

On Ubuntu 26.04.1 x86-64 and GNOME Shell 50.1, live Gemini resolved the fresh-tab search phrasing, preserved `Facebook` and `facebook.com` as search terms, and verified the outcome shown in a synthetic results image. The live GTK smoke used synthetic frames and mocked input to verify two successive previews and approvals, pause and resume, and the search action in XWayland and native Wayland. The installed Calculator mapped a visible window through the Gio launcher in a disposable D-Bus session. The Python suites passed 105 portable tests and 123 Linux tests, including libei round-trip, cancellation and stale-target coverage. Full browser tasks through the current GNOME permission picker and the cross-app accuracy targets still need acceptance runs. Stock GNOME has no verified global physical takeover interface for this EIS sender.

On 2026-12-28, the named-app path was changed to confirm the foreground app before preview and again before dispatch. Browser tab lookup is limited to the top of the confirmed browser window. The browser search uses the confirmed window’s search shortcut so the address bar and the new-tab page’s search widget cannot compete for a visual match. The cursor now uses a fixed arrow with a shallower movement path, and the panel wraps errors below the controls. Tests cover another app in the same monitor image, a plus below the tab strip, focus loss, and browser search dispatch. A disposable Brave run reported two active AT-SPI windows, so the live path still stops when GNOME cannot uniquely identify the foreground window.

The checklist below records the original, broader architecture milestone.

- [ ] Add broker and policy crates, scoped local consent, takeover, protected-field checks and single-use approval. Begin with a disposable editor and a semantic SetBold action with an explicit desired state.
- [ ] Match the observed UI role and target again just before input. Prefer semantic operations. For a toggle, read current state first, skip if already correct, and verify after the change.
- [ ] Add pointer motion, click, scroll, bounded typing and drag individually after each passes interruption tests. Track synthetic holds separately from physical keys. Treat unsupported target identity or inability to detect takeover as guide-only.
- [ ] Test a frozen model, blocked UI thread, interrupted drag, user-held modifier, stale display, lost grant, lock and broker restart.

Exit when the entire editor flow works on a real Linux session, every injected stale-target case causes zero new dispatches, and Stop is available while inference stalls.

#### Phase 6 · Linux application-aware control

SkyDive confirms launched windows, binds follow-up requests to the confirmed window, and combines live AT-SPI controls with masked screen observations. Gemini retains the goal and conditions while choosing one next action from each fresh observation. The controller checks that the window is current before input and pauses for review before using a newly opened app. A native smoke verified the Files launch, indexed search and first matching folder workflow on GNOME. The broader application matrix and earlier GNOME pointer acceptance remain open. See the [Phase 6 workflow and evidence](docs/PHASE_6.md).

### 5 · Windows port

- [ ] Implement the [Windows adapter](native/windows/AGENTS.md), including a WinUI picker, capture pool, UI Automation target, restricted event fallback and accessible Stop.
- [ ] Exercise two displays with mixed DPI, negative origin, protected targets, input layout changes, session switch and partial event delivery.
- [ ] Build x64 and ARM64 packages on supported toolchains. Test clean installation, per-user permissions, update, rollback and removal.

Exit per architecture after running the same editor scenarios, capture privacy checks and cancellation tests on a native machine.

### 6 · macOS port

- [ ] Implement the [Mac adapter](native/macos/AGENTS.md), including permission state, SwiftUI shell, ScreenCaptureKit frames and Accessibility queries.
- [ ] Integrate a shortcut and a visible stop surface. Add a helper only when background activation is a product requirement. Test screen and accessibility revocation separately.
- [ ] Verify on Apple Silicon. Add Intel to the support matrix only after an independent signed build and native hardware run.

Exit when permission prompts, upgrades, editable text, monitor switches, protected fields, physical takeover and quit all pass with a signed build.

### 7 · Streaming media and steering

- [ ] Add opt-in push-to-talk, device switching, interruption and mute. Acknowledge mic revocation locally, drop queued samples and ignore callbacks from retired devices.
- [ ] Negotiate actual provider capabilities. Begin with sampled masked images and final speech transcripts. For duplex providers, add timestamped audio and continuous observations on distinct queues with a common monotonic clock.
- [ ] Test 1280×720 at 10 fps as an initial experiment. Drop superseded pending frames before encoding, request a fresh keyframe after display changes, measure readable text and downshift under pressure. Bound audio queues and signal gaps.
- [ ] Treat partial utterances as provisional intent. A correction cancels pending actions and stale narration. Require final input plus local confirmation for any high-impact change. Keep Stop independent of speech recognition.

Exit when late audio cannot restart listening, interrupted speech cannot authorize a stale action and reconnect requires a fresh frame and intent.

### 8 · Operational readiness

- [ ] Introduce opt-in local diagnostics, privacy-preserving receipt storage, data deletion controls and configurable retention. Ensure diagnostics survive a crash without recording content.
- [ ] Complete policy tests for external communication, irreversible changes and untrusted instructions. Keep unsupported categories denied. Test worker identity checks and broker shutdown after shell loss.
- [ ] Run the acceptance matrix below. Record failures and disable affected capabilities in builds until resolved.
- [ ] Build a support matrix with app version, OS, architecture, display server, backend, device, provider, test date and capability-level results. Include denial and recovery paths.

### 9 · Packaging and release

- [ ] Pin supported SDKs and package manifests. Build in isolated CI with a locked dependency graph. Generate an SBOM, third-party notices and artifact checksums per release.
- [ ] Use protected release jobs with maintainer approval for signing. Keep credentials out of PR jobs. Verify installer signatures, provenance, update authenticity and recovery from an interrupted update.
- [ ] Exercise Flatpak permissions, MSIX install and signed/notarized Mac app upgrades. Ensure uninstall removes login helpers. Validate configuration migration and rollback on a clean profile and an upgraded profile.
- [ ] Release guidance first. Roll out control per tested target. Document known limits and a rollback procedure. Publish provider disclosures and privacy defaults before enabling cloud capture.

## 7. Measurement and release gates

These are proposed acceptance criteria. Record the denominator and any exclusions. Measure separately on every advertised platform. Use disposable local targets and fixed synthetic inputs to avoid real-world side effects.

| Area | Procedure | Initial gate |
|---|---|---|
| Correctness | 100 editor tasks per supported combination, including already-correct and absent controls | At least 95 verified completions per 100 valid tasks, every missing target handled safely, zero wrong-window effects |
| Cancellation | 1,000 simulated races and 100 native interruptions per platform | Zero new dispatches after broker cancellation. p95 local Stop to disarm under 100 ms. All agent-held input released. |
| Consent | Deny each permission, revoke during work, change account and restart | Zero unexpected re-prompts, exports or actions beyond granted scope |
| Privacy | Excluded-window and text canaries, inspect masked frames, diagnostics and crash collection | Zero canary occurrences outside the approved source. Offline mode produces zero provider connections. |
| Verification | Drop acknowledgements, reorder requests, deliver duplicates, crash at dispatch boundary | At most one attempt per action. Unknown effects surfaced and never auto-replayed. |
| Performance | Cold and warm runs, slow encoder, constrained network and stalled provider | Bounded queues. Record p50/p95/p99 capture, mask, encode, transfer, inference, policy, dispatch and visible confirmation. |
| Endurance | Eight-hour mixed session with display, network and mic changes | No stuck input, orphan workers or monotonic resource growth after warm-up |
| Accessibility | Keyboard only, screen reader, enlarged text, high contrast and reduced motion | Consent, target, review, mute, Stop and recovery reachable and understandable |
| Update | Fresh install, upgrade, failed upgrade, rollback and uninstall | No unintended access grants, orphan autostart entries or lost user settings |

Track mutually exclusive failures such as wrong target, wrong action, stale frame, refusal, provider timeout and verification timeout. For every run retain build ID, OS, provider version, cost per verified success and outcome counts. Record only synthetic task identifiers and durations by default. A failed safety gate blocks that capability from release even when average accuracy passes.

## 8. First implementation pull requests

1. Extend the simulator with a fake clock and explicit instruction revisions. Present a second intent while the first decision is pending. Prove the late response cannot change the editor.
2. Extract the coordinate transforms and test valid corners, invalid padding and mixed-DPI transitions. Render the computed hint into a fixture preview.
3. Add the versioned control protocol, peer shutdown behavior and two-process integration tests. Demonstrate broker disarm on shell disconnect.
4. Add a Linux capability probe and picker, then render one local frame in the preview. Document granted scope and handle cancellation before integrating inference.
5. Add a local scripted hint, masking and canary checks. Record an actual GNOME and KDE run before the first cloud connection.

Each pull request should include what changed, affected authority, exact test commands, native evidence where available, current limitations and the next dependency it unlocks.
