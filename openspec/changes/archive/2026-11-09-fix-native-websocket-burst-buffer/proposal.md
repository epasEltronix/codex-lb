## Why
The native WebSocket adapter adds a second, 64-message queue after the byte-bounded helper event queue. A healthy upstream stream fails locally when the bridge briefly consumes slower than a burst arrives. The adapter masks this as a generic receive failure and penalizes the serving account.

## What Changes
Apply the existing 4096-event, 32 MiB payload budget to decoded WebSocket messages, give consumers a scheduling opportunity between frames, preserve sibling isolation and send acknowledgements, and classify remaining consumer-backpressure failures as process-local. Log only a fixed failure-phase label.

## Capabilities
### Modified Capabilities
- outbound-http-clients: native WebSocket burst buffering and safe failure diagnostics.

## Impact
Python adapter, transport error classification, local WebSocket and bridge regression tests. No database or runtime setting changes.
