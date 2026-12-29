# Shared Rust code

Follow the project instructions. Keep this layer deterministic, platform-independent and testable with a fake clock and scripted provider. Keep OS calls, networking, stored secrets and frontend dependencies in their owning adapters.

- The simulator's observation is a process-local, single-use identity. A newer observation invalidates earlier replies. An old reply must leave the new pending observation intact.
- Use distinct types for capture coordinates, logical points, device pixels and normalized positions. Reject out-of-range proposals before transforms.
- Model permission, input state, work, microphone and transport independently. Keep transitions exhaustive. Prefer typed rejections to string matching or panics.
- In production IPC, keep authoritative grants outside serialized model output. Do not hold a shared lock across a network request or a blocking OS call. Preserve a point where cancellation serializes against dispatch.
- Add deterministic regression coverage for the changed transition, including prior state, event, result and number of effects. Exercise duplicate, reordered and delayed responses where timing matters.

Run `cargo test --locked -p assistant-session` and `cargo run --locked -p simulator` from the workspace root. When changing the lockfile, review new transitive dependencies and explain their purpose.
