"""Tests for the narrow Home Assistant Assist request/response bridge."""

from __future__ import annotations

import asyncio

from plugins.ha_assist_bridge.bridge import handle_assist_query


def test_assist_query_preserves_correlation_and_returns_spoken_text() -> None:
    """A valid HA request should receive one correlated assist response."""

    async def handler(payload: dict) -> dict:
        assert payload["text"] == "Hallo Hermes"
        return {"ok": True, "text": "Hallo terug"}

    response = asyncio.run(
        handle_assist_query(
            {"id": "request-1", "text": "Hallo Hermes", "type": "assist_query", "conversation_id": "conversation-1", "language": "nl"},
            handler,
        )
    )

    assert response == {
        "id": "request-1",
        "type": "assist_response",
        "ok": True,
        "text": "Hallo terug",
        "conversation_id": "conversation-1",
        "language": "nl",
        "speech": {"plain": {"speech": "Hallo terug"}},
    }


def test_empty_assist_query_returns_a_safe_spoken_error() -> None:
    """A malformed voice turn must resolve instead of making HA wait for timeout."""

    async def handler(_: dict) -> dict:
        raise AssertionError("handler must not be called for empty input")

    response = asyncio.run(handle_assist_query({"type": "assist_query", "text": "  "}, handler))

    assert response["type"] == "assist_response"
    assert response["ok"] is False
    assert response["error"] == "empty assist_query text"
