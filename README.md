# Desktop Assistant

The Linux companion provides an animated orb, a keyboard-accessible command bar and a visual pointer. Use the system picker to share one source and locate visible English text, common icons and outlined input fields. Offline vision is the default. NVIDIA cloud mode is optional. The guide draws a marker and leaves keyboard and mouse control with you. A separate Rust simulator exercises consent and cancellation.

## Build the Rust guide coordinator

Run `cargo build --locked --release -p guide-coordinator` in the project root with the pinned Rust toolchain. Keep Cargo’s default target directory. The Linux search session starts `target/release/guide-coordinator` on its first observation and reuses it while sharing. Each proposal is checked against its current request, deadline and source dimensions. The panel rechecks a fresh frame before showing the hint. A failed coordinator closes the current lookup. The next Find starts a fresh session. Source-only installs without the binary use the Python path, indicated in the panel. Rebuild after changes to the session, protocol or geometry crates.

Run `python3 -m unittest discover -s apps/companion` after the build to include the cross-language test. The [progress checklist](IMPLEMENTATION.md#linux-guide-checklist) documents the current scope and remaining validation.

## Launch on Linux

Use Python 3.10+, Linux x86_64 or arm64 with Landlock ABI 3 or newer and libseccomp, and a desktop session with PipeWire and a working ScreenCast portal backend. On Ubuntu GNOME install the following packages if missing.

```sh
sudo apt install libseccomp2 python3-gi python3-gi-cairo python3-cairo python3-pil gir1.2-gtk-3.0 gir1.2-atspi-2.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-base gstreamer1.0-pipewire xdg-desktop-portal xdg-desktop-portal-gnome tesseract-ocr tesseract-ocr-eng
```

Run `python3 native/linux/check_dependencies.py` after the release build to verify installed Linux dependencies for all guide modes. Use the appropriate desktop portal backend on other desktops. The package archive contains project source. The development machine also has an ignored, locally extracted Ubuntu OCR installation under `local-data/ocr`. A system Tesseract installation takes precedence.

For a top-center panel and click-through pointer on X11 or GNOME with XWayland, run from this directory.

```sh
python3 native/linux/companion.py --floating
```

For native Wayland, omit `--floating`. This mode animates the pointer in a preview area inside the window. The compositor manages window placement.  Use the system Python if your virtual environment lacks those packages.

### Phase 4 · Push to talk on Linux x86-64

Use the desktop PulseAudio service or PipeWire with PulseAudio compatibility. The optional English recognizer runs offline with Whisper.cpp (`small.en` Q5_1) and Silero VAD v6.2.0. Install missing dependencies and the pinned voice files once.

```sh
sudo apt install pulseaudio-utils gstreamer1.0-pulseaudio python3-speechd speech-dispatcher
python3 native/linux/setup_voice.py
python3 native/linux/companion.py --floating --gemini
```

Omit `--gemini` for offline Find and `--floating` for native Wayland preview. Installation downloads about 201 MB from GitHub Releases and Hugging Face (Whisper.cpp `b5907` Linux x86-64 shared libraries, `ggml-small.en-q5_1.bin` and `ggml-silero-v6.2.0.bin`). It verifies SHA-256 checksums for all three files and installs them under `$XDG_DATA_HOME/desktop-assistant/voice/whisper` (default `~/.local/share/desktop-assistant/voice/whisper`). Use `--cache DIR` for offline installation from a pre-downloaded folder. The panel never downloads them automatically.

1. Click the microphone, select an unmuted input and choose **Use microphone**. Right-click or press **Shift+F8** to change it or disable it. Selection lasts for this launch.
2. With the panel focused and the entry empty, hold **F8** or hold the mic button. Wait for **Listening**, say “Find Settings” and release. Recording ends after 12 seconds. A short tap, silence or a lost device may require a retry.
3. Check the text, edit if necessary and press **Enter**. Select a screen or window when asked. While sharing, try “Find it again” or, with Gemini, “What does that button do?” Voice input is suspended during Follow and source selection.
4. The speaker button enables reading explanations with the desktop Speech Dispatcher service. It starts muted. The answer stays visible. Mute interrupts the readout. Starting a new recording interrupts readout before the mic opens.
5. **Escape** or **Stop** ends voice input and any active share. Changing focus while recording or decoding cancels the voice turn. Typing replaces pending recognition. Spoken words alone cannot grant permissions, submit a command or stop capture.

The **2m** button cycles through 2, 5 and 10 minutes. After release, the app pauses the selected microphone stream and flushes queued audio. It can resume that stream and reuse the local CPU model until the idle timeout. Stop, focus loss, microphone settings and shutdown close the paused stream early. The audio service may still suspend physical hardware. Wait for **Listening** after a cold start. Uncertain clips up to two seconds may take an extra local decoding pass before review.

#### Voice verification

Use the official Vosk example recording outside the checkout. This smoke test needs PipeWire, WirePlumber, a session bus and a graphical desktop. It creates a disposable audio server and plays the recording only into its virtual sink. It checks the first digit phrase against a generated label through local OCR. No microphone or live screen is needed.

```sh
fixture=$(mktemp)
curl -fsSL https://raw.githubusercontent.com/alphacep/vosk-api/master/python/example/test.wav -o "$fixture"
echo "dcfea5712c43a43ba7ae8083afb39d36993e5a69c46e88b68aaa72b65cb615bb  $fixture" | sha256sum -c -
bash native/linux/voice_smoke.sh "$fixture"
bash native/linux/voice_smoke.sh "$fixture" --floating
```

### Phase 5 · Mouse control fixture

Run the read-only capability probe and open the disposable GTK test windows from the project directory.

```sh
python3 native/linux/mouse_probe.py
GDK_BACKEND=wayland python3 native/linux/mouse_fixture.py
GDK_BACKEND=wayland python3 native/linux/mouse_fixture.py --smoke
```

In **Mouse Control Test · Review**, click **Enable fixture control**, enter a request and press **Enter**. Review the target and expected effect, then click **Approve once**. The fixture accepts “Hover over the info icon”, “Click the Appearance tab”, “Double-click the word Example” and “Scroll down a little in this list” (or “Scroll up a little in this list”). Reviewed F8 transcripts use the same entry. **Stop** revokes the fixture lease.

The cooperating-app prototype runs the review panel and GTK target in separate processes. The target handles the four actions only on its own approved widgets. Use the same commands and review flow.

```sh
GDK_BACKEND=wayland python3 native/linux/companion.py --mouse-fixture review
unshare -Urn env GDK_BACKEND=wayland python3 native/linux/companion.py --mouse-fixture smoke
unshare -Urn env GDK_BACKEND=wayland python3 native/linux/mouse_acceptance.py
```

The cooperating fixture opens two windows with the same title. The second window is labeled **Second window · excluded**. Use **Stop** in the review panel or **Stop fixture control** in the target. Mouse, scroll or key activity received by either fixture also revokes control. GNOME session lock or loss of the lock service revokes control. Closing the review panel closes the fixture session.

Additional Phase 5 Linux verification adapters run without modifying desktop pointer behavior:

```sh
python3 native/linux/mouse_semantic.py --smoke
bash native/linux/gnome/smoke.sh
# With wlroots 0.19 headers/libs and PHASE5_BUILD pointing outside sources:
bash native/linux/build_mouse_workspace.sh
unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/mouse_workspace.py --smoke
unshare -Urn env GDK_BACKEND=wayland python3 -X faulthandler native/linux/mouse_workspace.py --acceptance --trials 100
```

`mouse_semantic.py` exercises consented AT-SPI tab selection, word selection, and bounded vertical scroll (plus scroll edge) against a disposable GTK child. `gnome/smoke.sh` verifies the read-only GNOME Shell observer extension (PID check, hit test, resize, same-title focus revocation) in a disposable headless GNOME Shell profile. `mouse_workspace.py` dispatches real `wl_pointer` events inside a private headless wlroots 0.19 compositor with zero host input or listening socket, rendered via `GdkPixbuf`. `mouse_portal.py` is an opt-in diagnostic that verifies RemoteDesktop/EIS permission negotiation without sending input.

Guide mode shows a pointer hint. Choose Desktop Control below to send input to regular GNOME Wayland windows.

### Real pointer gestures in the private Wayland workspace

With wlroots 0.19 development files and the Wayland protocol tools installed, build and open the workspace from the project directory.

```sh
sh native/linux/build_mouse_workspace.sh
GDK_BACKEND=wayland python3 native/linux/companion.py --mouse-workspace review
```

Enable control for the left window, enter one command, review the marked target, and approve it. The preview shows the assistant cursor. Try **Move to the info icon**, **Click the Appearance tab**, **Double-click the word Example**, **Right-click the gesture pad**, **Middle-click the gesture pad**, or **Drag the handle to the drop zone**. Scroll **up**, **down**, **left**, or **right** with commands such as **Scroll right a little in this list**. After right-clicking the gesture pad, enter **Click Inspect sample** and approve again to choose the context action. The pad displays the result of the action, middle click, or drop. These gestures run in the disposable windows inside the workspace.

### Desktop pointer and keyboard control on GNOME Wayland (opt-in)

The `RemoteDesktop` portal and `libei` send mouse and keyboard events to the normal GNOME desktop. Use `--floating` for the top bar and desktop marker or omit it for an in-panel target preview.

```sh
python3 native/linux/companion.py --desktop-control --floating --gemini
# Offline commands and local target recognition
python3 native/linux/companion.py --desktop-control --floating
```

1. Click **Control** and select the relevant monitor in GNOME’s picker. Gemini mode first shows what the provider receives and uses the Gemini key stored in Secret Service. The GNOME grant lasts ten minutes.
2. Type a request or confirm an **F8** voice transcript. Try `Could you look up the moons of Mars in a fresh tab?`, `Open Files`, or `Show me where the Bluetooth switch is`. Gemini understands natural-language tasks and can use recent instructions for follow-ups. Offline mode accepts commands such as `click the search field and type hello world`.
3. **Guide** points out a target for you. **Review** holds its marker until you approve the action. **Auto** runs ordinary steps and still asks for approval for app launches, sensitive steps, or keyboard actions that require review. Each step uses the current screen. Choose **Deliberate**, **Balanced**, or **Fast** to control cursor movement.
4. **Pause** can hold a task before its next action. During input, it interrupts the task so you can check the outcome. **Cancel** ends the task and keeps the grant. **Stop** or **Escape** with the companion focused ends the grant and releases held input.

GNOME delivers input through a virtual pointer. The companion rechecks the target and checks focus where GNOME exposes it. Press **Alt+Tab** if asked to focus the target within 15 seconds. The companion can launch installed graphical apps and tries to return focus to a previously observed window. Automatic focus transfer and global physical takeover depend on the compositor. The keyboard adapter currently uses a US ASCII keymap.

#### Phase 6 · App launch and dynamic requests

In Desktop Control, try `Open Files and search for invoices`. Approve opening Files and searching its indexed locations. Once SkyDive verifies the results window, enter `Open the first matching folder` and review the folder it found. Follow-ups stay tied to the confirmed window. Other apps use fresh AT-SPI controls and masked screenshots where the platform provides usable evidence. See the [Phase 6 workflow and verification](docs/PHASE_6.md).

With Gemini, try `Open Settings, check whether Bluetooth is on, and turn it on only if it is off`. SkyDive uses the current window and the verified results of earlier actions to decide what to do next. When an action opens another app, review the newly confirmed window before continuing.

### Control GNOME Text Editor on Wayland

Open a document in GNOME Text Editor, then launch the companion with editor control enabled.

```sh
GDK_BACKEND=wayland python3 native/linux/companion.py --app-control
```

1. Choose **Editor control**, select the open window, then choose **Enable control**.
2. Enter **Click Document Properties**, **Click Main Menu**, **Double-click the word Example**, **Scroll down a little**, or **Scroll up a little**. The editor uses AT-SPI to select the word or open the requested popover. Enter also submits a reviewed F8 transcript. Word selection requires one matching word in the document and a visible text range.
3. Review the target marked on the window map and choose **Approve once**. Return focus to that editor window before the approval expires. For word selection, keep focus in the text view and preserve its current caret position.
4. Read the result in the companion. **Stop control**, Escape while the panel is focused, session lock, and approval expiry cancel pending work.

The window map shows the target’s accessible position in the editor. Supported operations use the editor’s accessibility objects. Other editor buttons and tab switching remain in Guide mode. The installed editor must expose AT-SPI objects and the GNOME session must report an unlocked state.

### Follow a moving target

1. Type a visible label such as `Find Settings` and click **Follow**. Select one source in the system picker. Native Wayland uses a window preview. With `--floating`, sharing a matched monitor draws click-through brackets around the target. Keep the target clear of the panel, which stays masked in Follow mode.
2. Scroll or move the target. The panel compares masked frames locally and clears stale hints. After the image settles it searches again and checks the proposed position against another fresh frame. Missing or ambiguous targets wait for another change. Press Enter to request a fresh lookup or change the target.
3. **Pause** cancels the worker, clears the hint and suspends analysis while the selected source stays shared. **Resume** waits for new frames. Stop or Escape ends sharing. The original 90-second sharing deadline includes pauses.

Offline vision is the default. With `--nvidia`, the Follow dialog explains automatic uploads. Local accessibility matching runs where authorized, then local OCR and shape recognition. For an unresolved target or symbol, NVIDIA may receive the question and the full masked source. Automatic lookups use the first selected model and one request each, limited to two automatic requests per rolling minute across workers. Explicit searches have their usual separate request budget. At the limit, the next change or an explicit search can trigger a fresh attempt. The optional Ollama adapter receives masked images for repeated lookups on its configured local endpoint.

Use `python3 native/linux/follow_smoke.py` and add `--floating` to exercise both surfaces with offline synthetic frames. Use `--portal` for the native picker test and choose **Orion Follow**. Use `--seconds 7200` for two hours of repeated generated sessions on a test display.

### Phase 2.5 · Gemini visual guidance

For Linux floating guidance launch `python3 native/linux/companion.py --floating --gemini`. Omit `--floating` for Wayland preview. Launch without any cloud flag for offline vision. Enter a request and choose Find. Confirm the provider and source once. The gear button selects a provider while sharing is stopped. The next Find asks for that provider’s consent. In the Gemini consent dialog choose Auto or a pinned model. Auto starts with Gemini 3.5 Flash Lite and can try 3.6 Flash or 3.5 Flash when the previous model is cooling down or temporarily unavailable. Select a specific model at launch with `--gemini gemini-3.5-flash-lite`. Use `--gemini-key store` or `--gemini-key clear` to manage the separate Secret Service entry.

Authorized accessibility and local vision run first. Only unresolved searches may send a masked image and question to Google. A manual search permits two transmissions total, including any failover or precision crop for a target under 11 source pixels on its shortest edge. Larger targets use the first valid box and the same fresh-frame recheck. Follow permits one per automatic search and two per rolling minute. Stop and permission loss end the session. There is no automatic switch to another company. If a provider fails, select a different one by relaunching with its flag.

The following commands use live Google API quota and generated content. The sample measures six direct calls to the locator with no local fallback. The worker check requires a Gemini result to pass. The label benchmark captures Zenity and Xmessage with generated content on an isolated Xvfb display. Add `--full` to expand it from eight to 40 cases. Omitting `--sample` from the synthetic benchmark requests 500 cases and can incur substantial costs.

```sh
python3 native/linux/benchmark_recognition.py --gemini --sample
python3 native/linux/gemini_worker_check.py
python3 native/linux/benchmark_labels.py --gemini
```

### Groq visual guidance (experimental)

Use `python3 native/linux/companion.py --floating --groq` for Groq Qwen 3.8 27B. Set or replace the Linux keyring entry with `python3 native/linux/companion.py --groq-key store`. Use `--groq-key clear` to forget it. Find and Follow check local recognition first and only send unresolved requests to Groq after consent. No switch to NVIDIA occurs. Check the marker before acting.

Run `python3 native/linux/benchmark_recognition.py --groq --sample` to send six generated images directly to Groq without local fallback. Allow about two minutes for pacing. Quota errors stop the run.

### Phase 3 · NVIDIA visual guidance

On Linux install `gir1.2-secret-1` and a working Secret Service keyring in addition to the GTK and capture dependencies above. Start from this directory.

```sh
python3 native/linux/companion.py --floating --nvidia
```

1. Type “Find the cross button” or “Find the search field” and press **Find**.
2. The consent dialog uses your saved Linux keyring entry automatically. Select the new-key option only to store or replace a key. NVIDIA Find offers 15 minutes of sharing by default. Uncheck that option for 90 seconds.
3. Choose a non-sensitive window or monitor in the system picker. When local accessibility matching cannot resolve a search, NVIDIA receives a masked PNG and your question. The panel displays the responding model. The assistant only draws hints. Stop ends the session. Previously sent requests may still finish.
4. To remove the local key run `python3 native/linux/companion.py --nvidia-key clear`. Revoke compromised keys separately in the NVIDIA API key dashboard.

Gemini, NVIDIA and Groq are separate opt-in providers. Manual Find checks supported icon shapes locally before contacting NVIDIA. For other requests it uses [Nemotron 3.5 Super VL](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b) after authorized accessibility checks. Each Find uses up to two requests including a possible precision crop or overlapping detail tiles. A quota, network or temporary service failure can fall back to local recognition, shown as Offline vision. Authentication errors, blocked replies and ambiguous matches stop the lookup. Follow tries local vision first to limit repeated uploads. Launch without provider flags to remain offline. Use `python3 native/linux/companion.py --nvidia-key store` to rotate the key through a hidden prompt.

To run the optional three-question synthetic test with the saved key, use `python3 native/linux/nvidia_check.py --model nvidia/nemotron-3.5-super-vl-120b-a12b`. This uses live API quota. Pass `--prompt-key` to use an unsaved key for this test. Add `--dense` to measure four small controls in a full-HD fixture. Use `--labels` for two rounds of five synthetic requests with small text and repeated buttons. These fixtures report pixel distance from known target centers. To exercise the actual search worker with a generated stream and saved key, run `python3 native/linux/vision_smoke.py --floating --nvidia`. This optional check uses API quota. Run `python3 native/linux/vision_smoke.py --floating --obstructed` for the offline simulated covered-label and timeout tests.

### Sprint 4 · Accessibility-assisted guidance

On a matched monitor share in floating mode, Find can use Linux AT-SPI to locate a named visible button, tab, menu item, checkbox, input field, dropdown, link or label. For example, try “Find Apply button”. The local adapter checks the accessible role, bounds and a matching visible label in the selected image. The panel identifies successful matches as AT-SPI. It falls back to the selected recognition provider when scope, visibility or matching is uncertain. By default, window shares and unmatched monitor geometries use visual recognition. AT-SPI reads control metadata locally without sending it to NVIDIA. Controls with no readable label, including icons or empty inputs, may still require visual recognition.

### Opt-in window pairing

Launch with `python3 native/linux/companion.py --floating --pair-window`. Add `--nvidia` for cloud fallback. Enter the exact visible window title when prompted, then select that window in the window-only system picker. The separate pairing grant covers the first search only. Choose **Visual only** to skip it. End sharing and start another session to pair again.

The assistant checks the title in the top of the masked frame, requires a unique accessible top-level window with the same title and logical dimensions (proportional pixel scaling is supported), and checks the control label locally. A different title, hidden title bar, scaling mismatch or uncertain control falls back to visual recognition. A window result appears in the preview. Pairing relies on the local user's choice and visual evidence. The portal provides no authenticated AT-SPI identifier. The result is suitable only for guidance.

Run `python3 native/linux/window_smoke.py --render` for two disposable GTK windows with a locally rendered frame. Omit `--render` and choose the Orion window for the portal check.

### Find something on screen

1. Type `Where is the Settings button?` or a visible text label, then click **Find**. Enter also starts a search unless the text matches a built-in location command. Use Find for literal labels like “Center”.
2. In the system picker, choose one window or monitor. To see a marker directly on the desktop, use floating mode and share a monitor. For window shares, native Wayland or ambiguous display coordinates, look for the marker on the snapshot in the panel.
3. While the colored sharing indicator is visible, press Enter with another question to reuse the chosen source. New input submitted this way cancels the previous lookup. Each search processes a current frame and rechecks the target against a subsequent frame. The monitor pointer lasts about three seconds. The snapshot is a still of the last validated match.
During monitor capture, the floating panel briefly becomes transparent while staying in its current position. It returns while recognition runs. The fresh-frame check only conceals it if the verification patch overlaps the panel or the source geometry is unknown. If a verified target would be covered, the floating panel moves to a nearby clear position. If no unobstructed position is available, the marked preview remains available. A stalled clean frame restores the interface within the 1.8-second watchdog.

4. Click the square Stop button or use Escape with the panel focused. Collapsing, dragging or quitting also ends sharing. The timer starts with the first frame. NVIDIA Find uses the duration shown at confirmation. Other modes expire after 90 seconds. After a miss or temporary service failure, edit the selected query and press Enter to reuse the current stream. Stop, expiration or loss of access requires a new selection. For similar labels try a longer visible phrase.

The Linux capture worker keeps up to 3840×2160 pixels in either orientation with a maximum edge of 4096 pixels. Larger supported frames are scaled proportionally. Rebuild the Rust helper after updating with `cargo build --release --locked -p guide-coordinator`. Older binaries reject larger inputs. Find discards samples with missing or stale timestamps. If the portal restarts, the source resizes or the stream stalls, select the source again.

### Follow-up commands during sharing

After a target is found, type one of these into the same command bar and press Enter.

- `Find it again` searches the current screen for the last verified target.
- `Find Save As below it` uses the last verified named target as the reference and searches the current screen.
- `What did you find?` recaps your last verified request in the status bar.

Follow-ups use the current share and its provider authorization. If the reference is missing or ambiguous, name it explicitly. The app keeps this context in memory for the share. Stop, share expiry and permission loss clear it. Pausing Follow clears the conversational reference.

### Explain the shared screen with Gemini

With `--gemini`, try `What does that button do?` after Find, or ask `Explain Export`, `What does this error mean?` or `Describe this screen`. Gemini uses the current masked frame. For “that button”, the app checks that the previously verified control is still visible. Explanations are plain text and appear in the panel. If the target changed, find it again first.

Try `Could you point to that one again?`, `How about Downloads?` or `Now show me Save As below it` for follow-up searches. A named follow-up starts a fresh lookup. Reference phrases are resolved within the current share.

Run the Phase 3 live checks with the saved Gemini key. They send generated pixels and use API quota.

```sh
python3 native/linux/phase3_live.py
python3 native/linux/vision_smoke.py --gemini-explain
python3 native/linux/vision_smoke.py --floating --gemini-explain
```

### Offline recognition

| Example | What the pointer looks for |
|---|---|
| `Find the search field` | An outlined field around, to the right of or below a matching label. A magnifier inside an otherwise unlabeled field can also identify it. |
| `Find the rightmost close icon` | The farthest matching cross to the right. Use `cross button` for a single cross. |
| `Find Save below Settings` | The nearest matching label below a unique Settings label in the same column. |
| `Find Export left of Preview` | The closest matching label to the left in the same row. |
| `Find Open folder menu item` | The visible phrase on an open menu. Open it first. |

Local shape matching covers close, add, search, play, check and four navigation directions. Use `back icon`, `forward icon`, `up arrow` or `down arrow`. Relative queries also support above, near, beside, leftmost, topmost and bottommost. Near ties can require a more specific query. The visual matcher cannot establish whether a control is enabled or editable. It can confuse similar shapes and text. Borderless fields and custom artwork may require NVIDIA. Manual NVIDIA Find still uses the selected cloud provider after authorized accessibility checks.

Run `python3 native/linux/benchmark_recognition.py` for 500 generated offline cases. The benchmark and Linux recognition tests additionally use DejaVu Sans, the system Adwaita symbolic icons and librsvg introspection (`fonts-dejavu-core adwaita-icon-theme gir1.2-rsvg-2.0` on Ubuntu). Use `--seed 731945` for a second layout set. Only add `--nvidia --sample` to send one generated case per category to NVIDIA using your stored key. Retries and refinement can incur charges. Omitting `--sample` in NVIDIA mode sends the full benchmark.

OCR uses Tesseract's English recognition model with sparse text detection. For larger forms the first pass adjusts contrast to reduce interference from shaded control borders. On a miss it tries the original grayscale image, then enhanced and enlarged pixels within the same pixel budget. Button queries can also suppress mid-tone outlines before enlargement. All attempts share one OCR deadline. Try `Find the text Hidden Orion` or `Find the Reconcile totals button`. It matches an unambiguous phrase on one line. Small text, icon-only targets, low contrast, scrolling and duplicate matches can defeat recognition. Try a window share for better effective resolution. For the optional vision adapter, choose a locally installed, image-capable model on a trusted Ollama instance.

```sh
python3 native/linux/companion.py --floating --ollama YOUR_LOCAL_MODEL
```

The Ollama option sends the question and a masked PNG to `127.0.0.1:11434/api/chat` on each inference attempt. The server controls further processing and retention. Use offline OCR if the server or model routes requests externally. A visual model can misplace hints. The adapter accepts only a single normalized point or a missing-target response. See the [Ollama chat interface](https://docs.ollama.com/api/chat).

To hide sensitive regions before processing, repeat `--mask LEFT,TOP,RIGHT,BOTTOM` with percentages of the selected source. For example, `--mask 0,0,100,10` blacks out the top tenth. User masks apply before resizing and again before recognition. The panel hides during monitor capture so the target beneath it can be visible. Choose a window to limit exposure and avoid sharing the assistant itself. Masks are fixed in source coordinates, so stop and reselect if content moves.

### Reliability checks and usage

- Run `python3 apps/companion/quota.py` to inspect the companion’s per-model attempts, provider-reported tokens, quota responses and cooldowns. The local SQLite file lives under `$XDG_STATE_HOME/desktop-assistant/usage.sqlite3` or `~/.local/state/desktop-assistant/usage.sqlite3`. Counts span local key changes. This is an estimate of usage. Billing records remain with the provider.
- The companion honors numeric retry delays up to one day. The default cooldown is 60 seconds after a quota response and five seconds after a busy response. The bundled NVIDIA benchmarks use the local meter.
- Run `python3 apps/companion/endurance.py --seconds 180` for a coordinator recovery exercise. Use 28800 seconds for an eight-hour coordinator run.
- With Xvfb, xauth, Xmessage, Zenity, the 9x15 X font and Pillow XCB support installed, run `python3 native/linux/benchmark_labels.py` for 100 offline label lookups in isolated dialogs. The benchmark expects the tested English GTK layout and stops if it cannot establish label rows.
- After a stream interruption, the assistant restores the previous query if the field is empty. Press Enter to choose a source again.

Run `python3 native/linux/vision_smoke.py --floating --repeat-100` for 100 real Enter events over four synthetic shares. Run `python3 native/linux/benchmark_controls.py` for the 100-control check with a median below 200 ms, at least 95 hits and no misplaced hints. Use `python3 native/linux/nvidia_check.py --toolbar` for twelve additional simulated icon queries using live NVIDIA quota. The benchmark uses the normal request meter.

Use `python3 -u apps/companion/endurance.py --seconds 28800` with the release coordinator and `python3 -u native/linux/soak_capture.py --seconds 28800` on an isolated GTK display for the separate eight-hour checks. The mixed test rotates three generated frame sizes, exercises worker termination, cancellation and mocked provider recovery, and samples RSS and descriptor counts every ten sessions. It requires p95 local Stop below 100 ms, no steady rise across four post-warmup RSS medians, growth below 8 MiB and no more than four additional descriptors after warmup. A progress line alone never passes either gate.

Run `python3 native/linux/soak_capture.py --sessions 100` for repeated synthetic capture, OCR worker, cancellation and cleanup checks. It reports Stop latency and sampled RSS. Run `python3 native/linux/nvidia_check.py --icons --model nvidia/nemotron-3.5-super-vl-120b-a12b` for eight generated unlabeled GTK icons. This optional test uses API quota.

Run `python3 native/linux/benchmark_controls.py` in your desktop session for the 100-target offline GTK control benchmark. It renders generated forms locally in light and dark themes and records correctness and latency. It requires no screen share or cloud provider.

### Linux capture checks

Run `python3 -m unittest discover -s native/linux` for offline frame handling and synthetic OCR. Run `python3 native/linux/portal_obstruction.py` from a composited GNOME XWayland session to check real overlay obstruction. Choose the monitor containing the test panel. This test processes that monitor locally with OCR and records no images. It checks for a pointer inside a generated label and a panel clear of the label. Cancelling or sharing a window leaves this check incomplete.

### Interface preferences

The Linux panel stores its manual position and reduced-motion setting in `$XDG_CONFIG_HOME/desktop-assistant/interface.json` (default `~/.config/desktop-assistant/interface.json`). Wayland preview placement stays under the compositor. Invalid preferences fall back to defaults. The status text is available in full through its tooltip when truncated.

### Controls

| Control | Behavior |
|---|---|
| Orb | Collapse or reopen. Collapsing ends the current guide. |
| Dotted grip | Drag the expanded panel. The floating position is saved locally and clamped to available monitors on restart. |
| Center, Top right, Tour | Play a single marker or trace four corners and center. |
| Type and press Enter | Try `point to the bottom left`, `center`, `35, 60` or `tour`. Both coordinates are percentages from 0 to 99 measured from the top left of the work area. |
| Stop square or Escape | Clear the active pointer. Escape toggles the panel when idle. Keyboard commands require focus. |
| Pause icon | Toggle reduced motion. The initial setting follows GTK animations. |
| Close or Ctrl+Q | Quit the panel. Launch the same mode again to raise it in a session with D-Bus. |

The ring center and arrow tip mark the requested position. A single guide expires after three seconds. The actual mouse remains under user control. Desktop mode requires a composited X display. Without transparency the panel uses the preview. Use the preview command if XWayland is unavailable.

## Project documents

| Start here | Contents |
|---|---|
| [Standalone research context](docs/RESEARCH.md) | Skydive architecture, package comparisons, source links, inferred behavior, limitations, feasibility and detailed native evidence |
| [Implementation plan](IMPLEMENTATION.md) | Project structure, responsibilities, message design, milestones, acceptance tests and release gates |
| [Agent instructions](AGENTS.md) | Workflow and invariants for coding agents |
| [Contribution guide](CONTRIBUTING.md) | Commands, fixture requirements and review evidence |
| [Security model](SECURITY.md) | Boundaries, failure behavior, sensitive data and incident handling |

## Run the simulator

Use rustup with the pinned Rust 1.93.1 toolchain and a native linker. Linux needs a C toolchain, Windows needs MSVC C++ Build Tools with the Windows SDK, and macOS needs Xcode Command Line Tools. Run from the directory containing Cargo.toml.

```sh
cargo run --locked -p simulator
cargo test --workspace --locked
```

Expected simulator output follows.

```text
Guide showed Bold. Text stayed regular.
Simulated consent granted. A fresh observation confirmed bold text.
Stop rejected the late edit. Final fixture state is bold.
```

The workspace has only local Rust dependencies. With the toolchain installed, the simulation runs offline. Its editor, input and consent are simulated in one process. It needs no model key, real screen or operating-system permissions.

## Current scope

The GTK 3 shell is the first Linux UI implementation. A portable Python module handles local text intents, validated points and time-based playback. Native window placement, Cairo painting and input-transparent windows stay in the Linux layer. The current vision worker returns normalized points. The Linux shell uses the release Rust coordinator when installed. Windows and macOS can consume the same guide data with native renderers.

The Linux panel and Rust simulator run independently. The panel uses the ScreenCast portal, GStreamer, a replaceable locator worker and visual guidance with optional voice input and readout. Desktop input, native Windows and macOS shells and installers are future milestones. Use the Linux and simulator checks in [CONTRIBUTING.md](CONTRIBUTING.md).

The working name is provisional. Apache-2.0 is proposed for original code. Project-owner license selection and a private reporting contact are pending before publication. No application packages, third-party artwork or upstream implementation sources are bundled.
