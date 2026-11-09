## ADDED Requirements

### Requirement: Decoded native WebSocket bursts remain byte bounded
Decoded native WebSocket messages MUST have a 32 MiB payload budget and 4096-message cap, charging text, duplicate interpreted payloads, routing metadata, and binary bytes. Draining MUST release charged bytes. Frame delivery MUST give ready consumers a scheduling opportunity. A temporary burst larger than 64 messages within that budget MUST preserve ordered delivery and send acknowledgements.

#### Scenario: Bridge consumes a compressed response burst
- **GIVEN** a native upstream WebSocket emits more than 64 response frames while the consumer pauses briefly
- **WHEN** consumption resumes within the byte and event budgets
- **THEN** every frame arrives in order through response completion without a local receive failure

### Requirement: Native WebSocket backpressure is isolated and diagnosable
A decoded-message queue overflow MUST terminate only that request and release its registration. It MUST remain bounded and MUST NOT penalize the upstream account. Failure logs MUST contain only fixed operation and failure-phase categories, without exception text, headers, tokens, or payloads. Public error messages and replay ownership rules MUST remain unchanged.

#### Scenario: One consumer exceeds its budget
- **GIVEN** a stalled native WebSocket consumer and a healthy sibling sharing the helper
- **WHEN** the stalled consumer exceeds its message or byte budget
- **THEN** only the stalled request fails with a process-local backpressure classification
- **AND** the sibling and helper remain usable

#### Scenario: Receive failure is logged safely
- **WHEN** a native receive failure carries arbitrary exception text
- **THEN** diagnostics record a fixed failure-phase label and omit the exception text
