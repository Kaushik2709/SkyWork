# Native platform boundaries

Read the platform instructions before implementing a new adapter. Preserve the shared session contract. Native code supplies trusted observations about current OS state. Implement capture and guide mode before input.

## Contract

- Return independent availability, grant and reason information for screen, selected-window capture, pointer, keyboard, semantic actions, overlay, interruption, mic and shortcut. Distinguish unsupported, user cancellation, temporary failure and denial.
- Probe without prompts. Request access only from a user-facing flow. Bind permissions to a visible scope. Recheck after lock, resume, display changes, profile change or revocation.
- Return monotonically identified observations with geometry, transform and capture time. Hold a buffer only for the duration permitted by its owner. Mask before encoding, network or diagnostic capture.
- Resolve a fresh target immediately before input. Handle sensitive or uncertain targets by pausing. Guard all operations with cancellation and the locally granted scope. Track assistant-held keys/buttons independently.
- Keep Stop reachable when rendering or inference stalls. On teardown release held input, close streams, detach hooks and discard pending tasks. Exercise teardown twice.

## Native evidence

Use a disposable editor, synthetic text and a known expected result. Prove rejection paths for denied access, focus loss, physical takeover, stale geometry and worker disconnect. Record build IDs, backend, architecture and results without personal media. Run the shared simulator and each affected native test suite. Cross-compilation counts as build evidence only.
