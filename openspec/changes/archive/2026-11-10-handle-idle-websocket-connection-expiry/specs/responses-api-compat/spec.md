## ADDED Requirements

### Requirement: Explicit idle socket expiry preserves verified client history
An idle bridge receiving `websocket_connection_limit_reached` MUST remember bounded expiry evidence scoped to its API key, durable session, serving account, response id, input fingerprint, and pending-tool manifest. A later client-unanchored full resend matching that evidence and proving complete prior output or exact tool-manifest settlement MUST be dispatched intact to the same account without injecting or trimming against the expired anchor.

#### Scenario: Native tool history continues after hourly expiry
- **GIVEN** a completed tool response and an idle socket that explicitly expires
- **WHEN** a native or public HTTP request resends the stored input prefix, prior tool call, and matching output
- **THEN** it completes without an intermediate stale-anchor 502
- **AND** the full input, including reasoning and developer messages, reaches the original owner unchanged

### Requirement: Connection expiry never authorizes incomplete or cross-account replay
Expiry evidence MUST NOT remove client-supplied anchors, authorize delta-only or mismatched-prefix replay, bypass unknown or incomplete tool manifests, or cross accounts. An expiry event while requests are pending MUST preserve existing terminal handling. Relaxed developer-prefix classification MUST apply only to the owner-scoped expiry proof and MUST NOT change ordinary cross-account replay proofs.

#### Scenario: Expired delta cannot silently become a fresh conversation
- **GIVEN** an expired socket and a request that lacks the proven complete history
- **WHEN** it is routed
- **THEN** the expiry path does not strip its continuation or authorize unanchored replay

#### Scenario: Explicit anchors and active responses remain authoritative
- **GIVEN** a client-supplied anchor or a response still pending on the socket
- **WHEN** a connection-limit event is observed
- **THEN** existing ownership, settlement, and error contracts remain in force
