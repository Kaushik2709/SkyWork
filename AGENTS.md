# Working on Desktop Assistant

Build an original, user-controlled desktop assistant for Linux, Windows and macOS. Start with [README](README.md) for the runnable entry point and [IMPLEMENTATION](IMPLEMENTATION.md) for delivery order. Use the [research document](docs/RESEARCH.md) for historical evidence. The appendix is a lookup resource. Derive the implementation from product requirements and documented platform interfaces.

## Choose a task

1. Follow the user's explicit request first. When asked to continue implementation, find the first incomplete engineering item whose dependencies are met. For the Linux shell, see native/linux/AGENTS.md and the active items in milestone 2. For shared session code follow section 8.
2. Inspect the current code and the closest scoped AGENTS.md. Confirm that the issue still exists. Preserve unrelated edits and existing fixtures.
3. Scope a change to one observable result including its failure behavior. Update the relevant milestone with evidence. Record assumptions and untested platforms.
4. Keep planned modules out of Cargo membership until they build. Keep the simulator runnable without user accounts, desktop permissions, network or downloaded research artifacts.

## Phase completion and delivery order

- Complete each active phase to at least 90% of its defined acceptance criteria, aiming for 100%, before starting the next phase.
- If the current phase or any earlier phase is below 90%, prioritize completing the unfinished work in those phases. Do not start a later phase merely because some earlier features are implemented.
- Measure completion against documented engineering and acceptance criteria with actual implementation and test evidence. Keep recognition accuracy separate from implementation completion. An unverified acceptance criterion remains open.
- Fix regressions in previously completed work before advancing. When blocked on unavailable hardware, permissions, or an external dependency, complete other actionable work in the current or earlier phases and record the blocker. Do not waive the completion threshold without the user's explicit direction.
- Keep the project Linux-first. Evaluate acceptance on the currently supported platform and configurations. Native Windows, macOS, and unavailable Linux display configurations have separate gates when their support is introduced. Record them as unverified in the support matrix. Publication is deferred by the user.

## Invariants

- A fresh session starts with guidance after local selection. Only a local user gesture grants control. Every effect is bound to a live target, grant, instruction and observation.
- A provider proposes. Local policy and the broker decide. No arbitrary shell, JavaScript, remote OS handles or provider-controlled approvals in the action interface.
- Stop and permission loss invalidate pending effects. Keep cancellation independent of inference and capture queues. Release only input held by the assistant.
- Local-only mode must work with networking disabled. Mask before export. Never log actual screen, audio, text, clipboard contents, credentials or authentication headers.
- Keep adapters capability-based. Show an explicit degraded state when a platform cannot enforce scope. Keep graphics accessible and visually original.
- Use documented provider APIs and your own application identity. Keep the research archive optional for builds.

## Verification

Run from this directory with the pinned toolchain.

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo run --locked -p simulator
cargo build --workspace --release --locked
```

Run the checks relevant to the change. For native code, include OS, architecture, permissions and the exact scenario exercised. State explicitly which checks ran locally and which still require hardware. Passing shared tests cannot establish desktop behavior. Update documentation alongside any change to commands, authority or support status.
