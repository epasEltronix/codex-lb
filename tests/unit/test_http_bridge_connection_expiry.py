from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.core.openai.requests import ResponsesRequest
from app.db.models import HttpBridgeSessionState
from app.modules.proxy._service.http_bridge import connection_expiry as expiry
from app.modules.proxy._service.http_bridge.service_stubs import _fingerprint_input_items
from app.modules.proxy._service.support import _HTTPBridgeSessionKey
from app.modules.proxy.durable_bridge_coordinator import DurableBridgeLookup


@pytest.fixture
def expiry_case():
    prefix = [
        {"type": "additional_tools", "role": "developer", "tools": []},
        {"role": "developer", "content": [{"type": "input_text", "text": "Base instructions"}]},
        {"role": "user", "content": [{"type": "input_text", "text": "Use a tool"}]},
        {"role": "developer", "content": [{"type": "input_text", "text": "Updated instructions"}]},
    ]
    pending = {"call_current": "custom_tool_call"}
    fingerprint = _fingerprint_input_items(prefix)
    key = _HTTPBridgeSessionKey("thread_header", "thread", "api-one")
    bridge = SimpleNamespace(
        key=key,
        account=SimpleNamespace(id="owner"),
        pending_requests=[],
        handoff_in_progress=False,
        unanchored_reservation_id=None,
        durable_session_id="session",
        last_completed_response_id="response",
        last_completed_response_account_id="owner",
        last_completed_input_count=len(prefix),
        last_completed_input_prefix_fingerprint=fingerprint,
        last_pending_tool_calls=pending,
        request_model="gpt-5.1",
        closed=False,
        upstream_control=SimpleNamespace(reconnect_requested=False),
    )
    lookup = DurableBridgeLookup(
        session_id="session",
        canonical_kind="thread_header",
        canonical_key="thread",
        api_key_scope="api-one",
        account_id="owner",
        owner_instance_id="instance",
        owner_epoch=1,
        lease_expires_at=None,
        state=HttpBridgeSessionState.ACTIVE,
        latest_turn_state="turn",
        latest_response_id="response",
        latest_input_item_count=len(prefix),
        latest_input_full_fingerprint=fingerprint,
        latest_pending_tool_calls=pending,
    )
    payload = ResponsesRequest(
        model="gpt-5.1",
        instructions="",
        input=[
            *prefix,
            {"type": "reasoning", "id": "rs", "encrypted_content": "opaque", "summary": []},
            {"type": "custom_tool_call", "call_id": "call_current", "name": "shell", "input": "pwd"},
            {"type": "custom_tool_call_output", "call_id": "call_current", "output": "/workshop"},
        ],
    )
    service = SimpleNamespace()
    event = {"type": "error", "error": {"code": "websocket_connection_limit_reached"}}
    return SimpleNamespace(service=service, bridge=bridge, lookup=lookup, payload=payload, key=key, event=event)


@pytest.mark.parametrize(
    "variation",
    [
        "valid",
        "delta",
        "explicit_anchor",
        "conversation",
        "owner",
        "scope",
        "session",
        "anchor",
        "fingerprint",
        "count",
        "unknown_manifest",
        "extra_manifest_call",
        "missing_output",
        "missing_call",
        "duplicate_output",
        "unknown_developer_field",
        "no_expiry",
    ],
)
def test_expiry_proof_preserves_only_complete_owner_scoped_history(expiry_case, variation):
    c = expiry_case
    if variation != "no_expiry":
        expiry._remember_idle_connection_expiry(c.service, c.bridge, "error", c.event)
    payload, lookup, key = c.payload, c.lookup, c.key
    if variation == "delta":
        payload = payload.model_copy(update={"input": payload.input[-1:]})
    elif variation == "explicit_anchor":
        payload = payload.model_copy(update={"previous_response_id": "response"})
    elif variation == "conversation":
        payload = payload.model_copy(update={"conversation": "conversation"})
    elif variation in {"owner", "session", "anchor", "fingerprint", "count", "unknown_manifest", "extra_manifest_call"}:
        updates = {
            "owner": {"account_id": "other"},
            "session": {"session_id": "other"},
            "anchor": {"latest_response_id": "other"},
            "fingerprint": {"latest_input_full_fingerprint": "other"},
            "count": {"latest_input_item_count": 1},
            "unknown_manifest": {"latest_pending_tool_calls": None},
            "extra_manifest_call": {
                "latest_pending_tool_calls": {**lookup.latest_pending_tool_calls, "omitted": "custom_tool_call"}
            },
        }
        lookup = replace(lookup, **updates[variation])
    elif variation == "scope":
        key = _HTTPBridgeSessionKey("thread_header", "thread", "api-two")
    elif variation in {"missing_output", "missing_call", "duplicate_output", "unknown_developer_field"}:
        items = list(payload.input)
        if variation == "missing_output":
            items.pop()
        elif variation == "missing_call":
            items.pop(-2)
        elif variation == "duplicate_output":
            items.append(items[-1])
        else:
            items[3] = {**items[3], "unknown_instruction_control": True}
        payload = payload.model_copy(update={"input": items})
    assert expiry._preserve_expired_owner_full_resend(c.service, payload, lookup, key) is (variation == "valid")


@pytest.mark.parametrize(
    "blocker", ["pending", "handoff", "reservation", "unknown_session", "foreign_anchor", "other_error"]
)
def test_expiry_does_not_retire_pending_or_unrelated_connections(expiry_case, blocker):
    c = expiry_case
    if blocker == "pending":
        c.bridge.pending_requests = [object()]
    elif blocker == "handoff":
        c.bridge.handoff_in_progress = True
    elif blocker == "reservation":
        c.bridge.unanchored_reservation_id = "reserved"
    elif blocker == "unknown_session":
        c.bridge.durable_session_id = None
    elif blocker == "foreign_anchor":
        c.bridge.last_completed_response_account_id = "other"
    else:
        c.event["error"]["code"] = "server_is_overloaded"
    expiry._remember_idle_connection_expiry(c.service, c.bridge, "error", c.event)
    assert not getattr(c.service, "_http_bridge_expired_anchors", None)
    assert not c.bridge.closed
    assert not c.bridge.upstream_control.reconnect_requested


def test_expiry_evidence_is_bounded(expiry_case, monkeypatch):
    c = expiry_case
    monkeypatch.setattr(expiry, "_MAX_EXPIRED_ANCHORS", 2)
    for i in range(3):
        c.bridge.last_completed_response_id = f"response-{i}"
        expiry._remember_idle_connection_expiry(c.service, c.bridge, "error", c.event)
    assert list(c.service._http_bridge_expired_anchors) == [("api-one", "response-1"), ("api-one", "response-2")]
