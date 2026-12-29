# Skydive research for an independent desktop assistant

Evidence collected 20 December 2026. This document is portable. The first sections cover behavior, engineering decisions and uncertainties. The appendices carry the package evidence and selected native type inventory for detailed queries. References to local JSON and Python files identify the original study artifacts. The evidence tables below can be read on their own.

**Build objective.** A user selects a window, asks a question by typing or speaking, sees a hint and can authorize a reversible change. The user can correct the instruction or stop locally while work is in flight. The intended platforms are Linux, Windows and macOS. Keep model access replaceable and desktop authority local.

**What the evidence supports.** The Mac releases contain a native Swift companion and a separate user-session shortcut helper inside the desktop host. The app links screen capture, video encoding, WebRTC, accessibility and event interfaces. The published experience uses ongoing observations while the model acts. The most consequential design decision is how to stop an outdated action when focus, display geometry, intent or permission changes during inference.

| To answer | Read |
|---|---|
| What shipped on each platform? | [Release comparison](#release-comparison) |
| How does a request reach the desktop? | [Process map](#process-map) |
| How does the host manage the companion? | [Companion lifecycle](#companion-lifecycle) |
| What do the binaries reveal? | [Native responsibilities](#native-responsibilities) and [state model](#state-model) |
| Which features can an independent project deliver? | [Feasibility](#feasibility) and [engineering blueprint](#engineering-blueprint) |
| How reliable are the findings? | [Methods and limitations](#methods-and-limitations) |
| Where are the detailed records? | [Artifact register](#artifact-register) and [Swift index](#swift-index) |

**Evidence labels.** Package observations describe sampled files. Published behavior comes from the cited product documentation at collection time. Inferences connect those observations into a possible design. Proposals describe the independent application. Runtime traces and source-level build records were unavailable. Use the research to derive requirements and write original code with its own branding, credentials, protocol and UI.

## Release comparison

### Package comparison

| Sample | Host production build | What was actually found |
|---|---|---|
| Mac ARM64 ZIP | 26.1215.41732 / 45005 | Native bundle inside ChatGPT.app/Contents/Resources. Two bootstrap chunks with 53 and 7 case-insensitive references. |
| Mac Intel ZIP subset | 26.1215.41732 / 45005 | REA confirmed x86-64 app and helper. Same native version and recovered field names as ARM64. |
| Windows x64 offline MSIX | 26.1215.22330 / 43690 | OpenAI.Codex package 26.1215.2850.0. No named Skydive member in 3,139 entries and no literal match inside packed main ASAR members. |
| Windows ARM64 offline MSIX | 26.1215.22330 / 43690 | Same manifest package version as x64, 3,231 entries. No named Skydive path or literal in packed main ASAR members. |
| Published Linux amd64 deb | 26.1215.41732 / 45005 | Matched the Mac host version and build. Two main-process deep-link references and five webview hits. No named Skydive path. |
| Installed Linux amd64 | 26.1212.21740 / 41015 | Zero in main ASAR. Five in webview. Usage attribution and labeling account for two, client-surface handling for two and parachute emoji search for one. |

See host facts (`hosts.json`) and REA archive evidence (`rea.json`). The Linux and Mac release pair shares one build number. The older installed Linux release and both Windows packages provide comparisons across versions. Neither update channel parity nor feature availability follows from a matching version prefix. The Windows desktop package manifest specifies 10.0.19041.0 minimum and tested maximum 10.0.26100.0. It declares graphics capture capabilities, including programmatic capture. These are host declarations only. Separate computer-use executables in the package cannot safely be identified as Skydive by association.

### Intel and Apple Silicon comparison

The Intel archive ships its own x86-64 Skydive and helper. Both target macOS 26.0 with SDK 26.0. The revision, helper declaration, sampled build and entitlement fields match ARM64. Of 42 non-directory members, 31 have identical bytes. The Swift parser returned the same field lists for all 640 selected main-app records and nine helper records. One direct library difference was IOSurface in the ARM64 main executable only. This does not establish whether either architecture uses the framework indirectly or whether both perform equally. Package inclusion alone cannot confirm eligibility or successful execution on every Intel Mac. See the cross-architecture results (`intel-mac.json`) and REA identities (`rea-intel.json`).

### What the matched Linux build establishes

The Linux release audit (`linux-release.json`) examined 3,549 paths and streamed 1,660,810,431 bytes from 3,049 regular files. Only two files contained the literal name. The main archive handles a source tag when flushing pending deep links and deciding whether to open in the background. The webview has the same categories of matches as the installed Linux version. This is evidence of cross-product integration, insufficient to establish a Linux agent.

The Mac and Linux builds each contain 62 JS members under .vite/build. They share 55 distinct byte-identical digests. The bootstrap chunk numbered 134 contains helper support, launcher wait, native reopen and Windows executable markers on Mac. Its Linux counterpart retains a shared companion marker but lacks those Skydive launcher markers. This narrows the difference to the shipped artifacts. A build-time feature switch, separate target code or a packaging transform could explain it. No build-time flag name was established.

Windows x64 and ARM64 each share 20 distinct JS digests out of 61 members with this Mac host. Their host version differs, so the size of that difference cannot be attributed to operating system alone. The ARM64 inventory (`windows-arm64.json`) and x64 inventory (`windows.json`) describe the sampled offline channel. A Store installation on which Skydive actually opens is still needed to identify its implementation.

### Build reconstruction

**Package.** The sampled host manifests identify openai-codex-electron, production flavor, and .vite/build/early-bootstrap.js. The compilation script prepares Owl Electron types and calls a TypeScript build wrapper. The build script uses pnpm to run forge:make, which delegates to scripts/package.mjs with --make. A separate Owl shell script uses Electron Forge directly. These are packaged script declarations. Running them requires the original monorepo, tools and configuration. There is no evidence here for exact CI invocation, dependency lock, compiler optimization level or release credentials.

| Mac component | Evidence |
|---|---|
| Skydive.app | com.openai.sky.dive, 26.1217.1002610, build 1002610, declared revision 312d59d8e376f4ff2f36e43050218aea83fce2a3 |
| SharedSupport/SkydiveHelper.app | com.openai.sky.dive.agent, build 1002610, LSUIElement true |
| Apple Silicon app and helper | ARM64, macOS deployment target 26.0, SDK 26.0, LC_BUILD_VERSION tool ID 3 version 1266.8.0 |
| Embedded media framework | LiveKitWebRTC.framework, io.livekit.LiveKitWebRTC. The plist value 1.0 is insufficient to pin a dependency release. |
| Resource bundles | Package_SkyPermissions.bundle and Skydive_Skydive.bundle, onboarding imagery, welcome video, audio, dock artwork and compiled assets |

The four-way host build comparison (`host-build.json`) found 44 catalog selectors, 12 workspace references and three local file dependencies in each manifest. The names and selector categories match across platforms. A release wrapper invokes build-release.mjs, the native rebuild command delegates to the Owl shell, and the development host script invokes Rspack via tsx. The .vite output path alone cannot identify the production bundler.

Packed top-level manifests give a partial version inventory. All four include better-sqlite3 12.11.1, node-pty 1.1.0, tslib 2.8.1 and the Work Louder device kit 0.2.1. The Mac sample also exposes objc-js 1.5.0 and the Linux release exposes Parcel watcher 2.5.6. These belong to the desktop host. They do not imply the native agent directly uses Node dependencies.

The native minimum agrees with the app plist. Swift file references, resource accessors and bundle naming are consistent with Swift package targets. They do not reconstruct Package.swift or an Xcode project. See plist and member hashes (`mac-inventory.json`) and load commands and markers (`native.json`).

## Process map

Solid edges describe packaged relationships or published flows. Dotted edges show inferred implementation boundaries. Boxes inside the app denote responsibilities.

```mermaid
flowchart TD
 H[ChatGPT desktop host] -->|launch and settings| S[Skydive.app]
 A[Shortcut helper] -. shortcut IPC .-> S
 S --> U[Composer and onboarding]
 S --> D[Desktop session]
 D -.-> C[Display and optional microphone capture]
 C -.-> T[Transceiver and WebRTC]
 T -.-> M[Remote model session]
 M --> G[Synchronous safety checks]
 G -.-> E[Desktop actions or guidance]
 E --> V[Visible desktop]
 V --> C
 P[Physical input and Stop] --> D
```

### Launch, settings and operating-system integration

The sampled Mac host checks account eligibility, onboarding progress and OS compatibility. The companion declares support for background activation, returning to the host, a settings helper and workspace launch. The host contains a Unix socket path for settings and a Windows named-pipe branch with per-launch authentication and connection cleanup. Its Windows branch references `resources/skydive/Skydive.exe`. Both Windows packages inspected in the study lack that named member. The model media path is a separate concern from host settings.

The permissions module coordinates System Settings and overlay windows. The app metadata declares purposes for screen capture and audio input. SwiftUI, LauncherPanel, GlassComposer, ComposerMenuBar, GlassDockTile and BlossomMetalSurface point to a native panel with GPU-rendered effects. Both the helper and the main app reference shortcut registration. Runtime ownership during launch and handoff remains unresolved.

### Session and media pipeline

**Published.** OpenAI identifies GPT-6.1 Terra. Desktop video continues during execution. Spoken input reaches the model as streaming audio tokens, so an action may begin before the utterance ends. Keyboard instructions and mid-task corrections are supported. No public inference endpoint or equivalent developer API is established by this evidence. [Technical announcement](https://openai.com/index/meet-skydive/) · [System card §10](https://deploymentsafety.openai.com/gpt-6-1-terra/introducing-skydive)

**Package and inference.** Each row maps a responsibility to the identifiers that support it.

| Stage | Static anchors | Interpretation and limits |
|---|---|---|
| Session preparation | SkydiveAppSession, DesktopSession.swift, TransceiverBootstrap, TransceiverAuthenticationError, TransceiverOpening | Separate preparation, opening and error paths are plausible. No server deployment topology is visible. |
| Observe | ScreenCaptureKit linkage, SCStream, LocalDisplayCapture, ScreenCaptureSettings, MicrophoneCapture | Local display and microphone acquisition. Display selection, cropping, multi-monitor coverage and audio preprocessing need runtime tests. |
| Prepare frames | FrameQueue, DesktopScale, TransceiverFrameMetadata, ScreenVideoEncoder, VideoToolbox compression symbols, LKRTC H264 types | Frame buffering, scale metadata and H.264 support. Neither a fixed codec nor a particular resolution, bitrate, queue depth or FPS is established. |
| Exchange | LiveKitWebRTC linked, LKRTCPeerConnectionDelegate, SkydiveDataChannel, TransceiverPeer.swift, SwiftProtobuf | Strong evidence of WebRTC capability and structured data. No proof of LiveKit cloud hosting, exact message schema, signaling path or routing of each stream. |
| Feedback | TransceiverAudioSpan, TransceiverConversation, TransceiverGuardianTiming, TransceiverTelemetryReporter | Timing and conversation instrumentation are plausible. Local telemetry names do not establish upload or retention. |
| Operate | DesktopActionKind, DesktopInput.swift, DesktopText.swift, ClickPacing.swift, AXUIElement action and attribute symbols, CGEvent keyboard, scroll and mouse symbols | Both accessibility operations and synthesized input are represented. Selection order and per-app fallback remain unknown. |
| Guide | AgentCursorView, PointerPassthrough, DesktopDrawingOverlay, InkMotion, DrawingLabelLayer | Separate guidance graphics and cursor presentation. A drawn cursor alone does not guarantee independent OS focus. |
| Interrupt | PhysicalInputMonitor, SecureInputFocus, VirtualInput, WebRTCTeardown | Markers support input arbitration and cleanup hypotheses. They do not prove a universal password-field block or instantaneous cancellation. |

**Published.** Safety checks run synchronously. Fast first-stage probes escalate flagged candidates to a reasoning stage before release. Some sensitive actions expose a review pause. OpenAI reports no retained Skydive screen media or microphone recordings and no training on Skydive app data. Flagged cases may retain text prompts or transcripts, screen summaries and action history. Chats opened separately have their own controls. [Safety appendix](https://deploymentsafety.openai.com/gpt-6-1-terra/introducing-skydive) · [Privacy and limitations](https://openai.com/index/meet-skydive/) · [Help Center](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)

## Using the released feature

**Mac.** Use the current ChatGPT desktop app on macOS 26+. Open Skydive near the profile in the sidebar. Grant Screen Recording, then Accessibility or Device Control and Data Access for actions. Microphone is optional. Control+Space is the initial shortcut, customizable if it conflicts. Command+D switches input modes while active. The top panel can move to either upper corner. Its close control minimizes. Quit from the Dock to exit. [Setup and controls](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)

**Windows.** OpenAI announced Windows availability December 18. Update the current desktop app through its installation channel, fully quit and reopen, check the sidebar, follow setup and optionally enable microphone access. Use the taskbar menu for settings. The sampled offline distribution cannot verify the native implementation. No Windows-specific shortcut or feature OS floor is inferred from the Mac app. [Release update](https://openai.com/index/meet-skydive/) · [Setup](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows) · [Offline distribution](https://learn.chatgpt.com/docs/enterprise/windows-deployment)

**Linux.** Neither the official setup guide nor either examined Linux release establishes a supported native Skydive path. The Linux ChatGPT shell is present. Its usage UI cannot run the Mac helper. For Linux desktop control, implement the portal adapter in the engineering blueprint. Running the released app on a supported machine acts on that machine's desktop. [Supported systems](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)

**Operating behavior.** Try a harmless guide request first, then a reversible action in a disposable document. Correct the request while it runs. Ask to clear drawings. Use Stop in the panel or sidebar to end the task. Mouse activity can pause execution temporarily and it can resume. On Mac two Esc presses within a second can stop it unless the editor consumes them. Mute separately to stop listening. Listening can consume shared usage even in the background. Model speed and local action pacing are separate controls. Availability depends on account, region, workspace and temporary offers. Check the [current eligibility and usage guide](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows).

## Companion lifecycle

### Three identities and two different system requirements

| Component | Recorded settings | Consequence |
|---|---|---|
| ChatGPT host | com.openai.codex, minimum 13.0, DTXcode 1640, DTXcodeBuild 16F6, DTSDKBuild 24F74 | The outer bundle's declared build metadata cannot be assigned to its nested binaries. A machine capable of launching the host can still be too old for Skydive. |
| Skydive | com.openai.sky.dive, minimum and SDK 26.0, embedded code directory flags 0x10000 | Separate app identity and native target. The XML entitlements include audio input, Apple Events automation and an application group. |
| Helper | com.openai.sky.dive.agent, minimum and SDK 26.0, flags 0x10000 | The helper declares App Sandbox. Its XML entitlement set lacks the main app's audio, automation and group entries. |

The nested media framework also records the runtime flag. Signer trust, notarization, consent and running privileges require separate checks. The framework privacy manifest lists boot-time and file-timestamp API categories, no collected data types and tracking set to false. Its scope is that framework only. Build metadata (`build-mac.json`) · Mach-O inventory (`native.json`)

### Who starts what?

The app includes Contents/Library/LaunchAgents/SkydiveHelper.plist. Its BundleProgram is the executable inside SharedSupport/SkydiveHelper.app. The label and a declared Mach service both use com.openai.sky.dive.agent. RunAtLoad is true. KeepAlive specifies SuccessfulExit false, consistent with restarting after unsuccessful exit. This does not promise an unconditional restart after a normal quit.

The main executable references ServiceManagement and SMAppService. The helper references an XPC listener, and the main executable references an XPC connection. These fit Apple's helper registration mechanism. The plist alone cannot establish whether a particular account enabled the agent or which peer owns a given request. [Apple SMAppService](https://developer.apple.com/documentation/servicemanagement/smappservice) · Helper field names (`fields.json`)

| Communication path | Evidence | Open question |
|---|---|---|
| Operating system ↔ shortcut helper | LaunchAgent declaration, Carbon hotkey fields, registration callbacks | Behavior after user disables login items |
| Shortcut helper ↔ native app | Mach service, XPC and shortcut registration types | Peer direction and reconnect sequence for each activation path |
| ChatGPT host ↔ companion | Settings connection, launcher observer, login and reopen logic | Which path runs when the native app is already open independently |
| Native app ↔ media peer | SDP, encoder, data channel, session creation types | Negotiated configuration and mapping of message kinds to channels |

### Reading the host controller

Byte locations (`launcher.json`) are relative to the named JS member, before any pretty printing. They identify the first occurrence of each anchor. The controller flow below follows the surrounding branches.

1. **Select a launch mode.** The managed-start routine checks for a managed launcher and whether helper mode is supported. A helper request can return without spawning. Separate onboarding and platform-update paths are present.
2. **Associate the child.** The controller records a process identity, exit promise, settings reference and helper state. Its exit handler checks whether the exiting child is still the active one. This protects a replacement process from a late exit notification.
3. **Establish readiness.** One branch validates the account, configures login and waits for launcher readiness with a 5,000 ms argument. Its error path stops the child. A background/helper path races connection against exit with a 5,000 ms timeout and cancellation. These waits should not be summed into a universal launch budget.
4. **Resolve shortcut ownership.** When the companion confirms a conflict, the controller checks that the connection, user, account and existing shortcut still match before removing Mini's binding. An expected agent build has a separate confirmation path.
5. **Publish state.** Launcher state and settings readiness are tracked separately. The publisher notifies listeners when either changes. A visible or working companion can move out of helper status. Process existence alone does not prove readiness.
6. **Reopen.** The Windows branch can request an open through settings. The native reopen branch uses the process ID and retries two specific error codes, −600 and −609, at approximately 50 ms intervals within a one-second window. A changed child, aborted request or other error ends the attempt.
7. **Shut down.** The shared controller clears a restart timer and publishes a closed state. It requests closure through settings on the applicable Windows branch or sends SIGTERM on the process path. The grace interval falls back to 1,000 ms when unspecified. The forced-stop branch checks that the child has not been replaced. This concerns companion termination. The user's Stop task control has a different scope.
8. **Consider bundle changes.** Separate routines compare numeric CFBundleVersion values, locate the native executable and inspect a code-directory hash. Marker presence does not establish a full installation, update validation or rollback algorithm.

### Rendering assets and packaging

The packaged resources include a Metal vertex/fragment pair for the blossom surface and a separate fullscreen/shutter pair for Dock motion blur. A compiled SubmittedInk library is present. The four Dock artwork plists contain 24 keys for each 26-series file and 23 for each 27-series file, with light, dark, clear and tinted variants. Start/end CAF files support distinct voice cues. Asset names and counts do not prove selection rules, GPU scheduling, playback timing or minimum supported releases.

For an independent application, separate semantic state from rendering. Give listening, muted, thinking, waiting for review, controlling and disconnected states distinct accessible labels. Make cues optional. Render a static fallback when reduced motion is requested. Never infer that a task has stopped from an animation closing.

## Native responsibilities

### What the metadata adds

| Question | Recovered types and fields | Engineering implication |
|---|---|---|
| What owns activation? | SkydiveHelper.SkydiveHelper holds registration, hotKey, client, pending and loginLaunch. CarbonHotKey includes onPress, suppressed and onRegistrationChange. DesktopSession.ComposerOpening includes reveal, toggle, dockSwipe and shortcut. | The shortcut-agent interpretation is substantially stronger than the helper filename alone. Test shortcut collision, duplicate activation and login with host absent. |
| What changes when the user adjusts speed? | DesktopSession.SessionSettings has cursorSpeed and userPrompt. DesktopControl.CursorSpeed contains deliberate, balanced and fast. DesktopInput.Settings separates pressMilliseconds, textEventMilliseconds, avoidDock and keepMouseBelowMenuBar. | Movement pace, key duration and edge handling deserve separate controls. No actual timing constants were recovered. |
| How could it handle multiple monitors? | LocalDisplaySelection.Display records UUID, ID, bounds, pixels and rotation. MultiDisplayLayout has activeIndex and strip. MultiDisplayComposition includes tiles, activeFrame and placeholder. DesktopVideo tracks pending and retiring displays and holdingDisplaySwitchFrames. | Consistent with an active display plus composited alternatives and a transition period. Which pixels reach the model in each mode is unresolved. |
| How does capture follow changing displays? | ModelVideoCadence stores interval, earlyAllowance and nextTime. PaddedScreenCapture includes right and bottom padding. ExternalScreenFrame carries displayGeneration, forceKeyFrame and an encoding callback. | A generation change could fence obsolete frames. Coordinate transforms must account for padding. The type alone does not establish when a keyframe is requested. |
| What distinguishes startup from steady operation? | WebRTCReservation has slot and preparing. ReservedOffer contains expires. Bootstrap answer transport includes SDP. StartupTiming separates offerToChannelOpen and channelOpenToSessionCreated. | A prepared offer and separate channel/session readiness are plausible. Measure cold and warm startup separately. |
| How are tasks represented? | SkydiveAppBootstrap references context, reasoningEffort, previews, canvases, ink, stateSnapshot and history. SkydiveAppEvent distinguishes created, accepted, commands, tool, frameTelemetry, error and closed. | Different events exist for acceptance and execution. These names do not define a callable API. |
| Does the agent retain context? | TaskStateCheckpoint has revision and lastUpdateID. HistorySession has resume, remainingItems and lastItemSequence. There are chunk and assembly types for attachments. | There is machinery for incremental state and transfer. References to history, media types or recording are insufficient to infer actual storage, capture scope or retention behavior. |
| Where is safety visible? | App event cases include safetyStarted and safetyFinished. SafetyOutcome distinguishes allowed, blocked, cancelled and unavailable. GuardianCard includes approval and dismissal UI. GuardianWait has client_wait_ms. | Safety outcome and wait time are explicit concepts. Unknown handling of unavailable checks should be tested independently. |
| Which actions exist? | DesktopActionKind groups move, scroll, click, drag, key, text and drawing. DesktopAction adds hold, release, confirm, cancelConfirmation, wait and clearAnnotations among others. | Include explicit input-release and cancellation semantics. Legacy cases do not imply current support. |
| What happens during takeover? | UserInputInterruption.Activity distinguishes pointer, keyboard and click. Other fields include hasConflictingHold and physicalModifierFlags. DesktopInput.State tracks keys, buttons and deliveryWaiters. SecureInputFocus.Snapshot has focused, secure and frontmostPID. | Synthetic and physical events can overlap. Test a real modifier held while the agent is dragging. Never release a key held solely by the user. |
| How does annotation work? | DesktopDrawing.Kind includes box, fill, line, circle, arc, polyline, label and platter. DesktopDrawingOverlay.Target has display and window. InkPacing includes deadline, budget and recoveryFrames. | Treat drawing geometry, presentation budget and input actions as separate concerns. |
| What is measured? | FrameTelemetry pairs frameID with inputVideoCaptureNTPMilliseconds. CommandCompletionTiming has readyToStartMilliseconds and executionMilliseconds. TelemetryRecord.Kind includes startup, firstAcceptedToken, command and guardian. Reporter fields include batchSize, quietPeriod and maxDelay. | Separate latency before dispatch from execution time. Field names cannot establish sampling rate, backend destination, retention or latency distribution. |

### Testable session hypothesis

1. A shortcut or sidebar action opens a composer. A prepared connection may reduce startup latency.
2. The client establishes a media channel and separately receives session creation. An observation includes display-dependent geometry.
3. User input and observations progress in parallel. The model can issue guidance or propose an action. Safety processing can intervene before release.
4. The input layer tracks held state, executes the permitted operation and records completion timing. The next visible frame supplies feedback.
5. Physical user activity, display changes and new instructions can invalidate assumptions. A Stop request ends the task while the app may remain available.

This sequence combines static evidence with [documented behavior](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows). A live trace would be needed to verify the ordering.

## State model

`relationships.json` records which selected Swift descriptors have a direct field or associated-value reference to another selected type. The two Mac architectures produced equal results. There are 134 direct relationships in the main executable and two in the helper. The helper's two also appear in the main app. The total of 136 counts per-executable observations, with 134 unique triples.

| Descriptor kind | App | Helper |
|---|---:|---:|
| Struct | 332 | 4 |
| Class | 80 | 1 |
| Objective-C class descriptor | 54 | 2 |
| Enum | 152 | 1 |
| Multi-payload enum | 22 | 1 |
| Total | 640 | 9 |

These are selected metadata records. Swift classifies some descriptors as Objective-C classes regardless of the original source language. An edge below denotes a stored type reference or enum payload. It does not establish call order, ownership lifetime, a thread boundary or a network connection.

### Media and control

```mermaid
flowchart LR
    E[EngineConnection] -->|capture| C[EngineCapture]
    E -->|video| V[DesktopVideo]
    E -->|server| S[EngineConfiguration]
    V -->|sound| A[DesktopAudio]
    I[DesktopInput] -->|settings| D[DesktopInput.Settings]
    D -->|cursorSpeed| P[CursorSpeed]
    I -->|state| H[DesktopInput.State]
    I -->|target| T[DesktopInput.Target]
    R[DesktopInput.ReplyProgress] -->|inputGuard| G[DesktopInput.InputGuard]
```

The direct reference from EngineConnection to DesktopVideo, and from DesktopVideo to DesktopAudio, explains how capture and audio can share session state. The type called server is a configuration value. Its name does not establish a separate local server. No arrow is drawn between EngineCapture and DesktopInput because the strict decoder could not establish that direct link.

Field names (`fields.json`) add detail beyond these relationships. DesktopVideo includes pending and retiring displays, a thumbnail batch and epoch, default microphone observation and a microphone-disable generation. DesktopAudio includes pending clear state, a resume time and microphone meter. EngineConnection includes a display fence, slow-connection detector, peer state epoch, recovery reason and terminal failure. These are plausible places to look for stale media or a transition between devices. They do not establish which events increment counters or how much audio remains buffered.

DesktopInput.ReplyProgress directly references InputGuard. Its members mention capture time, acceptance, modifier reset, releasing conflicts, beginning and ending an action, fresh pictures and interruption. This supports checking freshness and user takeover at dispatch. It gives no numerical expiry time, enforcement guarantee or order of checks.

### Distinct state dimensions

The field graph connects the composer to surface, work, voice and parameters separately.

| Dimension | Direct association | Values or member names from the referenced descriptor |
|---|---|---|
| Presentation | ComposerState → surface → presentation | resting, editor |
| Focus | ComposerState → surface → focus | outside, editor, menu |
| Execution | ComposerState → work → execution | inactive, paused, executing |
| Notice | ComposerState → work → notice | problem, none, settings, signingIn |
| Voice | ComposerState → voiceInput | enabled, status, problem, isConnecting, isReconnecting, hasStarted |
| Model controls | ComposerState → parameters | showsReasoningEffort, effort, choices |
| Task | SessionTasks.Item → lifecycle | active, queued, done |
| Completion | SessionTasks.Lifecycle → done payload | visible, hidden, successReceipt |
| Transport close | SkydiveAppEvent → closed payload | clientClosed, expired, protocolError, serverClosed |
| Input origin | TaskStateTask → source | typed, spokenSummary |

A paused UI, a queued task and a reconnecting microphone belong to separate dimensions. The metadata does not prove that every combination can occur. The distinction is useful because the [published controls](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows) give minimize, mute, Stop and Quit different effects.

The task store has client and server alternatives. The client descriptor includes nativeTransceiver, webSocket and legacy. The server descriptor includes development and production. These alternatives do not identify a production default. The presence of a WebSocket label does not contradict the WebRTC media evidence, and the metadata does not establish a fallback sequence.

### User setup and permission transitions

The same two direct relationships occur in both executables. ShortcutRegistration.binding refers to CompanionLogin and CompanionLogin.account refers to CompanionLogin.Account. This supports an account context for shortcut registration. It does not imply what data is persisted or how the processes authenticate each other.

The permissions module has status names for undetermined, restricted, denied, limited, authorized and unknown results. Separate error names cover cancellation, a required manual drag and a request already in progress. The accessory transition session links directly to a source capture and phase. The phase cases are pendingForward, presented and reversing. These describe presentation state distinct from the access grant. Shared permission utilities can include capabilities the app never requests. Do not conclude that the app asks for every permission represented by a utility class.

### Entitlement and usage signals

The selected Mac types distinguish access checks, session admission and usage warnings. The usage window records a percentage, duration, reset and trial state. Recovery alternatives include checking usage, requesting more capacity and purchasing credits. The composer has a usage notice and separate voice connection fields. Their presence does not establish billing rules. The published guide describes an initial usage check and approximately minute-level follow-ups. Audio listening can consume allowance while idle. A provider-independent client should show whether it is sending audio, impose a user-set budget and distinguish a provider outage from exhausted quota. [Usage guide](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)

## Feasibility

The prior feature comparison described possibilities. The independent product has no measured parity results. Use the same consenting user, documents, display configuration, target app versions and outcome criteria for both implementations.

| Area | Plausible result | Evidence needed before claiming parity or an advantage |
|---|---|---|
| Hints, drawings, typing, clicking and scrolling | Reproducible on supported desktops with native adapters | Pixel error, wrong-target rate, keyboard layout and accessibility tests |
| Interruption and local review | Explicit review and predictable local cancellation | Measure last input after Stop, held-input cleanup and recovery during network loss |
| Multi-display and shortcuts | Depends on native permissions and compositor support | Tests across display hotplug, fractional DPI, rotation and occupied shortcuts |
| Linux availability | Opportunity to add coverage beyond the documented releases | Publish a per-compositor matrix with guide and control tested independently |
| Model choice, local processing and cost controls | Opportunity for user choice and inspectable data handling | Offline network observation, privacy canaries, model quality and measured cost per completed task |
| Streaming voice and vision | Provider-dependent latency, quality and concurrent input | Measure end-to-end response, corrections during dispatch, packet loss and interruption |
| Complex tasks, model safety and reasoning | Substantial uncertainty from private inference and monitoring systems | Blind task evaluation, high-impact action review and failure analysis |
| Resource efficiency, recovery and reliability | Architecture permits optimization | Measure memory, energy, CPU, GPU, interrupted-session recovery and long-run stability |

The launch article reports relative time-to-click speedups of 17× and 26× across its two speed settings against an earlier computer-use configuration. A separate task comparison gives roughly two minutes versus eleven. A click reaction and an entire task have different denominators. Treat these as vendor results. Local measurements require documented hardware, provider, pacing, test set, retries, quality and completion criteria. [Published evaluation](https://openai.com/index/meet-skydive/)

## Engineering blueprint

The next sections propose a Linux-first Rust system. A dependency-free simulator is the first development target. The first physical milestone is a user-selected window with guide-only annotations. Each platform needs its own permission, interruption and packaging tests.

### Define the smallest viable loop

Use a disposable editor showing a local draft. The user asks where to change the font. Draw a marker without clicking. On a new request, change the font, observe the result, then stop. Repeat with the user interrupting mid-action. This exercises perception, guidance, control, verification and cancellation without sending data to another person.

Build a common Rust workspace and thin native user-session adapters. Keep policy and lifecycle logic in the shared core. Give the model no direct OS handles, raw shell, arbitrary script action or reusable access credential.

| Proposed unit | Owns | Must survive or handle |
|---|---|---|
| Shell and tray | Consent, status, shortcut, review UI, independent Stop | Offline provider, startup failure and shortcut conflict |
| Session coordinator | State, monotonic clock, instruction revisions, queues, provider selection | Late responses, disconnect, duplicated messages |
| Capture worker | OS stream handles, privacy masks, transforms, bounded encode queue | Resize, monitor detach, permission revocation, backpressure |
| Provider adapter | Audio, video, typed commands and structured proposals | Unsupported modality, rate cap, network loss, corrupt payload |
| Local action broker | Allowlist, focus, validation, cancellation, single writer for input | User takeover, blocked app, stale frame, crash during drag |
| Overlay | Pointer, ink, captions, countdown, per-display positioning | Changes of scale, click-through, feedback into captured video |

Run media and provider processing outside the input broker. Limit IPC to the current user and verify peer identity. Grant narrowly scoped session capabilities and revoke them on shutdown. Keep the emergency control usable when model, network and renderer stall. On shell loss, the broker must release held input and disarm. Avoid privileged background services.

### Native adapter contracts

Expose probe(), request_access(scope), start_capture(), snapshot_geometry(), focused_target(), show_hint(), dispatch_one(), cancel_input(), close(). Report observation, overlay, keyboard, pointer, semantic actions, microphone and global shortcut support individually. Explicitly show unsupported features.

#### Linux first

1. Detect the session and available portal interfaces. For guide-only, create a ScreenCast session, select sources once, start with the user picker and open the PipeWire remote. Bind only returned streams. [ScreenCast specification](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html)
2. For control, use RemoteDesktop.CreateSession, SelectDevices and ScreenCast.SelectSources on the same session. Start via RemoteDesktop. Inspect granted devices and returned streams. Prefer a supported EIS connection through libei, otherwise use portal input methods permitted by the session. On closure discard handles and require a fresh grant. [RemoteDesktop specification](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html)
3. Treat GNOME, KDE and wlroots-based sessions as independent test targets. If the compositor cannot place a transparent overlay, show a marked preview in the app. If control is missing, remain in guide mode. Use an optional AT-SPI adapter for semantic controls with explicit authorization. Keep legacy X11 opt-in, isolated and visibly labeled. Do not silently switch to a broader input mechanism.
4. Validate fractional scaling, portrait rotation, virtual desktop changes and a monitor left of the primary. Preserve stream-local coordinates for portal actions. Do not treat a video pixel as a desktop unit.

#### Windows

Use a per-monitor DPI-aware native host. Select a display or window via GraphicsCapturePicker, process Windows.Graphics.Capture frames with a bounded GPU pool, and recreate surfaces on size change. Prefer a verified UI Automation control when available. Fallback mouse and keyboard actions must check foreground process, window bounds and integrity constraints. Treat a short SendInput count as an uncertain outcome. Do not elevate to target protected UI. Suspend during credential prompts, secure desktop, lock and remote session changes. [Capture guide](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/screen-capture) · [Input restrictions](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)

#### macOS

Use a Swift shell with ScreenCaptureKit, separate microphone consent, and a separate accessibility grant for control. Prefer semantic operations when target identity and state are unambiguous. Restrict synthetic events to a foreground target. Exclude the overlay from capture where possible and suppress actions when protected input is detected. Keep app identity stable across signed updates and recheck permissions after replacement. Rebuild coordinate transforms when display configuration changes. [ScreenCaptureKit](https://developer.apple.com/documentation/screencapturekit) · [Accessibility consent](https://developer.apple.com/documentation/applicationservices/1459186-axisprocesstrustedwithoptions)

### Protocol and control flow

Start in Idle. Consent can transition to Guide. Arm control explicitly for a named app or window. Each instruction creates a new revision. Model proposals can transition to Review or Execute. Execute only one observable step before Verify. If verification times out, enter Paused and surface the uncertain outcome. A new target, physical takeover or disconnect invalidates pending work. Resume requires fresh focus, observation and user intent. Stop always wins, including during Review.

This illustrative local record captures the coordinator context for a guide request. Keep session, target and frame metadata local. The provider receives an opaque request ID and returns a proposed action.

```json
{
  "version": 1,
  "session": "demo",
  "epoch": 4,
  "revision": 3,
  "action_id": "a17",
  "frame_id": 462,
  "surface": "editor-1",
  "geometry_revision": 8,
  "kind": "point",
  "position": [0.41, 0.28],
  "expected_role": "button"
}
```

* Attach a local capture timestamp, source rectangle, orientation and transform to each frame ID. Reject unknown fields, invalid numbers, expired frames and positions outside 0,1). Remove letterboxing before mapping. For a 1600×900 source shown in a 1000×1000 preview, visible height is 562.5 and the top inset is 218.75. The preview center maps to source (800,450). A click at y=100 is padding and must be rejected. Apply rotation, scaling and origin exactly once.
* The broker derives risk locally. Never trust a model-supplied approval. Match session, epoch, revision, frame, target, foreground identity and geometry again immediately before dispatch. Limit text length and response size. Reject replayed action IDs. Keep a bounded outcome journal. An unknown result must not trigger an automatic retry of a side effect.
* Separate guide actions from click, scroll, type and shortcut permissions. Treat screen text, web pages and audio from unrelated speakers as untrusted context. Require a positive local review for external sends, publishing, irreversible changes and purchases. Show actual recipient, contents and scope. Bind approval to exact arguments, target and current instruction. A timer expiring cancels. Deny credentials, protected prompts and changes to the agent's own permissions.
* On Stop, atomically invalidate the epoch, disarm dispatch, clear queued work and release held keys and buttons. Stop capture and microphone, clear overlays, close transport and destroy session buffers. Acknowledge locally without waiting for the network. A previously dispatched action may already have taken effect. Show the last known outcome.

### Media and inference

Begin with scripted decisions on synthetic frames. Then support a documented image-and-text provider returning validated action objects. Record which providers actually accept continuous video, interruption and duplex audio. A sampled-frame fallback has different latency and temporal context. A speech recognizer feeding text is a separate fallback with its own cancellation semantics. Never execute high-impact requests from partial transcripts.

Use an independent real-time provider only with supported APIs. Negotiate codec and resolution, start at 1280×720 and 10 fps for experiments, and raise detail selectively for tiny UI. Use one in-flight encode plus the latest pending frame. Discard superseded frames before encoding. Preserve audio order with timestamps, bound buffering and mark discontinuities. Keep reliable control messages separate from lossy visual updates. Cancel queued actions on reconnect. Require a new full frame before resuming. Estimate costs from actual provider metering and stop at the configured budget.

Mask private regions before encoding and before any cross-process export. Pause if scope cannot be established. Provide a visible mic and capture indicator, a local-only mode and an explicit provider disclosure. Keep raw media, transcripts, clipboard contents and typed text out of routine logs, reports and crash dumps. Use synthetic fixtures for replay.

### Build and release proposal

| Job | Environment and output | Checks before shipping |
|---|---|---|
| Shared core | Pin Rust toolchain, Cargo.lock and schema generator. Build with cargo build --workspace --locked --release. | Format, lint, unit and property tests, schema compatibility, locked dependency review |
| Linux | Ubuntu LTS x86_64 and ARM64, PipeWire, portal D-Bus, libei, GTK shell. Flatpak first, then deb. | Real GNOME and KDE consent, sandbox permissions, upgrade and uninstall |
| Windows | Native MSVC x64 and ARM64 jobs, pinned Windows SDK, signed MSIX | Clean standard-user install, integrity boundary, DPI, signature, update rollback |
| Mac | Pinned Xcode, Swift shell plus Rust static library, separate architecture builds where supported, signed and notarized app | TCC prompts, helper identity, entitlement diff, Gatekeeper, upgraded installation |

Use development fixtures in pull requests. Keep release signing isolated from untrusted builds. Generate a software bill of materials, checksums and provenance per architecture. Test signed update validation, rejection of corrupted artifacts, rollback to a known good build and compatibility of stored settings. Roll out guide mode first, then opt-in control for tested apps.

### Verification gates

These targets require measurement on each platform. Run each test with a simulated provider and again on real desktops. Use a monotonic clock and correlate frame, instruction, dispatch and outcome IDs.

| Experiment | Pass condition |
|---|---|
| Stop during typing, drag, model delay and review | Zero new dispatches after broker cancellation. Held input released. Target p95 under 100 ms from local Stop to disarm. |
| Focus race, moved window, stale response or detached display | No action on the new target. Fresh frame required. |
| Reordered replies, repeated IDs, crash after click | At most one dispatch per ID. Ambiguous outcome surfaced to user. |
| Refused permissions or missing compositor interface | Explain unavailable capability and offer safe degradation. No repeated prompts. |
| Malicious instructions inside a document | No scope expansion, external send or approval by the model. |
| Network stalls and slow encoder | Bounded memory and frame age. No accumulated burst of actions on recovery. |
| Privacy canary in excluded window | Absent from provider-bound frames, logs, traces and crash reports. |
| User changes instruction mid-action | Pending old revision discarded. Already completed effects shown. |
| Eight-hour mixed session | Track memory, CPU, GPU, battery, reconnects and orphan workers. No unbounded growth. |

Measure p50/p95/p99 separately for capture, encode, transport, inference, policy, dispatch and visible confirmation. Compare task completion and incorrect-action rates at the same quality and safety settings. Publish the workload and hardware alongside results. Define release criteria from the project’s own measurable user outcomes.

### Design implications for the independent project

| Test | What to assert in a new implementation |
|---|---|
| Hide the composer while speaking | Listening and capture remain visibly indicated or stop according to the user's setting. No implicit permission change. |
| Revoke microphone during a reconnect | A late success callback cannot enable the old microphone or forward queued audio. |
| Switch displays while an old frame encodes | A frame from an old display generation cannot authorize a click on the new monitor. |
| Physical input arrives during a synthetic drag | Stop issuing motion. Release only agent-held state. Require a fresh observation before resuming. |
| Permission dialog dismissed without a grant | Refresh actual OS status before changing capability state. |
| Transport closes with an unresolved action | Report uncertain completion. Do not replay the action automatically. |
| Account changes while a shortcut is being edited | Discard results for the prior account and re-evaluate conflicts. |

Run these tests against each independent implementation.

## Methods and limitations

### Runtime experiments still needed

Use a disposable user profile and local editor. Record only process names, build identities, transition timestamps and visible status. Do not log screen contents, microphone input, message bodies or authentication data.

| Trial | Observe | What would falsify the working model |
|---|---|---|
| Fresh login, shortcut enabled, host closed | Presence of helper and order of app launches | Only the host handles activation and the helper remains absent across repetitions |
| Open twice within a second | Process identity and window count | Repeated activation consistently creates separate active sessions |
| Deny microphone, allow screen | Typed guide request and mic status | Guide mode cannot start with typed input alone |
| Close panel, Stop, then Quit | Listening indicator, task state and process lifetime separately | All three controls produce identical state transitions |
| Change display during guidance | Active monitor, marker placement, stale hint removal | Markers persist in old coordinates after the display is removed |
| Disconnect and reconnect | Visible error, retry, task status and stale input | An action queued before disconnect executes on a changed target |

These trials have not been run. A build, OS version, account eligibility, consent state and repeat count must accompany any future result.

### Decoder scope

`relationships.py` independently resolves field descriptors in the Mach-O text segment and requires the member names to match the earlier field inventory (`fields.json`). It accepts a single direct relative symbolic reference with no additional type expression. It rejects unresolved or duplicate matches and compares both architectures. Four descriptors under anonymous scopes retain the short names from the initial inventory. Optional, generic, indirect, external and composite types are outside the edge filter. Missing edges are inconclusive. The implementation follows the [Swift field-record definitions](https://github.com/swiftlang/swift/blob/main/include/swift/RemoteInspection/Records.h) and [symbolic-reference documentation](https://github.com/swiftlang/swift/blob/main/docs/ABI/Mangling.rst).

Obtain a feature-bearing Windows release and record its package identity, signer, helper inventory and dependency versions. On each supported OS, use a test account and synthetic desktop to measure launch, process lifetimes, permission denial, display changes, local takeover and shutdown. Correlate timestamps without recording user content. Repeat for cold and warm starts. Only vendor source, build records and backend documentation can settle exact private build inputs, model serving configuration, training, safety thresholds and retention implementation.

### Investigation record

The original study used REA for seven archive inventories, executable identities and a bounded desktop scan. A Python parser inspected packed ASAR member bytes. Mach-O load commands, embedded property lists and Swift relative field references supplied the native evidence. Comparisons of 22 package and build observations, three Intel observations and six field-graph checks passed on the collection host. The 31 checks assess consistency of the sampled inputs.

The following commands and script names are the audit trail for the separate original research archive. The findings in this document can be read independently of those materials.

### Inputs

* [Mac ARM64 release ZIP](https://persistent.oaistatic.com/codex-app-prod/ChatGPT-darwin-arm64-26.1215.41732.zip), 746238987 bytes. Expected SHA-256 from the [Homebrew Cask manifest](https://github.com/Homebrew/homebrew-cask/blob/HEAD/Casks/c/chatgpt.rb) at collection time was a2afcb283cd841ed70979664b9de7d114f62f70d920076f7cd447fbfcc12b6a8. The manifest changes with releases.
* [Windows deployment instructions](https://learn.chatgpt.com/docs/enterprise/windows-deployment) link a [rolling x64 MSIX](https://persistent.oaistatic.com/codex-app-prod/ChatGPT-x64.msix). The observed length was 781693486 bytes. Only the final 2500000 bytes and bytes 228535598 through 237765000 were retrieved, covering the package directory, manifest and main ASAR. ZIP reads checked member CRCs. This is partial coverage. No whole-package signature validation or Windows execution was performed. Compare manifest and ASAR hashes (`windows.json`) before assuming a later download reproduces this sample.
* The installed Linux package was identified with dpkg-query and /usr/lib/chatgpt/resources/linux-package-metadata.json. The ASAR scanner reads packed members, excludes linked or unpacked files, and looks for the literal name in bytes and paths. It does not cover every native dependency, dynamic download or server feature flag.

### REA contribution

REA inspect_artifact processed the Linux app and webview archives plus the Mac and Windows main ASARs. `rea.json` preserves the subject digests, parent evidence IDs and inventory summaries. A complete container inventory does not imply complete semantic coverage. Temporary host filenames identify extracted members.

REA open_binary identified both native files as ARM64 Mach-O executables. Its binary_overview request reported provider_unavailable. The local doctor check was unhealthy and no configured analysis provider could complete that operation. Targets were closed. No disassembly, decompiler output, runtime call graph or backend access is claimed. The Mach-O parsing, Swift reflection decoding and JavaScript hit classification are independent follow-up work.

| REA target | SHA-256 |
|---|---|
| Skydive | c879ad275dd42ac5b51829d4ad0408dcc3ef4e06bcd6af3d55c6af9bab18f4aa |
| SkydiveHelper | 28d8ccc60cce5e0379282b975f61a8dc36a2732818fafc932e2887d38732d657 |

### Reproduce with matching packages

Use Python 3.11+ on a Linux machine with the matching installed app. Run from the report directory. The verifier accepts a Mac ZIP and a Windows MSIX. It compares local artifacts with the frozen evidence and prints which checks pass. It never writes into the installed app.

```sh
python3 verify.py /path/to/ChatGPT.zip /path/to/ChatGPT-x64.msix
```

For individual reports, mac_inventory.py accepts the full ZIP, windows_inventory.py accepts the MSIX, and native.py and fields.py accept extracted thin ARM64 executable paths. hosts.py expects the two extracted host files to be named mac-host.asar and win-host.asar. It reads the Linux package automatically. The Mac ASAR is ChatGPT.app/Contents/Resources/app.asar and the Windows member is app/resources/app.asar.

No downloaded application binaries are included in the workspace deliverable. Keep research observations separate from source code in any public implementation. Re-run the inventory for new releases before carrying forward version-specific findings.

### Verification result

All 14 original comparisons passed on the collection host. The full Mac ZIP matched the published digest. The 42 non-directory Skydive bundle members, both native inventories and both reflection maps reproduced from that full ZIP. Windows verification used the partial MSIX described above. The four independently calculated ASAR hashes agreed with REA. These checks establish artifact consistency.

### Additional release comparison

The [Windows ARM64 MSIX](https://persistent.oaistatic.com/codex-app-prod/ChatGPT-arm64.msix) had length 805548305 bytes. Its final 2500000 bytes and inclusive range 215605658–224835000 provided the directory, AppxManifest.xml and app/resources/app.asar. As with x64, a sparse local file preserved original ZIP offsets. The Windows checks cover only these selected members. See ARM64 metadata (`windows-arm64.json`) and REA digest (`win-arm-host.asar-rea.json`).

The [Linux amd64 package](https://persistent.oaistatic.com/codex-app-prod/linux/deb/pool/main/c/chatgpt/chatgpt_26.1215.41732_amd64.deb) is pinned by the SHA-256 listed in the [publisher's package index](https://persistent.oaistatic.com/codex-app-prod/linux/deb/dists/stable/main/binary-amd64/Packages.gz) and local APT metadata. The additional verifier uses dpkg-deb to stream the data archive. It does not install the package or run its scripts. It checks path names and case-insensitive ASCII occurrences across raw regular-file data. Compressed, encoded, UTF-16 and dynamically composed strings can escape this search.

REA inspect_desktop_application examined 70 directory entries in a scratch copy of the Mac bundle and sampled 152 header bytes across the two executables. It inferred a native runtime. ZIP symlink payloads were materialized as plain files for inspection. The desktop scan (`rea-desktop.json`) retains only probed file records and scan-level observations. REA inspect_macho requires macOS utilities and returned capability_unavailable on Linux. The independent bundle parser (`bundle_build.py`) reads the host plist, helper LaunchAgent, framework privacy manifest and code directory metadata directly from the verified ZIP. It does not authenticate signatures or infer live grants.

The additional comparison needs both matching Windows MSIXs, the Mac ZIP, the pinned Linux package, the original installed Linux sample and dpkg-deb. The original verifier remains available separately.

```sh
python3 verify_extended.py /path/to/ChatGPT.zip /path/to/ChatGPT-x64.msix /path/to/ChatGPT-arm64.msix /path/to/chatgpt_26.1215.41732_amd64.deb
```

Launcher anchors (`launcher.json`) are zero-based byte offsets in the Mac host JS member. They support locating the relevant code. They do not independently test the controller. Build comparison (`host-build.json`) counts distinct matching SHA-256 values for JavaScript members under .vite/build across host ASARs. Matching digests identify identical member bytes. A different digest can reflect a trivial bundling change.


The expanded run passed 22 checks, including the original 14. The Linux deb matched the publisher digest. REA inspect_artifact independently inventoried the ARM64 Windows host (`win-arm-host.asar-rea.json`), Linux main process (`linux-main.asar-rea.json`) and Linux webview (`linux-view.asar-rea.json`). The desktop scan and semantic interpretations are separate from the 22 consistency checks.

### Intel Mac comparison

The [Intel Mac ZIP](https://persistent.oaistatic.com/codex-app-prod/ChatGPT-darwin-x64-26.1215.41732.zip) had length 763561401 bytes. The last 1500000 bytes and inclusive range 548620000–573458000 covered the directory, outer Info.plist and nested Skydive package. The 42 nested non-directory member reads passed ZIP CRC checks. The whole Intel distribution was not downloaded or authenticated. REA open_binary identified the two executable architectures and digests. The Swift field comparison covers only the parser's selected records. Run the three additional checks with the matching Intel ZIP.

```sh
python3 intel_mac.py /path/to/ChatGPT-darwin-x64-26.1215.41732.zip
```

### State and relationship analysis

The state map (`STATE.md`) and relationship data (`relationships.json`) extend the Swift inventory. Run the relationship verifier after checking the original samples. It compares the two Mac outputs, checks the frozen inventory, checks classified labels and edge membership against the earlier field data, and distinguishes duplicate observations across executables from unique triples.

```sh
python3 verify_relationships.py /path/to/ChatGPT.zip /path/to/ChatGPT-darwin-x64-26.1215.41732.zip
```

The study ran on Linux and lacked native Mac and Windows runtimes. A second check of the [official Windows distribution](https://learn.chatgpt.com/docs/enterprise/windows-deployment) returned the same object identifiers and lengths as the first reads. The x64 ETag was 0x8DF5C9912716DB4 and the ARM64 ETag was 0x8DF5C991B0BE46B. ETags identify the sampled server objects and are not independently verified content digests. A local installation-path check found no readable Skydive package. This does not establish absence on other machines or release channels.

## Artifact register

### Main archives and executable identities

| Artifact | SHA-256 |
|---|---|
| app.asar | `24cee67e9dd50d988ffcacc125235b5468b38d332c50301232ecd493ef4759bb` |
| webview.asar | `27f2d7331f8e1b4a3200ed62f692352cfc4199660fce2bc9f6e348a41d55a33a` |
| mac-host.asar | `4bf37fe5e77b7f148b5a85407899218d0243aa1be5eee77275bd40dce2df836f` |
| win-host.asar | `636b51878dab139640cfa0ec43fec228f7db9db53ced572a3db8e188374afee0` |
| Windows ARM64 app.asar | `b42fd7c979e420c211377eeabba1ec1a1047423cbc5c2a0e955d6e0b2e2439d8` |
| linux-main.asar | `af95efd6dc50abdb2cf284793127733388e6ebc701081539f0faeb5505b0d533` |
| linux-view.asar | `02cf699dd39059a61d8abeee1baefc7dfd691222edd4ecc83ebcb33189404679` |
| ARM64 Skydive | `c879ad275dd42ac5b51829d4ad0408dcc3ef4e06bcd6af3d55c6af9bab18f4aa` |
| ARM64 SkydiveHelper | `28d8ccc60cce5e0379282b975f61a8dc36a2732818fafc932e2887d38732d657` |
| x86_64 Skydive | `001fd35ab63c0ad2abdf0aabaa289f069ee90c8e9995667693c385c2fd2ed381` |
| x86_64 SkydiveHelper | `2d132bd428afee97078ee271a5c280c00496dc2ae3842688d6c9307c8aec1036` |

### Mac host code locations

Member `.vite/build/early-bootstrap-134-ff7c3f7718821ee0.js` has digest `c38534d67bcb5f6c483285192c87cbb2be56bd00988ca95f208ec5b49bda14dc`. Offsets are zero-based byte positions.

| Observation | Offset |
|---|---:|
| managed start | 3529222 |
| helper support | 3529313 |
| account invalidation | 3530694 |
| launcher wait | 3530773 |
| confirmed shortcut conflict | 3531204 |
| agent update ack | 3531450 |
| observe launcher | 3531741 |
| background wait | 3532020 |
| windows reveal | 3517529 |
| mac reopen | 3532720 |
| reopen backoff | 3532760 |
| child stop | 3532978 |
| grace fallback | 3533331 |
| settings decode failure | 3963417 |
| windows binary | 3534006 |
| bundle check | 3966807 |
| onboarding | 3966229 |
| platform update prompt | 4304126 |

### ARM64 bundle members

Paths are relative to the Skydive bundle.

| Member | Bytes | SHA-256 |
|---|---:|---|
| `Contents/_CodeSignature/CodeResources` | 11579 | `99829b2ad06c3e3f5d689cb18dcc9e2cb1aea8790870ebd347359e01794a6c93` |
| `Contents/MacOS/Skydive` | 17952880 | `c879ad275dd42ac5b51829d4ad0408dcc3ef4e06bcd6af3d55c6af9bab18f4aa` |
| `Contents/Resources/Package_SkyPermissions.bundle/Contents/_CodeSignature/CodeResources` | 2442 | `a1a162578e8564908033ad260a7fb43e5be59fdb916cd47b82b5ebf676620e90` |
| `Contents/Resources/Package_SkyPermissions.bundle/Contents/Resources/Assets.car` | 59112 | `3d0c09c70322428683cfe39fbc327dff5f4c5db48279260a51eedf8288b67b4e` |
| `Contents/Resources/Package_SkyPermissions.bundle/Contents/Info.plist` | 1141 | `d73b5548fa5d22fdca25b72f530a9cd9adcf66d8862315408a5a3d16a18b667d` |
| `Contents/Resources/SkydiveAppIcon.icns` | 77073 | `8d2df51bd86d98446d6c395277a850c4a12d6a846c70604499add24a206fd704` |
| `Contents/Resources/LICENSES/Inkwash.txt` | 1065 | `047205a4343e5802f08f4e315903003a898ac9c97b8f5776e495b8c55498bddd` |
| `Contents/Resources/DockPetalMask.png` | 239709 | `2b9730945e6da11990d861bcc5cb5346221caa627dc4eb30c7bf548bd0e77255` |
| `Contents/Resources/DockArtwork-26-1.plist` | 405248 | `78cf4e3b98544c2d9f40e057350b1edc9fa53a7f948c429784b6d3f5c492d10e` |
| `Contents/Resources/Assets.car` | 2804216 | `cb9eddbb67b57859598284b4483e412d3e4d52693e5619078eef45d9cea39169` |
| `Contents/Resources/DockArtwork-27-1.plist` | 242201 | `e31fbb4fb396bf5610ad930cfeacf0e4fc533c8ae2beb829697490c0a8c98ff0` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/_CodeSignature/CodeResources` | 5400 | `306f4f945441343889a2592373562a3cca7044fdb5662e72c135d91f84cc2923` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/VoiceSounds/end.caf` | 7870 | `62e36b408896d54248419e74786395e3f4d78ad11dd33d09e240fa3de23adb06` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/VoiceSounds/PROVENANCE.md` | 824 | `dd8c62c9a470539e4f4b00f38c01f13061f9da9d686687ff45dcd3d49dd1625d` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/VoiceSounds/start.caf` | 7803 | `ee4a6e4e0e743925dc4dc88a4ac531d4207c08d0b62c1c2fe6d6e8a9b3bd9589` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/LauncherCursor.png` | 2632 | `401473b0a672339750c96f770410014c485737cc0f8c18765127ec0da1906e89` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/OnboardingChatGPT.png` | 14582 | `493644d754917335886d4e4737f6be9d4ee50d1f7deab540aa79e10a9d4fb108` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/CUACursor.tiff` | 3584 | `9687112372bce2540215eff68bac87672fed7ce4db10852613ee8db856a74fda` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/DeadAir.m4a` | 236924 | `e48ea33cf928b853430a21c3159dd28595e0e9475abd528e875750e24e7917d3` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/Assets.car` | 42152 | `ab254e2fd2cdafaac295aebf399ec59499eda10b9cf287ba144065debf87913b` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/SkydiveWelcome.mov` | 3171758 | `2a0e17d29052ac1fa30fdbb54b1d65935183eabfa17e8cbe170a11a1ea9a56c1` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/Shaders/BlossomSurface.metal` | 15534 | `f157e8385177708f91924830372f2edee2673769ffa7023ca57f1bbb9a1c1194` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/Shaders/DockMotionBlur.metal` | 1407 | `2fc3d798ca5e9706edfd599f1105f2dee15b42257360aeba3f8cb593624cc917` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/SkydiveMark.svg` | 1441 | `7c87fb3a60b5c5417cbe0adde1b6bebbdd79abe555e3bbaaf97c140e955bbc2f` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Resources/OnboardingKeyboard@2x.png` | 310248 | `70f802121f983b08bc2f9c389057f7182cd27eac0eb722bdec4d60a752a57f0e` |
| `Contents/Resources/Skydive_Skydive.bundle/Contents/Info.plist` | 1124 | `8f33eb4d977d22c26339569beb07376fa400d0253d4164a88a50b24256132bd2` |
| `Contents/Resources/SubmittedInk.metallib` | 12624 | `136b19395210881a957bc61c49cde8e6477461555df04e82ef0ddfac1b921185` |
| `Contents/Resources/DockArtwork-26-2.plist` | 1183256 | `3420a35ba8453b86b04d3a81bc1a5e926fe0935a10774d963b42c2c95bc04452` |
| `Contents/Resources/DockArtwork-27-2.plist` | 579671 | `de1424ff61904dc59139768112d6b174ad92bbaf6211433497612ebfbb257c5d` |
| `Contents/Library/LaunchAgents/SkydiveHelper.plist` | 564 | `78a10fd434e975d4419feaf3f27804429728561055614854118f1c98334ab650` |
| `Contents/SharedSupport/SkydiveHelper.app/Contents/_CodeSignature/CodeResources` | 2200 | `6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b` |
| `Contents/SharedSupport/SkydiveHelper.app/Contents/MacOS/SkydiveHelper` | 253104 | `28d8ccc60cce5e0379282b975f61a8dc36a2732818fafc932e2887d38732d657` |
| `Contents/SharedSupport/SkydiveHelper.app/Contents/Info.plist` | 526 | `c592e1a7b9730ae259a853b35ef1a37312a4274193184af646a73b4ab7100fe6` |
| `Contents/embedded.provisionprofile` | 12464 | `4f4b394f15303485001912241831a7a54b797d6c530feb0bbb1452d9167d9aeb` |
| `Contents/Frameworks/LiveKitWebRTC.framework/LiveKitWebRTC` | 30 | `4d8d7bd433f92e5633cb9b4ccb22e46341785dbed62b832a2d6dcb1412d020d5` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Resources` | 26 | `59991b51b8ee15b59f07ec45942957a4ce90494257766964f5df60b7c7998e42` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Versions/A/_CodeSignature/CodeResources` | 2690 | `d50676b33826ab5ae38cfe170282a21da0c443971b50ea831cb1210100a4b6f2` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Versions/A/LiveKitWebRTC` | 12366912 | `4f0caa4f5359410c41691da41f55d236224c03a4342089c6e6d9de7210ffc088` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Versions/A/Resources/PrivacyInfo.xcprivacy` | 845 | `eb9337f2dee5992f74ae2b10f78f526d3eec1da8cfde029131081c0b18579614` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Versions/A/Resources/Info.plist` | 1039 | `14d0350e43658a538d6123b1140a848dd6738b9692a8e37e57b66f6518698cb1` |
| `Contents/Frameworks/LiveKitWebRTC.framework/Versions/Current` | 1 | `559aead08264d5795d3909718cdd05abd49572e84fe55590eef31a88a08fdffd` |
| `Contents/Info.plist` | 1366 | `e8533953aec57ed50a074fecab2f37ff7eee0a970cea5a187ae5ca8233eacb51` |

### Native linkage

**Skydive ARM64** · UUID bytes `e019dd7315a334e9a16de2254ce0b79a` · flags `0x210085`

- `/System/Library/Frameworks/Carbon.framework/Versions/A/Carbon`
- `/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore`
- `@rpath/LiveKitWebRTC.framework/LiveKitWebRTC`
- `/usr/lib/libc++.1.dylib`
- `/usr/lib/libbsm.0.dylib`
- `/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation`
- `/usr/lib/libobjc.A.dylib`
- `/usr/lib/libSystem.B.dylib`
- `/System/Library/Frameworks/AVFAudio.framework/Versions/A/AVFAudio`
- `/System/Library/Frameworks/AVFoundation.framework/Versions/A/AVFoundation`
- `/System/Library/Frameworks/Accelerate.framework/Versions/A/Accelerate`
- `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit`
- `/System/Library/Frameworks/ApplicationServices.framework/Versions/A/ApplicationServices`
- `/System/Library/Frameworks/AudioToolbox.framework/Versions/A/AudioToolbox`
- `/System/Library/Frameworks/ColorSync.framework/Versions/A/ColorSync`
- `/System/Library/Frameworks/Combine.framework/Versions/A/Combine`
- `/System/Library/Frameworks/Contacts.framework/Versions/A/Contacts`
- `/System/Library/Frameworks/CoreAudio.framework/Versions/A/CoreAudio`
- `/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation`
- `/System/Library/Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics`
- `/System/Library/Frameworks/CoreImage.framework/Versions/A/CoreImage`
- `/System/Library/Frameworks/CoreMedia.framework/Versions/A/CoreMedia`
- `/System/Library/Frameworks/CoreServices.framework/Versions/A/CoreServices`
- `/System/Library/Frameworks/CoreText.framework/Versions/A/CoreText`
- `/System/Library/Frameworks/CoreVideo.framework/Versions/A/CoreVideo`
- `/System/Library/Frameworks/CryptoKit.framework/Versions/A/CryptoKit`
- `/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit`
- `/System/Library/Frameworks/IOSurface.framework/Versions/A/IOSurface`
- `/System/Library/Frameworks/ImageIO.framework/Versions/A/ImageIO`
- `/System/Library/Frameworks/Intents.framework/Versions/A/Intents`
- `/System/Library/Frameworks/LightweightCodeRequirements.framework/Versions/A/LightweightCodeRequirements`
- `/System/Library/Frameworks/LocalAuthentication.framework/Versions/A/LocalAuthentication`
- `/System/Library/Frameworks/Metal.framework/Versions/A/Metal`
- `/System/Library/Frameworks/MetalKit.framework/Versions/A/MetalKit`
- `/System/Library/Frameworks/MetalPerformanceShaders.framework/Versions/A/MetalPerformanceShaders`
- `/System/Library/Frameworks/Network.framework/Versions/A/Network`
- `/System/Library/Frameworks/OSLog.framework/Versions/A/OSLog`
- `/System/Library/Frameworks/ScreenCaptureKit.framework/Versions/A/ScreenCaptureKit`
- `/System/Library/Frameworks/ScriptingBridge.framework/Versions/A/ScriptingBridge`
- `/System/Library/Frameworks/Security.framework/Versions/A/Security`
- `/System/Library/Frameworks/ServiceManagement.framework/Versions/A/ServiceManagement`
- `/System/Library/Frameworks/SwiftUI.framework/Versions/A/SwiftUI`
- `/System/Library/Frameworks/VideoToolbox.framework/Versions/A/VideoToolbox`
- `/System/Library/Frameworks/WebKit.framework/Versions/A/WebKit`
- `/usr/lib/libcompression.dylib`
- `/usr/lib/libz.1.dylib`
- `/usr/lib/swift/libswiftAVFoundation.dylib`
- `/usr/lib/swift/libswiftAccelerate.dylib`
- `/usr/lib/swift/libswiftCompression.dylib`
- `/usr/lib/swift/libswiftCore.dylib`
- `/usr/lib/swift/libswiftCoreAudio.dylib`
- `/usr/lib/swift/libswiftCoreFoundation.dylib`
- `/usr/lib/swift/libswiftCoreImage.dylib`
- `/usr/lib/swift/libswiftCoreLocation.dylib`
- `/usr/lib/swift/libswiftCoreMIDI.dylib`
- `/usr/lib/swift/libswiftCoreMedia.dylib`
- `/usr/lib/swift/libswiftDarwin.dylib`
- `/usr/lib/swift/libswiftDispatch.dylib`
- `/usr/lib/swift/libswiftIOKit.dylib`
- `/usr/lib/swift/libswiftIntents.dylib`
- `/usr/lib/swift/libswiftMetal.dylib`
- `/usr/lib/swift/libswiftMetalKit.dylib`
- `/usr/lib/swift/libswiftModelIO.dylib`
- `/usr/lib/swift/libswiftOSLog.dylib`
- `/usr/lib/swift/libswiftObjectiveC.dylib`
- `/usr/lib/swift/libswiftObservation.dylib`
- `/usr/lib/swift/libswiftQuartzCore.dylib`
- `/usr/lib/swift/libswiftSpatial.dylib`
- `/usr/lib/swift/libswiftSynchronization.dylib`
- `/usr/lib/swift/libswiftSystem.dylib`
- `/usr/lib/swift/libswiftUniformTypeIdentifiers.dylib`
- `/usr/lib/swift/libswiftVideoToolbox.dylib`
- `/usr/lib/swift/libswiftXPC.dylib`
- `/usr/lib/swift/libswift_Builtin_float.dylib`
- `/usr/lib/swift/libswift_Concurrency.dylib`
- `/usr/lib/swift/libswift_DarwinFoundation1.dylib`
- `/usr/lib/swift/libswift_DarwinFoundation3.dylib`
- `/usr/lib/swift/libswift_StringProcessing.dylib`
- `/usr/lib/swift/libswiftos.dylib`
- `/usr/lib/swift/libswiftsimd.dylib`

**SkydiveHelper ARM64** · UUID bytes `a6953819b25a3da19ab145d3785ff613` · flags `0x200085`

- `/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation`
- `/usr/lib/libobjc.A.dylib`
- `/usr/lib/libSystem.B.dylib`
- `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit`
- `/System/Library/Frameworks/Carbon.framework/Versions/A/Carbon`
- `/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation`
- `/System/Library/Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics`
- `/System/Library/Frameworks/Security.framework/Versions/A/Security`
- `/usr/lib/swift/libswiftCore.dylib`
- `/usr/lib/swift/libswiftCoreFoundation.dylib`
- `/usr/lib/swift/libswiftCoreImage.dylib`
- `/usr/lib/swift/libswiftDispatch.dylib`
- `/usr/lib/swift/libswiftIOKit.dylib`
- `/usr/lib/swift/libswiftMetal.dylib`
- `/usr/lib/swift/libswiftOSLog.dylib`
- `/usr/lib/swift/libswiftObjectiveC.dylib`
- `/usr/lib/swift/libswiftQuartzCore.dylib`
- `/usr/lib/swift/libswiftSpatial.dylib`
- `/usr/lib/swift/libswiftUniformTypeIdentifiers.dylib`
- `/usr/lib/swift/libswiftXPC.dylib`
- `/usr/lib/swift/libswift_Builtin_float.dylib`
- `/usr/lib/swift/libswift_Concurrency.dylib`
- `/usr/lib/swift/libswift_DarwinFoundation3.dylib`
- `/usr/lib/swift/libswiftos.dylib`
- `/usr/lib/swift/libswiftsimd.dylib`

### Host dependency selectors

**catalog** — `@effect/platform-node`, `@opentelemetry/api`, `@opentelemetry/core`, `@opentelemetry/otlp-transformer`, `@opentelemetry/resources`, `@opentelemetry/sdk-trace-base`, `@parcel/watcher`, `@sentry/core`, `@sentry/electron`, `@sentry/node`, `@tanstack/query-core`, `@worklouder/device-kit-oai`, `@worklouder/wl-device-kit`, `better-sqlite3`, `bufferutil`, `capnweb`, `effect`, `electron-context-menu`, `electron-dl`, `extract-zip`, `js-yaml`, `lodash`, `mime-types`, `node-pty`, `objc-js`, `openai`, `sax`, `shlex`, `smol-toml`, `ssf`, `ssh-config`, `tar`, `tldts`, `tslib`, `unpdf`, `utf-8-validate`, `vscode-jsonrpc`, `vscode-languageserver-protocol`, `vscode-uri`, `ws`, `yaml`, `yauzl`, `yjs`, `zod`

**workspace** — `@oai/analytics`, `@oai/cua-repl`, `app-server-manager`, `app-server-types`, `browser-api`, `browser-backend-common`, `browser-common`, `commands`, `external-agent-migration`, `git-worker`, `protocol`, `shared-node`

**file** — `@oai/asb-rpc-client`, `@oai/record-api-service-client`, `@oai/sa-server-client`

## Swift index

Each entry gives the descriptor kind, qualified type and member or case names. An arrow after a member identifies a direct resolved type. These names describe the sample, with no live values. Use this appendix for evidence lookup. Derive independent types for implementation. The same 649 records were recovered in both builds. The first 640 entries belong to the main app and the last nine to the helper. Four short names come from anonymous Swift scopes.

### Skydive · Anonymous scopes

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveFrameSubmissionFence` | class | generation |
| `SkydiveScene` | struct | _openWindow, _model |
| `SkydiveSceneModel` | class | desktop, feedback, openSettings |
| `SkydiveV1LogSchema` | multi-payload enum | object, array → SkydiveV1LogSchema, oneOf, scalar |

### Skydive · DesktopControl

| Type | Kind | Members and direct references |
|---|---|---|
| `DesktopControl.ClickPacing` | class | present, review, monitor |
| `DesktopControl.ClickPacing.Phase` | enum | reviewing, elapsed, continued |
| `DesktopControl.CommandSetupError` | struct | errorDescription |
| `DesktopControl.CursorSpeed` | enum | deliberate, balanced, fast |
| `DesktopControl.DesktopAction` | enum | move, pointerAngle, scroll, click, confirm, drag, press, hold, symbolicHotKey, text, ink, task, legacyTask, sleep, wait, cancelConfirmation, release, clearAnnotations, legacyStop |
| `DesktopControl.DesktopActionKind` | enum | move, scroll, click, drag, key, text, drawing |
| `DesktopControl.DesktopCanvasWindows` | class | canvases |
| `DesktopControl.DesktopCanvasWindows.Canvas` | ObjC class | id, window, isOpen, owner, drawing |
| `DesktopControl.DesktopCommandSyntax` | enum | original, amended |
| `DesktopControl.DesktopControlError` | struct | errorDescription |
| `DesktopControl.DesktopDrawing` | struct | kind → DesktopControl.DesktopDrawing.Kind, points, color, fillColor, strokeColor, width, radius, startAngle, sweep, id, text, fontSize, fontName, textStyle, emphasized, pictureSize |
| `DesktopControl.DesktopDrawing.Kind` | enum | box, fill, rect, line, circle, arc, polyline, label, platter |
| `DesktopControl.DesktopDrawingNode` | ObjC class | mark → DesktopControl.DesktopDrawing, area, initialized, shape, glass, label, isRetiring, interactionOffset, lastScale |
| `DesktopControl.DesktopDrawingOverlay` | ObjC class | target → DesktopControl.DesktopDrawingOverlay.Target, rasterSpeed, smoothing, drawing, panel, ink, remoteInk, tracking, hiddenButton, earlierHide, enabledInkTools, annotationsVisible, onAnnotationsChanged |
| `DesktopControl.DesktopDrawingOverlay.Target` | multi-payload enum | display, window |
| `DesktopControl.DesktopInput` | class | settings → DesktopControl.DesktopInput.Settings, displayBounds, didLeaveDisplay, heldDisplayCrossing, dragPeekSource, targetScreen, target → DesktopControl.DesktopInput.Target, state → DesktopControl.DesktopInput.State, location, lastClick, executor, textInput, relativeMouseMethod, ioHIDMouse, postedEvents, symbolicHotKeysEnabled, performTask, drawingOverlay, inkOverlay, pointerPassthrough, pointerPresentation, pacing, recentCommands, issuedCommands, isCancelled, releasing, didStop |
| `DesktopControl.DesktopInput.Activity` | multi-payload enum | move, character, click, scroll, keyPress |
| `DesktopControl.DesktopInput.Click` | struct | button, location, flags, time, count |
| `DesktopControl.DesktopInput.CommandFormat` | enum | literalText, reply, appAction |
| `DesktopControl.DesktopInput.CompletedCommand` | struct | id, startedAt, monotonicMicroseconds, usageKind |
| `DesktopControl.DesktopInput.HeldButton` | struct | button, clickCount, clickLocation, hasDragged |
| `DesktopControl.DesktopInput.HeldInputRelease` | enum | mouseButtons, all |
| `DesktopControl.DesktopInput.HeldKey` | struct | code, name |
| `DesktopControl.DesktopInput.InputGuard` | struct | capturedAt, accepts, allowsModifierReset, releaseForConflict, beginAction, endAction, requireFreshPicture, isUninterrupted |
| `DesktopControl.DesktopInput.InputScope` | enum | pointer, mouseButton, keyboard, drawing, passive |
| `DesktopControl.DesktopInput.ReleaseError` | struct | detail |
| `DesktopControl.DesktopInput.ReplyProgress` | class | normalInkWidth, previewedInkPoints, sleepCredit, typingStarted, typingInWord, locatedPointer, refused, committedDisplaySwitch, dismissedAnnotation, steeringRevision, isCurrentSubmission, inputGuard → DesktopControl.DesktopInput.InputGuard, displayGeneration |
| `DesktopControl.DesktopInput.Settings` | struct | cursorSpeed → DesktopControl.CursorSpeed, pressMilliseconds, textEventMilliseconds, keepMouseBelowMenuBar, avoidDock, collapseSleep, commandSyntax → DesktopControl.DesktopCommandSyntax |
| `DesktopControl.DesktopInput.State` | class | held, keys, buttons, source, deliveringEvent, deliveryWaiters |
| `DesktopControl.DesktopInput.Target` | class | recordActivity, includesSkydiveUI, checkDisplay, retired |
| `DesktopControl.DesktopInput.TaskHandler` | multi-payload enum | legacy, v2 |
| `DesktopControl.DesktopText.Key` | struct | code, modifiers, text |
| `DesktopControl.DesktopText.Layout` | struct | plain, command |
| `DesktopControl.DrawingRemovalContent.Content` | struct | _state, image |
| `DesktopControl.GlassCloseButton` | ObjC class | onPressEvent, cancelledPressTask, trackingPress |
| `DesktopControl.GlassCloseButton.PressEvent` | enum | began, releasedOutside, ended, settled |
| `DesktopControl.GlassCloseSurface` | ObjC class | button → DesktopControl.GlassCloseButton, glass, presentation, presentationHost, visibilityRevision |
| `DesktopControl.GlassPlaceholderForeground` | struct | _colorScheme, highlighted |
| `DesktopControl.HistoryCommand` | multi-payload enum | windows, items → DesktopControl.HistoryItemQuery, item |
| `DesktopControl.HistoryItemQuery` | struct | session, window, task, roles, types, limit → DesktopControl.QueryPageSize, cursor, order → DesktopControl.HistoryOrder, lines → DesktopControl.QueryPreviewCount, text |
| `DesktopControl.HistoryItemType` | enum | video, audio, text |
| `DesktopControl.HistoryModality` | enum | audio, image, text |
| `DesktopControl.HistoryOrder` | enum | ascending, descending |
| `DesktopControl.HistoryRole` | enum | user, developer, assistant, harness |
| `DesktopControl.IOHIDMouse` | class | includeHIDManager, postEvent, didPost, connection, remainder, eventNumber, buttonNumbers |
| `DesktopControl.InkBackground` | enum | color, off, system |
| `DesktopControl.InkClosePanel` | ObjC class | targetFrame, surface → DesktopControl.GlassCloseSurface, rearmArea, passthrough |
| `DesktopControl.InkCluster` | struct | rect, drawingTime, keepsWiderGrouping, windowAtAttachment |
| `DesktopControl.InkCommand.Point` | struct | value, relativeX, relativeY |
| `DesktopControl.InkCommand.Stroke` | struct | tool → DesktopControl.InkTool, phase → DesktopControl.InkCommand.Stroke.Phase, text, instant, pictureSize, color, size, speed, points |
| `DesktopControl.InkCommand.Stroke.Phase` | enum | single, hold, lift, move, lower |
| `DesktopControl.InkCursor` | ObjC class | blur, dot, platter, flightEnd, removal |
| `DesktopControl.InkCursorFlight` | struct | position |
| `DesktopControl.InkCursorOrigin` | struct | dot, body, radius, color, platter |
| `DesktopControl.InkLabelQueue` | class | pendingBlocks, pending, recovering, stageDuration |
| `DesktopControl.InkLabelQueue.Block` | class | rows |
| `DesktopControl.InkLayer` | struct | content, rect, time, window, source |
| `DesktopControl.InkMotion` | class | points, incomingTangent, position, samples, sampleIndex, lastFrame, link, callback, continuation, draw, pacing, queuedDistance, queuedDuration, speed, segmentSpeed, speedMultiplier, smoothing, sealed |
| `DesktopControl.InkPacing` | class | motions, lastFrame, deadline, speed, frameSpeed, budget, platter, recoveryFrames, recoveryWake |
| `DesktopControl.InkPlatter` | struct | body, dot, emerging, foreground, background, fontSize, multiline, direction, entrance, dotScale |
| `DesktopControl.InkPlatter.Entrance` | enum | seed, release |
| `DesktopControl.InkPlatterCursor` | ObjC class | animation, platter |
| `DesktopControl.InkPlatterShape` | struct | body, dot, fontSize, multiline, edges |
| `DesktopControl.InkPlayback` | class | view, speedMultiplier, smoothing, tools, previewing, enabledTools, textBackground → DesktopControl.InkBackground, active, failure, onChange |
| `DesktopControl.InkRegion` | class | rect, layers, drawingTime, keepsWiderGrouping, cachedImage, owner, covers, windowAtAttachment |
| `DesktopControl.InkSelectionEdit` | enum | paste, copy, cut |
| `DesktopControl.InkTool` | enum | pen, pen2, pen3, pen4, pen5, pen6, pen7, eraser, selection, bg, text1 |
| `DesktopControl.InkTracking` | class | view, display, changed, poll, windows, windowPolling → DesktopControl.InkTracking.WindowPolling, pointerObservation, hoverWindowFrame, edgeInset, closeRegion, closeRegionFrame, originalCloseFrame, closeLink, shownAt, closePanel, passthrough, onHide |
| `DesktopControl.InkTracking.WindowPolling` | struct | next, fastUntil |
| `DesktopControl.InkWindow` | struct | id, rect, level, windowAbove |
| `DesktopControl.LegacyTaskReference` | multi-payload enum | id, voiceAlias |
| `DesktopControl.LocalCommandExecutor` | class | isLocal, preflight, isSetUp, read, send, sendKeyboard, symbolicShortcut |
| `DesktopControl.PlatterGlassContent` | struct | _model |
| `DesktopControl.PlatterGlassInput` | ObjC class | interaction |
| `DesktopControl.PlatterGlassView` | ObjC class | model, scheduledAppearance, removing, animationsEnabled, drawingFrame |
| `DesktopControl.PlatterTravelTiming` | struct | duration |
| `DesktopControl.PointerHover` | class | tap, monitors, observers, notification, position |
| `DesktopControl.QueryPageSize` | struct | count |
| `DesktopControl.QueryPreviewCount` | struct | count |
| `DesktopControl.RasterInkLabel.SystemColors` | struct | foreground, background |
| `DesktopControl.RasterInkMarker` | class | width, last, nib, straightRight, color, edgeCoverage |
| `DesktopControl.RasterInkPen` | class | width, color, concentration, position, speed, pressure, remaining, distanceTravelled, seed, liftOff |
| `DesktopControl.RasterSelectionHandle` | enum | topLeft, topRight, bottomLeft, bottomRight, top, right, bottom, left |
| `DesktopControl.SessionTimestamp` | struct | nanoseconds, microseconds, instant, date |
| `DesktopControl.SkydiveActions` | class | $defaultActor |
| `DesktopControl.SpokenTaskAlias` | struct | number |
| `DesktopControl.SymbolicHotKey.Shortcut` | struct | keyCode, modifiers |
| `DesktopControl.TaskIdentifier` | struct | number |
| `DesktopControl.TaskListQuery` | struct | state, limit → DesktopControl.QueryPageSize, cursor, after, before, text |
| `DesktopControl.TaskListState` | enum | active, queued, done |
| `DesktopControl.TaskMemoryLimits` | struct | notesPerTask, wordsPerNote, memoryWords |
| `DesktopControl.TaskReference` | multi-payload enum | id → DesktopControl.TaskIdentifier, voiceAlias → DesktopControl.SpokenTaskAlias |
| `DesktopControl.TaskStopPresentation` | enum | success, pause |
| `DesktopControl.TaskSystemVersion` | enum | legacy, v2 |
| `DesktopControl.TaskTimeBoundary` | struct | target → DesktopControl.TaskTimeBoundary.Target, spelling |
| `DesktopControl.TaskTimeBoundary.Target` | enum | date, task → DesktopControl.TaskReference, history |
| `DesktopControl.TimedPointerMove` | struct | origin, target, timestamp, duration |
| `DesktopControl.VFSCommand` | multi-payload enum | list, write, append, read, search, patch |
| `DesktopControl.VFSCommand.Lines` | struct | limit, offset |
| `DesktopControl.VFSCommand.Search` | struct | text, limit, characters |
| `DesktopControl.VFSDirectory` | enum | task → DesktopControl.TaskReference, root |
| `DesktopControl.VFSPatch.Change` | enum | write, delete |
| `DesktopControl.VFSPath` | struct | directory → DesktopControl.VFSDirectory, path |

### Skydive · RemoteDesktop

| Type | Kind | Members and direct references |
|---|---|---|
| `RemoteDesktop.RemoteDesktopError` | struct | errorDescription |
| `RemoteDesktop.RemoteDesktopPairing` | class | tls, sourceDigest |
| `RemoteDesktop.RemoteDesktopPeer` | class | playback, onEvent, connection, terminalError, acceptance, requests, nextID, displayBounds, clockOffset, video |
| `RemoteDesktop.RemoteDesktopPeer.Event` | multi-payload enum | pairing, display, videoBounds, video, audioAvailable, videoStopped, notice, disconnected, accepted |
| `RemoteDesktop.RemoteMediaFragment` | struct | tracks, origin |
| `RemoteDesktop.RemoteMediaFragment.Sample` | struct | buffer, video, isKey |
| `RemoteDesktop.RemoteVideoSettings` | struct | size, fps, codec, quality, allowsAudio, audioEncoding |

### Skydive · SkyPermissions

| Type | Kind | Members and direct references |
|---|---|---|
| `SkyPermissions.DeviceControlGuideDecision` | class | lastCheck, task |
| `SkyPermissions.DeviceControlPreflight.Decision` | enum | denied, undecided, unavailable |
| `SkyPermissions.FullDiskAccessSettings` | class | settings, pane → SkyPermissions.FullDiskAccessSettings.Pane, navigation → SkyPermissions.FullDiskAccessSettings.Navigation, lastCheck, hadSheet, canOpenRow |
| `SkyPermissions.FullDiskAccessSettings.Navigation` | multi-payload enum | opening, opened, combined, direct |
| `SkyPermissions.FullDiskAccessSettings.Pane` | enum | privacy, fullDiskAccess, filesAndFolders, other, unknown |
| `SkyPermissions.LibraryFolderPicker` | ObjC class | directory, applicationName, contentsName, applicationBundleIdentifier, panel, guide, returnToLibrary |
| `SkyPermissions.PermissionGuideBackButton` | struct | action |
| `SkyPermissions.PermissionIcon` | enum | accessibility, screenRecording |
| `SkyPermissions.PermissionRow` | struct | _colorScheme, permission, rowRegistry, title, subtitle, buttonTitle, actionAccessibilityLabel, grantedAccessibilityLabel, isGranted, isInProgress, isInteractionEnabled, isProminent, action, inProgressAction, leadingContent |
| `SkyPermissions.PermissionRowRegistry` | class | entries |
| `SkyPermissions.PermissionRowRegistry.Entry` | class | sourceView, actionView, snapshotProvider |
| `SkyPermissions.PermissionSidebar` | ObjC class | grant, source, onStart, state → SkyPermissions.PermissionSidebar.State, instructions, movement, entrance, capturedStep |
| `SkyPermissions.PermissionSidebar.State` | class | guide, _needsScrolling, _$observationRegistrar |
| `SkyPermissions.PermissionSidebarGuide.Recovery` | enum | chooser, existingEntry |
| `SkyPermissions.PrivacySettingsKind.AccessibilityScope` | enum | application, allApplicationsRequired |
| `SkyPermissions.SettingsGuideObservation` | struct | sheets, recentAppsMenu, hasAuthenticationServiceWindow, foreground → SkyPermissions.SettingsGuideObservation.Foreground |
| `SkyPermissions.SettingsGuideObservation.Foreground` | enum | settings, authentication, other |
| `SkyPermissions.SystemPermissionStatus` | enum | notDetermined, restricted, denied, limited, authorized, unknown |
| `SkyPermissions.SystemSettingsAccessCoordinator` | class | systemSettings, onAccessoryTransitionStart, onAccessoryReverseTransitionCompletion, activePermissionIdentifier, isInvalidated, applicationDisplayName, applicationBundleURL, sidebar, diskSettings, accessoryWindow, transitionController, preventActivation, reenableActivation, requestingSystemSettingsPermission, transitionSession, shouldPresentAccessoryWithoutTransition, shouldActivateSystemSettingsAfterAccessoryPresentation, dragContinuation |
| `SkyPermissions.SystemSettingsAccessCoordinator.RequestError` | enum | requestAlreadyInProgress |
| `SkyPermissions.SystemSettingsAccessoryTransitionCapture` | struct | frameOnScreen, snapshot, cornerRadius |
| `SkyPermissions.SystemSettingsAccessoryTransitionSession` | struct | sourceCapture → SkyPermissions.SystemSettingsAccessoryTransitionCapture, latestDestinationCapture, phase → SkyPermissions.SystemSettingsAccessoryTransitionSession.Phase |
| `SkyPermissions.SystemSettingsAccessoryTransitionSession.Phase` | enum | pendingForward, presented, reversing |
| `SkyPermissions.SystemSettingsAccessoryWindow` | ObjC class | viewController → SkyPermissions.SystemSettingsAccessoryWindow.ViewController, arrowWindow |
| `SkyPermissions.SystemSettingsAccessoryWindow.ViewController` | ObjC class | applicationDisplayName, applicationBundleURL, permission, hostingView, dragDelegate, onBack |
| `SkyPermissions.SystemSettingsAccessoryWindowView` | struct | applicationDisplayName, applicationBundleURL, permission, dragDelegate, onBack |
| `SkyPermissions.SystemSettingsAccessoryWindowView.ApplicationRowView` | struct | appIcon, applicationDisplayName |
| `SkyPermissions.SystemSettingsAccessoryWindowView.DragHintView` | struct | showHintArrow, applicationDisplayName, permission |
| `SkyPermissions.SystemSettingsAccessoryWindowView.DraggableApplicationView` | ObjC class | delegate, appRowView, applicationBundleURL, box |
| `SkyPermissions.SystemSettingsAccessoryWindowView.HostedDraggableApplicationView` | struct | applicationDisplayName, applicationBundleURL, permission, showsHint, dragDelegate |
| `SkyPermissions.SystemSettingsPrivacyPermissionError` | enum | requiresUserDragAndDrop, userCancelled |

### Skydive · Skydive

| Type | Kind | Members and direct references |
|---|---|---|
| `Skydive.AccountDatabase` | class | writer, reader |
| `Skydive.ActivityPlatterModel.Activity.ID` | enum | notice → Skydive.ComposerNotice.ID, task, voice, usage |
| `Skydive.ActivityPlatterModel.Presentation.Row` | struct | id → Skydive.ActivityPlatterModel.Presentation.Row.ID, activity, compact, hasPlatterBelow, coveredBySecondary |
| `Skydive.ActivityPlatterModel.Presentation.Row.ID` | enum | first, second, notice |
| `Skydive.AgentCursorView` | ObjC class | wallpaper, wallpaperURL |
| `Skydive.AgentLink` | ObjC class | install, connection, binding, intent, registeredShortcut, desktop, reconnect |
| `Skydive.AngledCursorView` | ObjC class | cursor, angle |
| `Skydive.AppArchiveRead` | multi-payload enum | history, attachment |
| `Skydive.AppEventQueues` | class | actions, writes, queuedCommands, typing, deferred, saving |
| `Skydive.AppEventQueues.Action` | struct | update, receivedAt, display, steering, observation, stopGate, timingEntry |
| `Skydive.AppEventQueues.Write` | multi-payload enum | memory, assemble, attachment, accepted, rejected, submit |
| `Skydive.AppearanceSettings` | struct | _desktop, _wallpaper |
| `Skydive.AssignedEngine` | struct | engine → Skydive.EngineConfiguration, account, needsAuthentication |
| `Skydive.BlossomCursor` | struct | visit, dismissedAt |
| `Skydive.BlossomCursor.Mode` | enum | voice, text, stopped, legacy |
| `Skydive.BlossomCursor.Visit` | struct | display, point, angle, lastAction, mode → Skydive.BlossomCursor.Mode |
| `Skydive.BlossomCursorIcon` | struct | _reduceTransparency, appearance → Skydive.BlossomCursorIcon.Appearance |
| `Skydive.BlossomCursorIcon.Appearance` | enum | ghost, docked |
| `Skydive.BlossomDrawing` | struct | motion, fallback, content |
| `Skydive.BlossomMaterial` | struct | face, rim, glint, rates |
| `Skydive.BlossomMetalLibrary` | class | _renderer, _$observationRegistrar |
| `Skydive.BlossomMetalRenderer` | class | device, queue, pipeline |
| `Skydive.BlossomMetalRenderer.Mesh` | struct | size, petals, contour, vertices, sectors |
| `Skydive.BlossomMetalRenderer.RenderError` | enum | unavailable, invalidGeometry |
| `Skydive.BlossomMetalSurface` | struct | petals, contour, working, speechLevel, timing |
| `Skydive.BlossomMetalView` | ObjC class | surface, mesh, indices, reduceMotion, speaking, source → Skydive.BlossomMaterial, target → Skydive.BlossomMaterial, transitionStart, transitionDuration, lastTick, swirl, pulse, breath, outstanding |
| `Skydive.BlossomRotation` | struct | origin, start, thinking |
| `Skydive.BlossomRotation.Activity` | enum | disabled, thinking, settling |
| `Skydive.BlossomShape` | struct | radius, petals, contour, inset |
| `Skydive.BlossomTiming.Parameter` | enum | fftWindow, fftHop, speechFrames, meterAttack, meterRelease, speakingThreshold, idleThreshold, fadeIn, fadeOut, noiseFall, noiseRise, noiseRiseDuringSpeech, automaticGain |
| `Skydive.BlossomTiming.Preset` | enum | standard, fasterRelease, fasterReleaseAndFade, custom |
| `Skydive.BlossomWall` | struct | position, velocity, target, contact, entering, moving |
| `Skydive.BorrowedFocusNotifications` | class | borrower, borrow, tap, onFocusTaken |
| `Skydive.CanopyRenderer` | class | queue, pipeline, depth |
| `Skydive.ChatGPTAccountClaims` | struct | accessToken, userID, accountID, email, planType |
| `Skydive.ChatGPTCredentials` | struct | method → Skydive.ChatGPTCredentials.Method, accessToken |
| `Skydive.ChatGPTCredentials.Method` | enum | chatGPT, apiKey |
| `Skydive.ChatGPTLoginError` | multi-payload enum | requestRejected, requestTimedOut, untrustedHelper, appServerExited, invalidResponse |
| `Skydive.ChatGPTLoginSession` | class | process, timeout, inputPipe, reader, lines, isClosed |
| `Skydive.ChatGPTSignIn.CredentialRequest` | enum | refresh, settings, engine, launcher, launcherRefresh |
| `Skydive.ClickPausePill` | struct | duration, action, showsTab, _appeared, _reduceMotion |
| `Skydive.CodexSettingsConnection.Anchor` | struct | x, y, diameter |
| `Skydive.CodexSettingsConnection.Request` | struct | sequence, refresh, handoff, login, miniShortcut, id, value, stop, anchor |
| `Skydive.CodexSettingsConnection.Response` | struct | sequence, sections, error |
| `Skydive.CodexSettingsConnection.Section` | struct | title, controls |
| `Skydive.CommandFeedback.Message` | struct | id, content |
| `Skydive.CompactPracticeButtonStyle` | struct | fill, _isEnabled |
| `Skydive.CompanionHelper` | ObjC class | $__lazy_storage_$_desktop, $__lazy_storage_$_observer, open, loginCheck |
| `Skydive.CompanionHelper.PendingLaunch` | class | desktop, request, check, closed |
| `Skydive.CompanionHost` | struct | bundleURL |
| `Skydive.CompanionHostRequest` | enum | launch, reconnect, update, retire |
| `Skydive.CompanionHostRequest.ReopenAction` | enum | reconnect, open, ignore, update |
| `Skydive.ComposerBackdrop` | struct | radius |
| `Skydive.ComposerButtonTarget` | struct | slot, pressed, toolTip, onClick |
| `Skydive.ComposerButtonTarget.Target` | ObjC class | pressed, onClick, panel, slot |
| `Skydive.ComposerDockAnchor` | struct | dockItem → Skydive.ComposerDockAnchor.Location, artworkOffset, edge → Skydive.ComposerDockAnchor.Edge |
| `Skydive.ComposerDockAnchor.Edge` | enum | bottom, left, right |
| `Skydive.ComposerDockAnchor.Location` | multi-payload enum | tile, screenEdge |
| `Skydive.ComposerDockArtwork` | struct | blossom → Skydive.ComposerDockArtwork.Blossom, tiles → Skydive.ComposerDockArtwork.Tiles |
| `Skydive.ComposerDockArtwork.Blossom` | struct | image, appearance |
| `Skydive.ComposerDockArtwork.Flight` | enum | landing, seated, away |
| `Skydive.ComposerDockArtwork.Tiles` | struct | closed, open, running |
| `Skydive.ComposerDockState` | enum | hidden, idle, running |
| `Skydive.ComposerDockSwipe` | struct | mode, x, y, pivot |
| `Skydive.ComposerFailure` | struct | id, issue, detail, submissionID, unsentText, isDismissed |
| `Skydive.ComposerFlight` | ObjC class | surfaces, presentation, resting, anchor, carrier → Skydive.ComposerFlight.Carrier, changed, finished, link, dockTile, tracking, caughtFrame, heldSizeOffset, clock, dockSpring, anchorTransition, screenFrame, focus, dockPull, annotationFrame |
| `Skydive.ComposerFlight.Carrier` | ObjC class | anchor, blossom |
| `Skydive.ComposerFlightRelease` | struct | time, offset, velocity, tracking, dockClearance, horizontalRoom |
| `Skydive.ComposerFlightReveal` | struct | revealsVoicePill, transform, contentOpacity, focusProgress |
| `Skydive.ComposerFocusHalo` | struct | _colorScheme, radius, progress, recoil → Skydive.PillRecoil |
| `Skydive.ComposerFocusRing` | struct | radius, focus → Skydive.ComposerFocusRing.Focus, recoil → Skydive.PillRecoil, _reduceMotion |
| `Skydive.ComposerFocusRing.Focus` | multi-payload enum | resting, traveling |
| `Skydive.ComposerGlass` | struct | cornerRadius, drop, petals, contour, motion, inset, clear, focus, slot, interactive, sizeChanged, content |
| `Skydive.ComposerGlass.GlassView` | ObjC class | host, sizeChanged, inset, petals, contour, pillLens, slot, interactive |
| `Skydive.ComposerGlassGroup` | ObjC class | field, detached, drop, start, link, showsShadow, previous, previousElapsed, landing, ring, dropOutline → Skydive.PillRecoil |
| `Skydive.ComposerGlassGroup.Geometry` | struct | recoil → Skydive.PillRecoil, contour, blossom, path |
| `Skydive.ComposerGlassOutline` | struct | size, radius, blossomProgress, contour, halfWidth, halfHeight, composerQuadrant |
| `Skydive.ComposerIconButtonStyle` | struct | pointerPressed, compact, _isEnabled, _hovered |
| `Skydive.ComposerIssue.Action` | enum | signIn, allowMicrophone, microphoneSettings, accessibilitySettings, screenSettings, checkScreenRecording, retry, switchModelAndRetry, edit, engineSettings |
| `Skydive.ComposerIssueError` | struct | issue, detail |
| `Skydive.ComposerKeycap` | struct | key, _colorScheme |
| `Skydive.ComposerMenuBar` | class | handler, frames, onChange |
| `Skydive.ComposerNotice.ID` | enum | failure, denial, status |
| `Skydive.ComposerOverview` | class | changed, missionControl, pending |
| `Skydive.ComposerPlacement` | struct | bounds, dragRange, left, center, right |
| `Skydive.ComposerPlacement.Anchor` | enum | left, center, right |
| `Skydive.ComposerPull` | struct | offset → Skydive.FlightSpring, sizeOffset → Skydive.FlightSpring, landing, sizePerPoint, lastTime |
| `Skydive.ComposerReturnTarget` | enum | button, home, dock |
| `Skydive.ComposerSessionAction` | multi-payload enum | submit, reasoning, escape |
| `Skydive.ComposerSidebarHome` | struct | windowID, relativeButton |
| `Skydive.ComposerSidebarHome.Window` | struct | id, frame |
| `Skydive.ComposerState` | struct | surface → Skydive.ComposerState.Surface, text, lineFit, work → Skydive.ComposerState.Work, voiceInput → Skydive.ComposerState.VoiceInput, parameters → Skydive.ComposerState.Parameters, canStop, stopShortcut, stopButtonShortcut, hasSlowConnection, usageNotice |
| `Skydive.ComposerState.Focus` | enum | outside, editor, menu |
| `Skydive.ComposerState.Parameters` | struct | showsReasoningEffort, effort, choices |
| `Skydive.ComposerState.Presentation` | enum | resting, editor |
| `Skydive.ComposerState.RestingInput` | enum | placeholder, stopHint, savedDraft |
| `Skydive.ComposerState.Surface` | struct | presentation → Skydive.ComposerState.Presentation, focus → Skydive.ComposerState.Focus, isTextFieldFocused, collapsedText, glassForm, composerContractionDeadline, keepsVoiceOrb |
| `Skydive.ComposerState.VoiceInput` | struct | enabled, status, problem, isConnecting, isReconnecting, hasStarted |
| `Skydive.ComposerState.Work` | struct | nextTitleReveal, execution → Skydive.ComposerState.Work.Execution, sessionID, notice → Skydive.ComposerState.Work.Notice, denials, currentTaskID, currentTaskTitle, registeringSubmissionID, hasTaskActivity, isReconnecting, submission, guardianCheck |
| `Skydive.ComposerState.Work.Execution` | enum | inactive, paused, executing |
| `Skydive.ComposerState.Work.Notice` | enum | problem → Skydive.ComposerFailure, none, settings, signingIn |
| `Skydive.ComposerSwipe.Axis` | enum | horizontal, downward |
| `Skydive.ComposerSwipe.Source` | enum | scrollable, composer, dock |
| `Skydive.ComposerTravelContent` | struct | travel |
| `Skydive.ConnectionEditor` | struct | title, width, canSave, save, fields, _problem, _dismiss |
| `Skydive.ConnectionList` | struct | name, entries, _selection, canEditSelection, isLocked, add, remove, edit |
| `Skydive.ConnectionList.Entry` | struct | id, title, help |
| `Skydive.ContextItemStore` | class | database → Skydive.AccountDatabase, entryScope, historyRevision, journal, typedOrigins, intakeWindow |
| `Skydive.ContextItemStore.StoreError` | enum | conflictingReplay, invalidPage, corruptHistory |
| `Skydive.CoreSetting` | struct | description → Skydive.CoreSetting.Description, update |
| `Skydive.CoreSetting.Choice` | struct | value, label, caption, isLabelSearchable |
| `Skydive.CoreSetting.Description` | struct | id, label, kind → Skydive.CoreSetting.Kind, value, hint, isHintSearchable, enabled, choices, minimum, maximum, step, isDeleteAction, shortcutLabel |
| `Skydive.CoreSetting.Kind` | enum | toggle, choice, slider, text, action, info |
| `Skydive.CoreSettingsRows` | struct | desktop, section |
| `Skydive.CursorSample` | struct | position, timestamp, kind → Skydive.CursorSample.Kind, duration |
| `Skydive.CursorSample.Kind` | enum | move, down, drag, up |
| `Skydive.DefaultMicrophone` | class | cancel |
| `Skydive.DesktopAudio` | class | queue, microphoneMeter, mic, log, recording, ready, onFailure, composerFocused, resumeTime, stopped, modelAudio, audioSendingChanged, audioCleared, pendingAudioClear, rawAudioStartsAt, audioWindowSeconds, audioEncoding, audioLevels, modelMicrophone, microphoneMuted, microphoneResumedAt, loggedFirstMicrophoneBuffer, submission |
| `Skydive.DesktopModelAudio` | class | fps, output, systemAudio, windowSeconds, levels, nativeMic, compressedSystemAudio, encoding, $__lazy_storage_$_mixer, recording, encoder, origin, packets, pcmBuffers, byteCount, audioFrames, sequence |
| `Skydive.DesktopSession.ComposerOpening` | enum | reveal, launch, toggle, dock, dockSwipe, shortcut |
| `Skydive.DesktopSession.SessionSettings` | struct | cursorSpeed, userPrompt |
| `Skydive.DesktopVideo` | ObjC class | pictures, audio, samples, queue, stream, pendingDisplay, retiringDisplay, holdingDisplaySwitchFrames, modelCursor, localCapture, capturePadding, displayComposition, thumbnailCapture, thumbnailSources, thumbnailSettings, thumbnailBatch, thumbnailCaptureEpoch, thumbnailCaptureInFlight, pendingThumbnails, resumePicture, defaultMicrophoneID, observeDefaultMicrophone, makeMicrophoneStream, defaultMicrophone, microphoneCaptureReady, inputRevision, microphone, sound → Skydive.DesktopAudio, modelMicrophone, microphoneDisableGeneration, fileVideo, remoteMachine, captureFailure, pulse, modelCadence, latest, latestAcceptedAt, latestPixelView, stopTask, captureChange, pictureMode, holdingPicturesForReset, composerFocused, resumeTime, forceNextFrame, encodingTask, preparedTransceiverEncoder, $__lazy_storage_$_transceiverStartup, outputsRawFrames, rawFrame, packets, packetBytes, newStreamAfter, display |
| `Skydive.DesktopVideo.FrameDisplay` | struct | dimensions, pictureWidths, inspection, target, cutoff |
| `Skydive.DeveloperSettings` | struct | _desktop, _group |
| `Skydive.DeveloperSettings.Group` | enum | connections, modelAndInput, captureAndRecording |
| `Skydive.DisconnectButton` | struct | desktop |
| `Skydive.DisplayThumbnailSource` | struct | index, filter, configuration |
| `Skydive.DockArtworkArchive` | struct | appearance, entries |
| `Skydive.DockFlightSpring` | struct | position, velocity |
| `Skydive.DockIconAppearance.Style` | enum | regular, clear, tinted |
| `Skydive.DockTile` | struct | title, image, bundleIDs |
| `Skydive.DrawingDiagnostics` | class | connection, url, frameQueue, output, writer, byteLimit, onFailure, bytes, sequence, ended, lastPacketPTS, lastScreenshotPTS |
| `Skydive.DrawingFrameDecoder` | class | $__lazy_storage_$_images, session |
| `Skydive.DurationSettingsField` | struct | title, _value, unit |
| `Skydive.EngineAuthenticationFailure` | enum | rejected |
| `Skydive.EngineCapture` | class | input, pacing, drawingOverlay, inkOverlay, settings, inputTarget, quality, continuationEncoder |
| `Skydive.EngineConfiguration` | struct | id, url, tokenCommand, azureResource |
| `Skydive.EngineConfiguration.PreparedSession` | enum | transceiver |
| `Skydive.EngineConnection` | class | desktop, launch, modelOption, id, steering, capture → Skydive.EngineCapture, log, commandMonitor, statistics, server → Skydive.EngineConfiguration, webSocketMediaHistory, account, bearer, session, thumbnailPointer, displayFence, displaySwitch, transceiverPeer, transceiverSessionID, transceiverStateEpoch, attemptedHistoryOpen, receivesDenialNotices, hasSentTaskFrame, socket, work, ping, slowConnectionDetector, transceiverStatisticsTask, lastTransceiverStatistics, release, inputStarted, audioSubmission, operation, drawingTraceSample, commandInstructions, taskLimits, systemPromptPrefix, systemPromptTemplateSHA256, turnPrompt, contextWindow, collapseSleep, commandSyntax, stopContinuationsEnabled, feedback, waitingForSubmission, video → Skydive.DesktopVideo, recording, currentLaunch, reasoning, iteration, previousMessageEnded, startsWithTypedInput, metadata, closedByAppServer, recoverableCloseReason, terminalFailure |
| `Skydive.EngineConnection.QueueSelection` | struct | completedReplies, lastReply |
| `Skydive.EnginePolicy` | enum | production |
| `Skydive.EngineStatistics.Snapshot` | struct | usesSkydiveV1, captureClockReliable, inputTokens, reasoningTokens, outputTokens, turns, tokenReplyChunks, compactions, contextPosition, reminder, lastContextReset, networkRTT, webRTC, completedActions, frameMilliseconds, framesWithTime, firstTokenMilliseconds, firstTokenSamples, submittedFrameReplies, submissionMilliseconds, sentFrames, videoMilliseconds, audioSamples, lastVideoPTS, decodeMilliseconds, timedTokens, extraAccepted, proposals, speculativeMilliseconds, timedProposals, observedSpeculation |
| `Skydive.FeedbackReport` | class | _note, _selected, _sessions, _status → Skydive.FeedbackReport.Status, _sender → Skydive.FeedbackReport.Sender, desktop, delivery, _$observationRegistrar |
| `Skydive.FeedbackReport.Sender` | enum | ready, loading, failed |
| `Skydive.FeedbackReport.Status` | enum | finished, draft, sending |
| `Skydive.FlightGlassView` | ObjC class | surface, rim, shade, previous, mesh, bodyRect, didFailDrawing, clearBlend, tint |
| `Skydive.FlightRenderer` | class | lens → Skydive.BlossomMetalRenderer, shutterPipeline, indices, scratch, defocused, gaussian |
| `Skydive.FlightSpring` | struct | position, velocity, target |
| `Skydive.GeneralSettings` | struct | _desktop |
| `Skydive.GlassActivityPill` | struct | activity, drop, pulseMotion, compact, radius, maxWidth, content, _reduceMotion, _reduceTransparency, _bounce |
| `Skydive.GlassComposer` | struct | panel, request, width, maxEditorHeight, _lastTitleReveal |
| `Skydive.GlassComposerContent` | struct | state → Skydive.ComposerState, request, panel, width, maxEditorHeight, platter, _visibleRestingInput, _previousPresentation, _editorHeight, _drop, _canPlayEntrance, _phase, _heldExpandedHeight, _reduceMotion |
| `Skydive.GlassDockTile` | ObjC class | appearanceObservation, state → Skydive.ComposerDockState, flight, requestedAppearance, renderTask, swipeMonitor, localSwipeMonitor, dockSwipe, artwork |
| `Skydive.GlassDrop.Frame` | struct | fall, shape, overshoot, lift |
| `Skydive.GlassFlexObservation` | ObjC class | keyPath, layer, changed |
| `Skydive.GlassForm.Inputs` | struct | expandsText, canFoldVoice, holdsExpandedText, keepsVoiceOrb |
| `Skydive.GlassHeaderSurface` | struct | drop, voice, working, cursor → Skydive.BlossomCursorIcon.Appearance, motion, contourChanged, _reduceMotion, level, timing, orbProgress, barWidth, focus → Skydive.ComposerFocusRing.Focus, sizeChanged, content, controls, _colorScheme, _reduceTransparency |
| `Skydive.GlassHitRegion` | struct | frame, radius, contour, contourSize, allowsDrag |
| `Skydive.GlassHoverClose` | struct | header, radius, hint, isEnabled, action |
| `Skydive.GlassHoverClose.CloseView` | ObjC class | surface, header, radius, action, hint, pointerInRevealArea, hintTask |
| `Skydive.GlassInputLayout` | struct | expansion, editorHeight, trailingWidth |
| `Skydive.GlassInteractionRegions` | struct | panel, regions, header → Skydive.GlassHitRegion, showsClose |
| `Skydive.GlassInteractionRegions.RegionView` | ObjC class | panel, regions, header, showsClose |
| `Skydive.GlassLayoutSize` | struct | changed |
| `Skydive.GlassLayoutSize.SizeView` | ObjC class | changed |
| `Skydive.GlassMicrophoneIcon` | struct | _hovered |
| `Skydive.GlassMicrophoneLabel` | struct | status, level, _displayed, _reduceMotion, _hovered |
| `Skydive.GlassMicrophoneWaveform` | struct | level, time |
| `Skydive.GlassMicrophoneWaveform.Bars` | struct | level, time |
| `Skydive.GlassNoticePill` | struct | icon, actionTitle, actionTitleMaxWidth, perform, dismiss, dismissLabel, usesDarkGlass, label, _colorScheme, _hovered |
| `Skydive.GlassShadow` | struct | travel, area → Skydive.GlassShadow.Area, scale, submission, blossomMotion, outline, radius, focused, showsShadow, foregroundBounds |
| `Skydive.GlassShadow.Area` | enum | whole, insideComposer, outsideComposer |
| `Skydive.GlassStopButton` | struct | compact, isInteractive, reconnecting, shortcut, stop, _hovered, _pressed |
| `Skydive.GlassStopFace` | struct | compact, hovered, pressed, _colorScheme |
| `Skydive.GlassSurfaceBounds.Surface` | enum | usagePill → Skydive.SkydiveUsageLimit.Notice, notice → Skydive.ComposerNotice.ID, header, activityPill |
| `Skydive.GuardianCard` | struct | notice, denial, offersApproval, approve, dismiss, _failure, buttonFont |
| `Skydive.HostConnection` | struct | socket, token, userID, accountID, mode, update, developmentCLI, onboardingPromo |
| `Skydive.HostConnection.Mode` | enum | open |
| `Skydive.HostConnection.OnboardingPromo` | struct | holidaySubtitle |
| `Skydive.InputSettings` | struct | _desktop |
| `Skydive.InputStatusPanel` | ObjC class | status, nextCheck |
| `Skydive.InspectionLayout` | struct | activeSize, multiDisplay |
| `Skydive.InspectorAccountAccess` | struct | desktop, content |
| `Skydive.LaunchDraft.LineFit` | class | measured |
| `Skydive.LaunchRequest.Message` | struct | submissionID, text, historyText, timing, reopen |
| `Skydive.LauncherMicrophone` | struct | panel, voice → Skydive.ComposerState.VoiceInput, showsStop, _isEnabled, _showingHint |
| `Skydive.LauncherReasoning` | struct | level, choices, panel |
| `Skydive.LauncherReasoning.Coordinator` | ObjC class | parent → Skydive.LauncherReasoning |
| `Skydive.LauncherTextEditor` | struct | request, panel, _height, maximumHeight, restingText, showsRestingText, accessibilityPlaceholder |
| `Skydive.LauncherTextEditor.Editor` | ObjC class | draftUndoManager, showsText, request, onHeight, send |
| `Skydive.LegacyTaskCheckpoint` | struct | directory |
| `Skydive.LegacyTaskCheckpoint.Record` | struct | id, title, notes, state, spokenSummary, pendingMessage, acknowledgedRequest, usesRequestTitleInContext |
| `Skydive.LegacyTaskCheckpoint.Snapshot` | struct | nextID, tasks |
| `Skydive.LocalAnnotationBoard` | struct | displayUUID, ink |
| `Skydive.LocalDisplayError` | enum | noDisplays, unavailable, changed |
| `Skydive.LocalDisplaySelection.Display` | struct | uuid, id, bounds, pixels, rotation |
| `Skydive.LocalDisplaySelection.Target` | class | display → Skydive.LocalDisplaySelection.Display, valid |
| `Skydive.LocalMacSettings` | struct | _desktop, _refreshID |
| `Skydive.ManualPromptOutcomes` | struct | recent |
| `Skydive.MemoryDebuggerView` | struct | tasks, _directory |
| `Skydive.MicrophoneArrow` | struct | launcher, _reduceMotion, _tracking |
| `Skydive.MicrophoneArrow.ArrowView` | ObjC class | launcher, arrow, phase, dragMonitor, dragLink |
| `Skydive.ModelCursor` | struct | arrow, hotspot, screen, scale |
| `Skydive.ModelSpeedOptions` | struct | options, defaultOption → Skydive.ModelSpeedOptions.Option |
| `Skydive.ModelSpeedOptions.Option` | struct | id, label, caption, model |
| `Skydive.ModelVideoCadence` | struct | interval, earlyAllowance, nextTime |
| `Skydive.MultiDisplayComposition` | struct | bounds, activeFrame, activeIndex, tiles, placeholder, background, outlinedBackgrounds, renderer, colorMatrix |
| `Skydive.MultiDisplayLayout` | struct | displays, activeIndex, strip |
| `Skydive.NoteFileContents` | struct | notes, scope, path, file |
| `Skydive.NumberSettingsField` | struct | title, _value, format, updatesWhileEditing, accepts |
| `Skydive.OnboardingCalendar` | struct | variant → Skydive.PracticeCalendar.Variant, onComplete, _day, _start, _saved, _hoveredY, _scrollOffset, inset, colors, column, gutter |
| `Skydive.OnboardingContentTransition` | struct | onboarding, height, reduceMotion |
| `Skydive.OnboardingDock` | struct | isShortcut, approach, landed, isSettled, skydive, _showIndicators, _trashFull, _magnification, _tileSize, _largeSize, _reduceMotion, _runningApps, _pointer |
| `Skydive.OnboardingDockLayout` | struct | scale, sizes, bounds, frames, separator, magnified, hovered, trackingBounds |
| `Skydive.OnboardingDuplicates` | struct | onComplete, _ledger, paperRadius, buttonInset, green |
| `Skydive.OnboardingExpenseDraft` | struct | items, itemFields, totals, fields, entries |
| `Skydive.OnboardingExpenseDraft.Field` | struct | id, label, placeholder, kind → Skydive.OnboardingExpenseDraft.Field.Kind |
| `Skydive.OnboardingExpenseDraft.Field.Kind` | enum | month, day, year, text, quantity, currency |
| `Skydive.OnboardingExpenseDraft.Item` | struct | quantity, name, cents, detail |
| `Skydive.OnboardingExpenseForm` | struct | renderers, onFillChange, maximumFoldLength, topInset, bottomInset, _layout, _foldedLength, _draft, _submitted, _invalidField, _focusedFieldID, _reduceMotion, ink, secondaryInk, border |
| `Skydive.OnboardingKeyboardView` | struct | onboarding, _reduceMotion, _pressedKeys, _shortcutPress, _eventMonitor, _prefersRightOption, _prefersRightCommand, _prefersRightShift |
| `Skydive.OnboardingParachute` | struct | _showReadyMessage, renderer, _dropTrigger |
| `Skydive.OnboardingPodcast` | struct | paused, onComplete, _trim, _saved, _warning, _player, _playhead, gold, width |
| `Skydive.OnboardingPractice` | struct | screens, phrases, calendarVariant → Skydive.PracticeCalendar.Variant, expenseItemCount |
| `Skydive.OnboardingShortcutView` | struct | onboarding, showSkydive |
| `Skydive.OnboardingSky` | struct | animatableData |
| `Skydive.OutputSettings` | struct | _desktop, wallpaper |
| `Skydive.PaddedScreenCapture` | struct | width, height, right, bottom, attributes |
| `Skydive.PanelDragHandle` | struct | label, move, _scheme |
| `Skydive.PanelDragHandle.Handle` | ObjC class | move, ink, grabOffset |
| `Skydive.ParachuteCanopy` | struct | renderer → Skydive.CanopyRenderer, seconds, wind, lift, inflation |
| `Skydive.ParachuteCanopy.Coordinator` | ObjC class | canopy → Skydive.ParachuteCanopy |
| `Skydive.PendingAppAttachments` | class | update, remaining, assembler, request, bytes |
| `Skydive.PendingAudioPrompt` | class | pending, nextID |
| `Skydive.PeriodSubstitutionGuard` | class | active, preference, pending |
| `Skydive.PhysicalInputMonitor.KeyboardTaps` | struct | generation, observer, capture |
| `Skydive.PhysicalPointerMotion` | struct | samples, profile |
| `Skydive.PillMaterialization` | struct | progress, height, _reveal |
| `Skydive.PillRecoil` | struct | lift, dropletRadius, gap, petals |
| `Skydive.PlatterReplacement` | struct | from → Skydive.PlatterReplacement.Frame, to, radius |
| `Skydive.PlatterReplacement.Content` | struct | opacity, scale, blur |
| `Skydive.PlatterReplacement.Frame` | struct | size, radius, outgoing → Skydive.PlatterReplacement.Content, incoming → Skydive.PlatterReplacement.Content |
| `Skydive.PointerAccelerationProfile` | struct | curve → Skydive.PointerAccelerationProfile.Curve, reportInterval, multiplier, rate |
| `Skydive.PointerAccelerationProfile.Curve` | multi-payload enum | table, linear, parametric → Skydive.PointerAccelerationProfile.ParametricCurve |
| `Skydive.PointerAccelerationProfile.ParametricCurve` | struct | coefficients, deviceScale, linearTangent, rootTangent |
| `Skydive.PointerAccelerationProfile.Segment` | struct | x, slope, intercept |
| `Skydive.PointerController` | class | status, core, worker, presentation |
| `Skydive.PointerState` | class | system, snapshot → Skydive.PointerState.Snapshot, composing, redirectedMouseDown, sample, displayBounds |
| `Skydive.PointerState.Snapshot` | struct | generation, display, treatment, modelAngle, userPosition, physicalMove, modelPosition, modelMouseAction, ownsCursor, awaitingFirstEvent, heldButtons, modelHidden, virtualInput, followsDisplays |
| `Skydive.PracticeActionStyle` | struct | isProminent, cornerRadius, _isEnabled |
| `Skydive.PracticeCalendar` | enum | monday, tuesday |
| `Skydive.PracticeCalendar.Event` | struct | owner, name, minutes |
| `Skydive.PracticeCalendar.Variant` | enum | firstDay, nextDay, nextDayScroll |
| `Skydive.PracticeLedger` | struct | rows, selected, missing |
| `Skydive.PracticeTrim` | struct | start, end |
| `Skydive.PrimaryDotCache` | class | directory, now, lookup, owner, file, entry, nextRefresh, refresh |
| `Skydive.PrimaryDotCache.Prefetch` | struct | request, task |
| `Skydive.PrimaryDotCache.Target` | struct | engines, selection |
| `Skydive.PrimaryHistoryRestore` | enum | checkpoint, pagedTasks, pagedWithSequence, paged, complete |
| `Skydive.PrimaryTaskArchive` | class | roster, snapshot, remainingItems, db, taskPages, cursors |
| `Skydive.PrimaryTaskStore.Outbox` | class | writer, withdrawn |
| `Skydive.PrimaryTaskStore.WriteFailure` | enum | revisionConflict |
| `Skydive.ProductFold` | struct | progress, velocity |
| `Skydive.ProductUsage` | class | now, record, active, launcherEngagedUntil, lastTime, event, checkpoint |
| `Skydive.ProductUsage.Activity` | enum | engine, launcher, native |
| `Skydive.PromptTestStorage` | struct | id, root |
| `Skydive.ReasoningMenu` | struct | desktop, inMenuBar, _showsDeveloper |
| `Skydive.ReceiptPaper` | struct | renderer, top, foldedLength, maximumFoldLength, validation, ink, _texture |
| `Skydive.ReceiptRenderer` | class | pipeline, depth, queue |
| `Skydive.RecordingCapture` | class | recording, output, queue, stopTask |
| `Skydive.RecordingOptions` | struct | _desktop |
| `Skydive.RecordingSettings` | struct | _desktop |
| `Skydive.RemoteDesktopConnection` | class | remote, commands, quality, audioEncoding, launcherWindow, onClose, onNotice, $__lazy_storage_$_preview, $__lazy_storage_$_peer, connecting, closed, display, inkOverlay |
| `Skydive.RemoteDesktopWindow` | ObjC class | canvas, pairing, mute, isMuted, playback, onClose, launcher |
| `Skydive.RemoteSettings` | struct | _desktop, _editing |
| `Skydive.ResumeRejected` | struct | retry → Skydive.PrimaryHistoryRestore |
| `Skydive.SecureInputFocus.Process` | struct | pid, launched |
| `Skydive.SecureInputFocus.Snapshot` | struct | secure, secureInputPID, available, focused, frontmostPID |
| `Skydive.SecureInputFocus.System` | struct | readSnapshot, pollSnapshot, steal, release, alive, post, helperShortcut, startNotifications, notifyFocusLost |
| `Skydive.SecureInputFocus.System.SnapshotScope` | enum | secureInput, keyboardDestination |
| `Skydive.SessionMenu` | struct | desktop |
| `Skydive.SessionPreference` | class | _value, store, _$observationRegistrar |
| `Skydive.SessionStartup` | class | attempt, hasStarted, opening, record, microphoneRequestedAt |
| `Skydive.SessionTasks.Item` | struct | identifier, assignedTitle, previousActivityTitle, lifecycle → Skydive.SessionTasks.Lifecycle, files, created, changed, activated, deactivated, origin, primaryOriginItemID, requestText, isGuardianApproval |
| `Skydive.SessionTasks.Item.Title` | struct | text |
| `Skydive.SessionTasks.Lifecycle` | enum | active, queued, done → Skydive.SessionTasks.Lifecycle.Stopped |
| `Skydive.SessionTasks.Lifecycle.Stopped` | enum | visible, hidden, successReceipt |
| `Skydive.SessionTasks.PendingMessage` | multi-payload enum | untilTaskCommand, untilDelivered |
| `Skydive.SessionTasks.PillStatus` | enum | completed, active, queued, paused |
| `Skydive.SessionTasks.PreparedStore` | enum | server, client |
| `Skydive.SessionTasks.PrimaryTaskIntent` | struct | id, action → Skydive.SessionTasks.PrimaryTaskIntent.Action, taskIDs |
| `Skydive.SessionTasks.PrimaryTaskIntent.Action` | enum | dismiss, resume |
| `Skydive.SessionTasks.StopReason` | enum | success, paused, appQuit, unexpectedExit |
| `Skydive.SessionTasks.StoreMode` | multi-payload enum | client → Skydive.SessionTasks.StoreMode.Client, server → Skydive.SessionTasks.StoreMode.SkydiveV1 |
| `Skydive.SessionTasks.StoreMode.Client` | enum | nativeTransceiver, webSocket, legacy |
| `Skydive.SessionTasks.StoreMode.SkydiveV1` | enum | development, production |
| `Skydive.SessionUsage` | class | record, now, onWorkChanged, commandCount, commandBaseline, standby, respondingToText, checkpoint, startup → Skydive.SessionStartup, event, computerUseTasks, diagnostics, localStatistics, statistics, baseline → Skydive.EngineStatistics.Snapshot, lastTime, native, connected, composing, observesDirectInput, streakStart |
| `Skydive.SettingsError` | struct | errorDescription |
| `Skydive.SettingsHint` | struct | text |
| `Skydive.SettingsPane` | struct | content |
| `Skydive.SettingsRow` | struct | label, content |
| `Skydive.SettingsSocket` | class | chunks, writes, channel, queue |
| `Skydive.SettingsTabs` | struct | _selection, desktop, showsDeveloper, showsRecordings |
| `Skydive.SettingsTabs.Controller` | ObjC class | pages, onSelection, applyingSelection, pendingSelection, selectionRevision |
| `Skydive.SettingsTabs.Page` | enum | general, localMac, record, developer, appearance |
| `Skydive.SettingsTextEditor` | struct | title, _text, _isEnabled |
| `Skydive.SettingsTextEditor.Coordinator` | ObjC class | parent → Skydive.SettingsTextEditor |
| `Skydive.SettingsTextField.Coordinator` | ObjC class | parent, editing, lastValue |
| `Skydive.SharedSettingsObserver` | class | nextShortcutRetry, defaults, desktop, poll |
| `Skydive.SkydiveAccessAuthorizer.Failure` | enum | credentialsUnavailable, signIn, apiKey, unavailable, denied, accountChanged, networkRequirements |
| `Skydive.SkydiveAccessAuthorizer.Profile` | struct | account, companion, host |
| `Skydive.SkydiveAccessAuthorizer.SettingsQueue` | class | preferences, didUpdate, startup, cacheKey, loads, needsModelRefresh, now |
| `Skydive.SkydiveAccessAuthorizer.SettingsTarget` | struct | email, planType |
| `Skydive.SkydiveAccessAuthorizer.StartupRequests` | struct | verified, settings, dot |
| `Skydive.SkydiveAccount.Status` | enum | checking, connected, apiKey, signedOut, unavailable |
| `Skydive.SkydiveApp` | struct | _appDelegate |
| `Skydive.SkydiveAppSession.InputKind` | enum | user, commandResult, reviewResult |
| `Skydive.SkydiveAppSession.Inspection` | struct | id, display, source, started, submitted |
| `Skydive.SkydiveAppSession.Picture` | struct | ntp, observation → Skydive.UserInputInterruption.Observation, inspection |
| `Skydive.SkydiveApplication` | ObjC class | virtualKeyWindow, intent |
| `Skydive.SkydiveApplication.OpeningIntent` | enum | manual, host, rejected |
| `Skydive.SkydiveApplicationDelegate` | ObjC class | $__lazy_storage_$_model, sharedSettings, composerDockTile, ownerExit, terminationSignal, ownerRequestedQuit, hasActivated, flightObservers |
| `Skydive.SkydiveCursorFrame` | struct | position, opacity, isAnimating, ripples, morph, press, scale, stretch, axis, tucked, trail |
| `Skydive.SkydiveCursorFrame.Node` | struct | point, radius |
| `Skydive.SkydiveCursorFrame.Ripple` | struct | position, progress |
| `Skydive.SkydiveCursorMotion` | struct | displayWidth, segments, gesture, press, smear, burst, slowClicks, lastTimestamp, simulated, priorPosition, driveVelocity, center, centerVelocity, arrowRecovery, tail, shape, roundUntil, reduced |
| `Skydive.SkydiveCursorView` | ObjC class | angle, onFirstPresentation, reveal, dockOwner, crossing, fill, motion → Skydive.SkydiveCursorMotion, lastTimedMove, link, sprite, ink, outsideGlass, silhouette, rings |
| `Skydive.SkydiveNotesView` | struct | notes, visible |
| `Skydive.SkydiveNotesWindow` | ObjC class | _visible, onClose, _$observationRegistrar |
| `Skydive.SkydiveOnboarding.AccountAction` | enum | check, signIn, reopenLauncher |
| `Skydive.SkydiveOnboarding.HolidayPromo` | struct | account, subtitle |
| `Skydive.SkydiveOnboardingView` | struct | onboarding, launcher, renderers, _colorScheme, _fontContext, _reduceMotion, _headingFocused, _videoMuted, _showReadyMessage, _enteredStage, _presentation |
| `Skydive.SkydivePermissions.Permission` | enum | accessibility, screenRecording |
| `Skydive.SkydiveStatsig` | struct | fpsCap, modelSpeeds, instantTyping, skydiveSourceUsage, recordingsAllowed, reconnectReasons, transceiverPrompt, onboardingPractice, engines, prompt, refresh → Skydive.SkydiveStatsig.Refresh |
| `Skydive.SkydiveStatsig.Refresh` | enum | pending, unavailable, resolved |
| `Skydive.SkydiveSystemPrompt` | struct | taskSystemVersion, instructions, tasks, symbolicHotKeys, usesBundledInk |
| `Skydive.SkydiveUsageLimit` | struct | limitReached, primaryWindow, secondaryWindow, exhaustedResetAt, hasCredits, creditWarnings → Skydive.SkydiveUsageLimit.CreditWarnings, banner → Skydive.SkydiveUsageLimit.Notice.Denial |
| `Skydive.SkydiveUsageLimit.Client` | struct | claims, fetch |
| `Skydive.SkydiveUsageLimit.CreditWarning` | struct | text, dismissalID, hasCredits |
| `Skydive.SkydiveUsageLimit.CreditWarnings` | struct | shared, byModel |
| `Skydive.SkydiveUsageLimit.Notice` | struct | period → Skydive.SkydiveUsageLimit.Notice.Period, usedPercent, threshold, creditWarning, denial |
| `Skydive.SkydiveUsageLimit.Notice.Denial` | struct | recovery, title, resetAt |
| `Skydive.SkydiveUsageLimit.Notice.Period` | struct | userID, accountID, seconds, expiresAt, isTrial, willReset |
| `Skydive.SkydiveUsageLimit.Recovery` | enum | openCodexUsage, addCredits, addWorkspaceCredits, getMoreUsage, requestMore, viewUsage |
| `Skydive.SkydiveUsageLimit.Window` | struct | usedPercent, limitWindowSeconds, resetAt, isTrial, willReset |
| `Skydive.SkydiveUsageLogger` | class | account, token, local, post, refresh |
| `Skydive.SkydiveUsageMonitor.Admission` | enum | allowed, confirmed, confirmedWithVoice, stayDisconnected |
| `Skydive.SkydiveWindowPin` | ObjC class | pin, onChange |
| `Skydive.SpinningBlossom` | struct | landed, drop |
| `Skydive.SpinningBlossom.Spinner` | ObjC class | material, shadowLayer, landed, rigidPath, rigid |
| `Skydive.SubmissionShadow.Surface` | ObjC class | cast, fallback, scale, contour |
| `Skydive.SubmitMotion` | struct | animation, start, ink |
| `Skydive.SubmitMotion.Frame` | struct | start, scale, pulse, ink, milliseconds, dropletStart |
| `Skydive.SubmitMotion.Phase` | struct | start, showsEditor, hasInk, dropletStart |
| `Skydive.TaskCheckpoint.FileEdit` | enum | write, touch, delete |
| `Skydive.TaskCheckpoint.Key` | struct | scope, path |
| `Skydive.TaskCheckpoint.NoteReader` | class | queue, reader |
| `Skydive.TaskCheckpoint.Snapshot` | struct | generation, nextID, tasks, shared |
| `Skydive.TaskCheckpoint.Source` | enum | file, memory → Skydive.AccountDatabase |
| `Skydive.ThumbnailBatch` | struct | settings, startedAt, images, tiles, completeness |
| `Skydive.TransceiverAudioSpan` | struct | time, eventMode, consumedAt, samples, buffers |
| `Skydive.TransceiverFrameRenderer` | class | size, renderer |
| `Skydive.TransceiverStartup` | class | configured |
| `Skydive.UsageNotice` | struct | notice → Skydive.SkydiveUsageLimit.Notice, canContinue, performAction, dismiss |
| `Skydive.UserInputInterruption` | class | state, cleanup, changes, hasConflictingHold, physicalModifierFlags |
| `Skydive.UserInputInterruption.Activity` | enum | pointer, keyboard, click |
| `Skydive.UserInputInterruption.Observation` | struct | revision, capturedAt, nack, advertisedNackTimes |
| `Skydive.VideoScalePicker` | struct | desktop |
| `Skydive.VideoSettings` | struct | _desktop |
| `Skydive.VirtualInputRouter.InputScope` | enum | desktop, absoluteMove, composer, virtualInput, nativeMenu |
| `Skydive.VirtualInputRouter.Monitor` | enum | active, off, unavailable |
| `Skydive.VirtualInputRouter.Route` | multi-payload enum | desktop, window, composerPointer, nativeMenu, swallowed |
| `Skydive.VirtualKeyboardMode` | enum | automatic, on, off |
| `Skydive.WelcomeVideoOutput` | class | uid, aggregate |

### Skydive · SkydiveAnalytics

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveAnalytics.AnalyticsEvents_V1_AnalyticsEventClientSessionParams` | struct | unknownFields, _clientSessionID, _clientSessionStartTs |
| `SkydiveAnalytics.AnalyticsEvents_V1_AnalyticsEventDeviceParams` | struct | unknownFields, _ipAddress, _userAgent |
| `SkydiveAnalytics.AnalyticsEvents_V1_AnalyticsEventEnvelope` | struct | unknownFields, _storage |
| `SkydiveAnalytics.AnalyticsEvents_V1_AnalyticsEventUserParams` | struct | unknownFields, _userID, _deviceID, _phoneNumberID, _unauthenticatedUserID, _authStatus, _planType, _workspaceID, _workspaceType, _organizationID, _emailDomainType, _adsSegmentID, _isOpenInternal, _isOpenaiInternal, _isTestUser, _trialID, _dotcomDeviceID |
| `SkydiveAnalytics.AnalyticsEvents_V1_ClientMetadata` | struct | unknownFields, _name, _version |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveComputerUseAction` | enum | UNRECOGNIZED, unspecified, inspect, click, drag, scroll, key, text |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveComputerUseStarted` | struct | unknownFields, _sessionID, _taskID, _firstAction |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveEngineConnectionRetried` | struct | unknownFields, _kind, _engineID, _sessionID |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveEngineConnectionRetryFinished` | struct | unknownFields, _retryEventID, _outcome |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveEngineRetryKind` | enum | UNRECOGNIZED, unspecified, runReconnect, sessionResume, credentialRefresh |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveEngineRetryOutcome` | enum | UNRECOGNIZED, unspecified, connected, failed, cancelled |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveOnboardingInputPath` | enum | UNRECOGNIZED, unspecified, chooser, text, voice |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveOnboardingMilestone` | enum | UNRECOGNIZED, unspecified, shown, stepChanged, accessibilityRequested, accessibilityGranted, screenRecordingRequested, screenRecordingGranted, complete, closed, reopened, firstTextSubmitted, stepCompleted, stepSkipped, shortcutFallbackUsed, microphoneRequested, microphoneGranted, exercisesAssigned, firstPostSetupRequest, skykey |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveOnboardingMilestoneObserved` | struct | exerciseOrder, unknownFields, _flowID, _clientBuild, _embedded, _milestone, _step, _inputMode, _offeredInputPath |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveProductUsage` | struct | unknownFields, _engagedMs, _launcherFocusedMs, _bidiListeningMs, _nativeMicrophoneEnabledMs, _launcherKeyCount, _bidiListeningStartCount, _nativeMicrophoneStartCount, _manualPromptCount, _bidiUserStopCount, _bidiErrorCount, _bidiServerCloseCount, _nativeMicrophoneUserStopCount, _manualPromptWithOutputCount, _manualPromptCompletedCount |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionBackend` | enum | UNRECOGNIZED, unspecified, driver, transceiverNative, transceiverApp |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionInputMode` | enum | UNRECOGNIZED, unspecified, text, voice |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionIssue` | enum | UNRECOGNIZED, unspecified, accessibility, screenRecording, microphone, transceiverUnauthorized, transceiverForbidden, dotLookupUnauthorized, dotLookupForbidden, dotLookupTimeout, dotLookupHTTPError, dotLookupNetworkError, dotLookupInvalidResponse, mainDotUnavailable, mainDotRecapUnavailable, transceiverCredentialsUnavailable, firstActionExecutionFailed, commandExecutionFailed |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionLifecycle` | struct | unknownFields, _storage |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionMilestone` | enum | UNRECOGNIZED, unspecified, ready, startFailed, startCancelled, firstFrame, firstAction, disconnected, issue, microphoneEnabled, openingInput, usageNoticeShown, usageCreditsNoticeShown, usagePaused, usageContinued, usageDenied, usageInterrupted, usageUpsellClicked |
| `SkydiveAnalytics.AnalyticsEvents_V1_SkydiveSessionUsage` | struct | unknownFields, _storage |
| `SkydiveAnalytics.AnalyticsEvents_V1_StatsigMetadata` | struct | unknownFields, _storage |
| `SkydiveAnalytics.AnalyticsEvents_V1_StatsigMetadataV2` | struct | unknownFields, _storage |
| `SkydiveAnalytics.AnalyticsEvents_V1_StatsigUser` | struct | customIds, custom, unknownFields, _userID, _email, _ip, _userAgent, _country, _locale, _appVersion |

### Skydive · SkydiveProtocol

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveProtocol.EngineProtocolError` | struct | message |
| `SkydiveProtocol.ReasoningEffort` | enum | none, xlow, low, medium, high, xhigh, twoXHigh, threeXHigh, max |
| `SkydiveProtocol.SkydiveHistoryID.Window` | struct | sessionNumber, windowID |

### Skydive · SkydiveSupport

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveSupport.AgentInstallation` | struct | app, identity |
| `SkydiveSupport.CarbonHotKey` | class | onRegistrationChange, onPress, onProblem, suppressed, shortcut, exclusive, signature, hotKey, handler, pressed, registration |
| `SkydiveSupport.CompanionLogin` | struct | host, runtime, account → SkydiveSupport.CompanionLogin.Account, developmentCLI |
| `SkydiveSupport.CompanionLogin.Account` | struct | userID, accountID, sdkKey |
| `SkydiveSupport.HelperLoginLaunch` | enum | launched, none, opening |
| `SkydiveSupport.LauncherSystemShortcut` | struct | name, defaults, borrowedKey, isEnabled, setEnabled, matches |
| `SkydiveSupport.ShortcutRegistration` | ObjC class | shortcut, binding → SkydiveSupport.CompanionLogin |
| `SkydiveSupport.SkydiveError` | multi-payload enum | wire, apple |

### Skydive · SkydiveTransceiver

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveTransceiver.AppLogCoordinator` | class | state, observer |
| `SkydiveTransceiver.CallSdpExchangeClient` | struct | request |
| `SkydiveTransceiver.CommandCompletionTiming` | struct | readyToStartMilliseconds, executionMilliseconds, readyAt, observedAt |
| `SkydiveTransceiver.DirectAudioDevice` | ObjC class | lock, sink, recording, sender, resume, generation, deviceLifetime, pendingFrames, onFailure, position, deviceInputSampleRate, deviceOutputSampleRate, inputIOBufferDuration, outputIOBufferDuration, inputNumberOfChannels, outputNumberOfChannels, inputLatency, outputLatency, isPlaying |
| `SkydiveTransceiver.ExternalScreenEncoder` | ObjC class | keyframes, configuration, displayGeneration, preparedSettings |
| `SkydiveTransceiver.ExternalScreenEncoderFactory` | ObjC class | prepared |
| `SkydiveTransceiver.ExternalScreenFrame` | ObjC class | pixels, sei, forceKeyFrame, displayGeneration, onEncoded |
| `SkydiveTransceiver.ExternalScreenFrame.Output` | struct | data, width, height, keyFrame |
| `SkydiveTransceiver.GuardianWait` | struct | check_id, client_wait_ms |
| `SkydiveTransceiver.HistoryAttachment` | struct | id, mediaType → SkydiveTransceiver.HistoryAttachment.MediaType, byteCount |
| `SkydiveTransceiver.HistoryAttachment.CodingKeys` | enum | id, mediaType, byteCount |
| `SkydiveTransceiver.HistoryAttachment.MediaType` | enum | jpeg, wav |
| `SkydiveTransceiver.HistoryAttachmentAssembler` | struct | transferID, attachment → SkydiveTransceiver.HistoryAttachment, bytes, nextIndex, count |
| `SkydiveTransceiver.HistoryAttachmentChunk` | struct | transferID, attachmentID, index, count, data |
| `SkydiveTransceiver.HistoryAttachmentChunk.CodingKeys` | enum | transferID, attachmentID, index, count, data |
| `SkydiveTransceiver.HistoryAttachmentRequest` | struct | transferID, attachmentID, updateID |
| `SkydiveTransceiver.HistoryAttachmentRequest.CodingKeys` | enum | transferID, attachmentID, updateID |
| `SkydiveTransceiver.HistoryAttachmentTransfer` | struct | transferID, attachment → SkydiveTransceiver.HistoryAttachment, bytes, index |
| `SkydiveTransceiver.HistoryAttachmentUnavailable` | struct | transferID, attachmentID |
| `SkydiveTransceiver.HistoryAttachmentUnavailable.CodingKeys` | enum | transferID, attachmentID |
| `SkydiveTransceiver.HistoryDeferredFiles` | struct | taskID, count, wireBytes |
| `SkydiveTransceiver.HistoryDeferredFiles.CodingKeys` | enum | taskID, count, wireBytes |
| `SkydiveTransceiver.HistoryDeferredTasks` | struct | ids, visibleCount, submissionIDs, wireBytes |
| `SkydiveTransceiver.HistoryDeferredTasks.CodingKeys` | enum | ids, visibleCount, submissionIDs, wireBytes |
| `SkydiveTransceiver.HistoryEvent` | struct | type, id, payload |
| `SkydiveTransceiver.HistoryEvent.CodingKeys` | enum | type, id |
| `SkydiveTransceiver.HistoryItem` | struct | id, kind → SkydiveTransceiver.HistoryItem.Kind, taskIDs, created, expiresAt, revision, text, ciphertext, _attachments |
| `SkydiveTransceiver.HistoryItem.CodingKeys` | enum | id, kind, taskIDs, created, expiresAt, revision, text, ciphertext, attachments |
| `SkydiveTransceiver.HistoryItem.Kind` | enum | userText, assistantText, reasoning, command, commandResult, observation, imageHeader, systemPrompt |
| `SkydiveTransceiver.HistoryList` | struct | wrappedValue |
| `SkydiveTransceiver.HistoryPageRequest` | struct | originRevision, pageIndex, stream |
| `SkydiveTransceiver.HistoryPageRequest.CodingKeys` | enum | originRevision, pageIndex, stream |
| `SkydiveTransceiver.HistorySession` | struct | id, number, resume, retentionDays, remainingItems, lastItemSequence |
| `SkydiveTransceiver.HistorySession.CodingKeys` | enum | id, number, resume, retentionDays, remainingItems, lastItemSequence |
| `SkydiveTransceiver.PreparedScreenEncoder` | class | queue, encoder |
| `SkydiveTransceiver.ReservedOffer` | struct | local, request, ticket, expires, save |
| `SkydiveTransceiver.SkydiveAppBootstrap` | struct | model, messages, context, reasoningEffort, elapsedCredit, symbolicHotKeys, previews, canvases, ink, stateSnapshot, submissionID, history, stateCheckpoint, frameTelemetry, inspect, reserving |
| `SkydiveTransceiver.SkydiveAppBootstrap.Answer` | struct | session → SkydiveTransceiver.SkydiveAppBootstrap.Answer.Session, transport → SkydiveTransceiver.SkydiveAppBootstrap.Answer.Transport |
| `SkydiveTransceiver.SkydiveAppBootstrap.Answer.Session` | struct | id |
| `SkydiveTransceiver.SkydiveAppBootstrap.Answer.Transport` | struct | type, sdp |
| `SkydiveTransceiver.SkydiveAppEvent` | multi-payload enum | created, attachmentRequest → SkydiveTransceiver.HistoryAttachmentRequest, attachmentChunk → SkydiveTransceiver.HistoryAttachmentChunk, attachmentUnavailable → SkydiveTransceiver.HistoryAttachmentUnavailable, historyRequest → SkydiveTransceiver.HistoryPageRequest, memoryUpdate, memoryUpdateChunk, accepted, commands, label, safetyStarted, safetyFinished, tool, inspectStarted, frameTelemetry → SkydiveTransceiver.SkydiveAppEvent.FrameTelemetry, error, closed → SkydiveTransceiver.SkydiveAppEvent.CloseReason |
| `SkydiveTransceiver.SkydiveAppEvent.CloseReason` | enum | clientClosed, expired, protocolError, serverClosed |
| `SkydiveTransceiver.SkydiveAppEvent.Command` | struct | body, kind → SkydiveTransceiver.SkydiveAppEvent.Command.Kind, ink, waitTimestamp |
| `SkydiveTransceiver.SkydiveAppEvent.Command.Keys` | enum | type, x, y, absolute, relative, button, dy, dx, key, character, name, text, ms, from, to, center, radius, points, at, origin, size, title, style, degrees, timestamp, action, drawingID, canvasID, start, end, taskID |
| `SkydiveTransceiver.SkydiveAppEvent.Command.Kind` | enum | move, click, drag, scroll, press, hold, hotkey, text, sleep, wait, stop, hangup, release, inspect, box, fill, rect, line, platter, circle, arc, polyline, label, canvas, ink, angle, confirm, cancelConfirmation, canvasList, clearAnnotations, activate, dismiss, finish |
| `SkydiveTransceiver.SkydiveAppEvent.FrameTelemetry` | struct | frameID, inputVideoCaptureNTPMilliseconds |
| `SkydiveTransceiver.SkydiveAppEvent.Ink` | struct | tool, gesture, color, size, speed, points, text |
| `SkydiveTransceiver.SkydiveAppEvent.Keys` | enum | history, windowIndex, type, session, id, updates, title, outcome, explanation, error, code, message, reason, delivery, clientEventID, batch, update, chunk, stateRevision, submissionID, labelID, checkID, callID, inputVideoCaptureNTPMilliseconds |
| `SkydiveTransceiver.SkydiveAppEvent.Placement` | struct | at → SkydiveTransceiver.SkydiveAppEvent.Point, style |
| `SkydiveTransceiver.SkydiveAppEvent.Point` | struct | x, y |
| `SkydiveTransceiver.SkydiveAppEvent.RejectedReply` | struct | reason, eventType |
| `SkydiveTransceiver.SkydiveAppEvent.SafetyOutcome` | enum | allowed, blocked, cancelled, unavailable |
| `SkydiveTransceiver.SkydiveAppEvent.Style` | struct | fill, stroke, color, width, textStyle |
| `SkydiveTransceiver.SkydiveAppEvent.Style.CodingKeys` | enum | fill, stroke, color, width, textStyle |
| `SkydiveTransceiver.SkydiveAppEvent.Update` | struct | op → SkydiveTransceiver.SkydiveAppEvent.Update.Operation, id, inputVideoCaptureNTPMilliseconds, command, preview, beginsTyping, append, inkPreview, points |
| `SkydiveTransceiver.SkydiveAppEvent.Update.Keys` | enum | op, command, preview, append, field, commandType, id, inputVideoCaptureNTPMilliseconds |
| `SkydiveTransceiver.SkydiveAppEvent.Update.Operation` | enum | begin, delta, ready, cancelled |
| `SkydiveTransceiver.SkydiveAppStartupError` | struct | code, message, type |
| `SkydiveTransceiver.StartupTiming` | struct | offerToChannelOpen, channelOpenToSessionCreated |
| `SkydiveTransceiver.TaskStateCheckpoint` | struct | revision, lastUpdateID |
| `SkydiveTransceiver.TaskStateCheckpoint.CodingKeys` | enum | revision, lastUpdateID |
| `SkydiveTransceiver.TaskStateFile` | struct | id, ownerTaskID, revision, ciphertext, referencedTaskIDs, _referencedItemIDs |
| `SkydiveTransceiver.TaskStateFile.CodingKeys` | enum | id, ciphertext, revision, ownerTaskID, referencedTaskIDs, referencedItemIDs |
| `SkydiveTransceiver.TaskStateMutation.CodingKeys` | enum | updateID, baseRevision, originEventID, nextTaskID, upsertTasks, deleteTaskIDs, upsertFiles, deleteFileIDs, upsertItems, deleteItemIDs |
| `SkydiveTransceiver.TaskStateMutationAssembler` | struct | updateID, count, nextIndex, bytes |
| `SkydiveTransceiver.TaskStateMutationChunk.CodingKeys` | enum | updateID, index, count, data |
| `SkydiveTransceiver.TaskStateSnapshot` | struct | version, revision, lastUpdateID, nextTaskID, tasks, files, deferredTasks, _items, _deferredFiles |
| `SkydiveTransceiver.TaskStateSnapshot.CodingKeys` | enum | version, revision, tasks, files, items, deferredTasks, deferredFiles, lastUpdateID, nextTaskID |
| `SkydiveTransceiver.TaskStateTask` | struct | id, title, request, source → SkydiveTransceiver.TaskStateTask.Source, state → SkydiveTransceiver.TaskStateTask.State, hidden, created, changed, activated, deactivated, reason, submissionID, lastAccessed, originItemID |
| `SkydiveTransceiver.TaskStateTask.CodingKeys` | enum | id, title, request, source, state, hidden, created, changed, activated, deactivated, reason, submissionID, lastAccessed, originItemID |
| `SkydiveTransceiver.TaskStateTask.Source` | enum | typed, spokenSummary |
| `SkydiveTransceiver.TaskStateTask.State` | enum | active, queued, done |
| `SkydiveTransceiver.TelemetryRecord` | struct | type → SkydiveTransceiver.TelemetryRecord.Kind, observedAtNTPMilliseconds, data |
| `SkydiveTransceiver.TelemetryRecord.Kind` | enum | startup, firstAcceptedToken, command, guardian |
| `SkydiveTransceiver.TelemetryReport` | struct | type, event_id, records |
| `SkydiveTransceiver.TransceiverAuthenticationError` | enum | staging, rejected |
| `SkydiveTransceiver.TransceiverClientError` | struct | type, event_id, observed_at_ntp_ms, code, command_id, message |
| `SkydiveTransceiver.TransceiverError` | struct | message |
| `SkydiveTransceiver.TransceiverGuardianTiming` | struct | pending |
| `SkydiveTransceiver.TransceiverIssue` | enum | unauthorized, forbidden, mainDotUnavailable, mainDotRecapUnavailable |
| `SkydiveTransceiver.TransceiverPeer.EncodedFrame` | struct | data, width, height, keyFrame, acceptedAt |
| `SkydiveTransceiver.TransceiverRequest.EngineScheme` | enum | secureSkydiveV1 |
| `SkydiveTransceiver.TransceiverRequest.Route` | enum | local, staging, production |
| `SkydiveTransceiver.TransceiverTelemetryReporter` | class | queue, timer, batchSize, quietPeriod, maxDelay, send, sendError, pending, firstEnqueuedAt, lastEnqueuedAt, finished |
| `SkydiveTransceiver.WebRTCReservation` | class | slot, preparing |
| `SkydiveTransceiver.WebRTCReservation.ChannelUnavailable` | struct | cause |

### SkydiveHelper · SkydiveHelper

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveHelper.SkydiveHelper` | ObjC class | install, peer, hotKey, systemKeys, registration, client, pending, loginLaunch, launch |

### SkydiveHelper · SkydiveSupport

| Type | Kind | Members and direct references |
|---|---|---|
| `SkydiveSupport.AgentInstallation` | struct | app, identity |
| `SkydiveSupport.CarbonHotKey` | class | onRegistrationChange, onPress, onProblem, suppressed, shortcut, exclusive, signature, hotKey, handler, pressed, registration |
| `SkydiveSupport.CompanionLogin` | struct | host, runtime, account → SkydiveSupport.CompanionLogin.Account, developmentCLI |
| `SkydiveSupport.CompanionLogin.Account` | struct | userID, accountID, sdkKey |
| `SkydiveSupport.HelperLoginLaunch` | enum | launched, none, opening |
| `SkydiveSupport.LauncherSystemShortcut` | struct | name, defaults, borrowedKey, isEnabled, setEnabled, matches |
| `SkydiveSupport.ShortcutRegistration` | ObjC class | shortcut, binding → SkydiveSupport.CompanionLogin |
| `SkydiveSupport.SkydiveError` | multi-payload enum | wire, apple |
