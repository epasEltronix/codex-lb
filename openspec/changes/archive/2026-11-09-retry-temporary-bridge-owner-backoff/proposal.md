## Why
Three upstream transport failures can temporarily back off an active conversation owner. Bridge creation immediately returns 502 even though reconnect already supports recovery waits.

## What Changes
Retry bridge creation on the same required continuity owner for at most 35 seconds, bounded by the request budget, only for hard-affinity saturation with the generic temporary availability message. Never release ownership or replay across accounts.

## Capabilities
### Modified Capabilities
- sticky-session-operations: bounded same-owner recovery during bridge creation.

## Impact
HTTP bridge creation and route regression tests. No schema or configuration changes.
