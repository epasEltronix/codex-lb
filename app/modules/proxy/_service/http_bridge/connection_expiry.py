"""Owner-scoped evidence for explicit idle upstream WebSocket expiry."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, cast

from app.core.openai.requests import ResponsesRequest
from app.core.types import JsonValue
from app.modules.proxy._service.http_bridge.helpers import _log_http_bridge_event
from app.modules.proxy._service.http_bridge.service_stubs import (
    _input_prefix_matches_stored_context,
    _websocket_event_error_code,
)
from app.modules.proxy._service.support import _HTTPBridgeSession, _HTTPBridgeSessionKey
from app.modules.proxy.durable_bridge_coordinator import DurableBridgeLookup
from app.modules.proxy.replay_safety import (
    project_responses_input_for_account_neutral_fresh_replay,
    responses_input_suffix_matches_pending_tool_calls,
    responses_input_suffix_retains_prior_output,
)

_MAX_EXPIRED_ANCHORS = 256


@dataclass(frozen=True)
class _ExpiredAnchor:
    session_id: str
    account_id: str
    input_count: int
    fingerprint: str
    pending_calls: tuple[tuple[str, str], ...]


def _remember_idle_connection_expiry(
    service: Any,
    session: _HTTPBridgeSession,
    event_type: str | None,
    payload: dict[str, JsonValue] | None,
) -> None:
    """Called under pending_lock; never abandon an active or reserved request."""
    if (
        event_type != "error"
        or _websocket_event_error_code(event_type, payload) != "websocket_connection_limit_reached"
        or session.pending_requests
        or session.handoff_in_progress
        or getattr(session, "unanchored_reservation_id", None) is not None
        or session.durable_session_id is None
        or session.last_completed_response_id is None
        or session.last_completed_response_account_id != session.account.id
        or session.last_completed_input_count <= 0
        or session.last_completed_input_prefix_fingerprint is None
    ):
        return
    anchors = getattr(service, "_http_bridge_expired_anchors", None)
    if anchors is None:
        anchors = OrderedDict()
        service._http_bridge_expired_anchors = anchors
    anchors[(session.key.api_key_id, session.last_completed_response_id)] = _ExpiredAnchor(
        session.durable_session_id,
        session.account.id,
        session.last_completed_input_count,
        session.last_completed_input_prefix_fingerprint,
        tuple(sorted(session.last_pending_tool_calls.items())),
    )
    while len(anchors) > _MAX_EXPIRED_ANCHORS:
        anchors.popitem(last=False)
    # Refuse new admission on the expired physical socket. Existing close and
    # registry cleanup retain ownership of its resources.
    session.closed = True
    session.upstream_control.reconnect_requested = True
    _log_http_bridge_event(
        "connection_expired_idle",
        session.key,
        account_id=session.account.id,
        model=session.request_model,
        detail="outcome=retain_owner_scoped_expiry_evidence",
    )


def _preserve_expired_owner_full_resend(
    service: Any,
    payload: ResponsesRequest,
    lookup: DurableBridgeLookup,
    key: _HTTPBridgeSessionKey,
) -> bool:
    anchors = getattr(service, "_http_bridge_expired_anchors", None)
    if (
        not anchors
        or key.strength != "hard"
        or payload.previous_response_id is not None
        or payload.conversation
        or not isinstance(payload.input, list)
        or lookup.latest_response_id is None
        or lookup.latest_pending_tool_calls is None
        or lookup.account_id is None
        or lookup.latest_input_item_count is None
        or lookup.latest_input_full_fingerprint is None
    ):
        return False
    expired = anchors.get((key.api_key_id, lookup.latest_response_id))
    if expired != _ExpiredAnchor(
        lookup.session_id,
        lookup.account_id,
        lookup.latest_input_item_count,
        lookup.latest_input_full_fingerprint,
        tuple(sorted(lookup.latest_pending_tool_calls.items())),
    ):
        return False
    if not _input_prefix_matches_stored_context(
        payload.input,
        stored_count=expired.input_count,
        stored_fingerprint=expired.fingerprint,
    ):
        return False
    # Projection is classification-only. The original body (including opaque
    # reasoning, IDs, files and developer messages) stays on its proven owner.
    projected = project_responses_input_for_account_neutral_fresh_replay(
        cast(list[JsonValue], payload.input),
        stored_count=expired.input_count,
    )
    if projected is None:
        return False
    if not (
        responses_input_suffix_retains_prior_output(
            projected.input_items,
            stored_count=projected.stored_prefix_count,
            canonical_lite_developer_index=projected.canonical_lite_developer_index,
            allow_standalone_developer_prefix=True,
        )
        or responses_input_suffix_matches_pending_tool_calls(
            projected.input_items,
            pending_tool_calls=lookup.latest_pending_tool_calls,
            stored_count=projected.stored_prefix_count,
            canonical_lite_developer_index=projected.canonical_lite_developer_index,
            allow_standalone_developer_prefix=True,
        )
    ):
        return False
    _log_http_bridge_event(
        "connection_expired_full_resend_preserved",
        key,
        account_id=lookup.account_id,
        model=payload.model,
        detail="outcome=same_owner_full_history_without_expired_anchor",
        owner_check_applied=True,
    )
    return True
