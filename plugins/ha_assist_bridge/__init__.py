"""Hermes plugin that receives Home Assistant Assist text over WebSocket."""

from __future__ import annotations

import logging
import os
from typing import Any

from .bridge import AssistBridgeServer

_LOGGER = logging.getLogger(__name__)


def _settings(ctx: Any) -> tuple[str, int, str, str]:
    """Read listener settings and the shared secret without logging it."""
    host = str(ctx.get_config("host", "0.0.0.0"))
    port = int(ctx.get_config("port", 7860))
    path = str(ctx.get_config("path", "/api/hermes/ws"))
    token = os.getenv("HERMES_HA_ASSIST_TOKEN", "").strip()
    return host, port, path, token


async def _respond_with_hermes(ctx: Any, payload: dict[str, Any]) -> dict[str, Any]:
    """Produce a concise response through Hermes' supported plugin LLM facade.

    This intentionally does not create a parallel local STT/TTS stack: Home
    Assistant owns audio, wake-word handling, and speech synthesis.
    """
    language = str(payload.get("language") or "en")
    text = str(payload.get("text") or "").strip()
    result = await ctx.llm.acomplete(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Hermes responding through Home Assistant Assist. "
                    "Answer naturally and briefly for speech synthesis. "
                    "Use the same language as the user."
                ),
            },
            {"role": "user", "content": f"Language: {language}\nUser request: {text}"},
        ],
        max_tokens=512,
        temperature=0.2,
        purpose="ha_assist_bridge.response",
    )
    return {"ok": True, "text": (result.text or "").strip()}


def register(ctx: Any) -> None:
    """Register the minimal authenticated Home Assistant Assist bridge."""
    try:
        host, port, path, token = _settings(ctx)
        server = AssistBridgeServer(
            handler=lambda payload: _respond_with_hermes(ctx, payload),
            token=token,
            host=host,
            port=port,
            path=path,
        )
        if not server.start():
            raise RuntimeError("listener did not start")
        ctx.on_unload(server.stop)
        _LOGGER.info("Home Assistant Assist bridge listening on %s:%d%s", host, port, path)
    except Exception as exc:
        _LOGGER.warning("Home Assistant Assist bridge is disabled: %s", exc)
