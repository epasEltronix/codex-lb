## Why
Upstream explicitly expires idle Responses sockets after about 60 minutes with websocket_connection_limit_reached. The next native HTTP request contains full history (557 input items in the observed failure), but the proxy injects an expired anchor and trims it to five items. A stale-anchor refusal then adds a client-visible 502.

## What Changes
Remember bounded, owner-scoped expiry evidence for idle sockets. On the next client-unanchored request, preserve its full body only after the stored input fingerprint and complete prior output/tool manifest are verified. Keep the same owner and skip all expired-anchor injection/trim paths. Client anchors, delta-only requests, unknown manifests, active responses, and unrelated failures retain existing behavior. Permit ordinary transparent developer messages outside pending tool windows only in this same-owner expiry proof; keep cross-account proofs unchanged.

## Capabilities
### Modified Capabilities
- responses-api-compat: safe full-history continuation after explicit idle socket expiry.

## Impact
HTTP bridge expiry bookkeeping, replay-safety helper, native/public route regressions. No schema or new settings.
