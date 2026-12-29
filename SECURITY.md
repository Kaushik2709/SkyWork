# Security model and reporting

The Rust simulator runs a synthetic editor in one process. Linux screen guidance uses an explicitly selected source and a separate locator process. The default OCR worker runs locally. Configuring Ollama delegates each image and question to a local HTTP service whose behavior depends on its configuration. The checks exercise policy decisions. A production broker still needs authenticated IPC, independent revocation, real target checks and fault testing.

## Authority and boundaries

| Untrusted input or failure | Required behavior before enabling real control |
|---|---|
| Screen text, web content, audio and provider output | Parse only bounded typed proposals. Local grants and scope come from the user interface. |
| Forged, late or repeated proposal | Match a live local observation, session generation, instruction revision, action ID, target, geometry and deadline. Consume once before dispatch. |
| Focus changes between check and event | Recheck at dispatch. Prefer a semantic target with verifiable identity. If scope becomes uncertain, disarm and ask the user to reselect. |
| Provider requests an irreversible side effect | Deny by default. Before supporting it, require exact local review, fresh state and an outcome receipt. Never allow a provider to grant authority. |
| Protected prompts or credential surfaces | Suspend capture and input. Resume only on verified safe scope with fresh consent. |
| Frozen UI, network loss or broken broker channel | Revoke the grant and release agent-held input. A local emergency stop must work independent of remote progress. |
| Crash after dispatch | Surface uncertainty, preserve a minimal opaque receipt and require reconciliation. Automatic replay of side effects is prohibited. |
| Media, logs and crash data | Limit capture to granted surfaces. Mask locally. Exclude content and secrets from logs and diagnostic bundles. |

Default to offline fixtures. For any networked feature disclose the provider, outgoing data, retention policy and cost controls before consent. Use the platform's credential store and support revocation. Keep provider access separate from OS input. Test excluded-window canaries, disconnection during review and Stop during held input before shipping.

## Cooperating GTK fixture

The opt-in fixture uses an inherited Unix socket pair with no listening endpoint. The review panel holds one endpoint and its direct child holds the other. The child binds grants and approvals to its own window and accepts only bounded messages and allowlisted command IDs. It revokes control on local interaction, Stop, target hide, GNOME session lock or loss of lock state, malformed messages, peer closure or an expired heartbeat. The channel assumes a trusted local launcher and excludes the inference worker. Widget effects stay in the disposable application and use no desktop input grant.

## GNOME Text Editor control

The opt-in Wayland panel resolves editor windows from the local accessibility bus and checks the executable, process, bus owner and window object. It asks for local approval, then waits for the selected editor to become active and revalidates the target. The supported operations select a word or change one vertical scrollbar value. The companion checks the result through accessibility readback. The small window map uses geometry only. Document text used for word resolution stays local and is not logged.

## GNOME desktop control

Desktop Control requests its own monitor, pointer and keyboard grant through GNOME. A click requires a matching input region and a fresh view of the reviewed target. The worker receives masked frames and can return a point. The companion consumes approval locally and owns dispatch. Stop, lock, expiry and portal revocation end the grant and release assistant-held input. Keyboard-only requests require focus to leave the companion. Stock Mutter routes input through a global virtual device with best-effort window targeting.

Gemini desktop tasks require provider consent for each control grant. Planning sends the instruction and up to four recent instructions from memory. Visual lookup and outcome checks send masked frames. The planner and controller validate bounded actions independently, and app launches resolve to reviewed installed graphical applications with zero task-supplied arguments. Local approval binds to one step. A moved target requires fresh review. The session discards task context on Stop or revocation.

Phase 6 binds in-app follow-ups to the observed window’s accessibility identity and process. For supported controls, a reviewed semantic action rechecks the live accessibility object and state before invoking it. Files search and folder opening call the installed Nautilus service whose D-Bus owner matches the confirmed process. The folder action checks the visible result again and accepts a local directory from the approved query. These operations keep search results and paths local. Stop cancels pending D-Bus calls. An operation the application already accepted may complete after Stop.

## Reporting

A private reporting contact must be configured before release. If the repository host offers private vulnerability reporting, use that channel. Otherwise contact the maintainer privately. Include the version, operating system, impact and minimal synthetic reproduction. Keep personal material and secrets out of public issues. For suspected unwanted input, end the session and revoke the app's OS permissions while investigating.


## Linux guide boundary

The portal owns selection and grants a single stream. Only guide hints are accepted. The sink drops old frames. Find requests decoding during lookup and recheck. Follow additionally samples masked frames during its 90-second grant, keeping a reduced view and target patch in RAM. Pause stops analysis, releases observation state and retains the source grant until Stop or expiry. A one-search window accessibility grant never transfers to automatic searches. Frame data travels in memory through anonymous pipes. The worker receives the masked source and current question. Before reading image bytes the Linux worker requires Landlock ABI 3 and seccomp. The process receives a limited environment. Filesystem reads cover system libraries and assets, the companion code, local OCR runtime and selected system files. Execution is limited to Tesseract and its loader. NVIDIA workers can write the usage directory. Local OCR denies new non-Unix sockets. Unix-domain access remains available for AT-SPI and Secret Service, and network providers require sockets. These restrictions do not isolate individual D-Bus services or authenticate an application window. The application does not intentionally persist images or log requests. Crash dumps, swap and external model-server behavior require separate deployment controls.

Stop closes the portal, stream and marker, invalidates pending results and terminates the local search process group. Closing the client cannot recall requests already delivered to a model service. Static masks do not track moving content. A fresh patch comparison can miss semantically changed targets. Keep all results advisory.

### Gemini mode

Only the Gemini launch option and confirmation authorize this provider in the panel. The worker uses a separate Gemini Secret Service item and sends the key only in a request header to generativelanguage.googleapis.com. Google receives masked pixels and query text when local matching fails. Review [Google’s terms](https://ai.google.dev/gemini-api/terms). Avoid sensitive windows. Model retries stay within Google. The provider registry rejects mixed model lists. A blocked or invalid response cannot authorize another provider or an action. Automatic Follow and manual Find use the same lifetimes as NVIDIA. Usage records hold model identifiers, counts and cooldowns. The direct benchmark and worker check are explicit, separately billable commands.

Gemini explanations use the same source grant and masking. Each explanation is an explicit request. For a previously verified target, the worker also receives its earlier lookup and normalized position. The app retains the latest verified query and a small masked patch in memory for the share. The worker sends no action commands, and the answer is checked as plain text. The app discards stale results and clears the answer and reference on Stop or loss of the share.

### Groq mode

An explicit Groq launch and session consent allow the worker to send a masked image and query to api.groq.com for unresolved targets. This uses a separate Secret Service credential, shared automatic request limits and the same grant lifetimes as NVIDIA. No automatic cross-provider failover occurs. The optional Groq benchmark sends generated images only.

### NVIDIA mode

Only an explicit NVIDIA launch and session confirmation permit cloud searches. Manual NVIDIA Find offers a fixed 15-minute grant or 90 seconds. Failed searches retain the live grant without automatically sending further frames. Stop, expiry and permission loss release the source. No portal restore token is stored. Follow explains repeated uploads separately. Its automatic requests reserve a timestamp in the local usage database before transmission, limited to two per rolling minute across models. The latest two reservation timestamps can remain until the next automatic reservation. Manual searches have separate accounting. NVIDIA receives the question and a masked frame, with optional retries using a detail crop or four overlapping regions of that masked frame, potentially including everything visible in the chosen source outside fixed masks. Prefer a single non-sensitive window. Static masks cannot guarantee secret detection. Provider processing depends on [NVIDIA’s applicable terms](https://build.nvidia.com/). The application stores keys via Secret Service and retrieves them in the worker. A compromised local account or unlocked keyring remains a risk. Removing a local credential does not revoke it at NVIDIA. Keep keys out of chat, arguments, files and logs.

The persistent guide coordinator receives only local observation IDs, timestamps derived inside Rust, source dimensions and normalized points. The shell supervises the helper independently of inference. It serializes commands with a bounded queue and does not replay failed proposals. The panel cancels visual guidance locally before the helper acknowledges Stop. A stalled or dead coordinator cannot authorize input or display a new hint.

## Linux voice boundary

Voice starts disabled. Selecting a device and holding the microphone button or F8 opens the selected PulseAudio source. The adapter excludes reported monitors and muted sources at selection. A virtual device can still represent arbitrary audio. Check the selected source before speaking. The recorder uses the desktop audio service directly and has no separate application-enforced OS permission prompt.

The app keeps up to 12 seconds of 16 kHz mono PCM in memory and sends it over a pipe to a disposable local worker. The worker applies Landlock and seccomp before reading PCM, with read access to the installed model and library, socket creation denied and a 15-second parent timeout. The app writes no recordings or transcript logs. This does not guarantee secure erasure in RAM or swap.

Only an editable final transcript enters the panel. Submitted text follows the typed command's provider permissions and may be sent with a masked image. Stop discards an unedited voice draft and invalidates active decoding. Optional readout hands the visible explanation to the user's Speech Dispatcher through its local Unix socket. Check that service's configured output and privacy settings before enabling it. Other people nearby may hear the response.
