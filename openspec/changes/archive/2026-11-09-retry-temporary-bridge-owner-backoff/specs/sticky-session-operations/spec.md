## ADDED Requirements

### Requirement: Bridge creation waits for temporary owner backoff
Bridge creation for a required continuity owner returning `hard_affinity_saturated` with message `No available accounts` MUST retry the same owner for at most 35 seconds, bounded by the request budget. It MUST release failed-selection leases before waiting through the service scheduler. Exhaustion MUST preserve the existing continuity error.

#### Scenario: Active owner recovers after transport-error backoff
- **GIVEN** an anchored continuation on either native or public Responses HTTP routes and an active owner in temporary error backoff
- **WHEN** that same owner recovers within the bounded wait
- **THEN** the request succeeds using that owner and preserves its previous-response anchor

#### Scenario: Owner remains unavailable
- **GIVEN** a required continuity owner that does not recover
- **WHEN** the 35-second recovery window or request budget expires
- **THEN** the request receives the existing continuity error without dispatching to another account

### Requirement: Owner backoff recovery preserves ownership
Temporary-owner recovery MUST NOT switch accounts, remove anchors, or enable fallback. An excluded owner or an owner known to no longer exist MUST NOT earn a recovery wait. Cancellation MUST propagate without upstream dispatch.

#### Scenario: Owner is excluded or deleted
- **GIVEN** a continuation whose required owner is excluded by the caller or known to no longer exist
- **WHEN** bridge creation cannot select the owner
- **THEN** it fails closed immediately without a recovery wait

#### Scenario: Recovery wait is cancelled
- **GIVEN** a continuation waiting for its owner to recover
- **WHEN** its caller cancels the wait
- **THEN** cancellation propagates without opening an upstream connection
