"""Authenticated Home Assistant Assist WebSocket bridge for Hermes."""

from __future__ import annotations

import asyncio
import hmac
import inspect
import json
import logging
import threading
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

try:
    from aiohttp import WSMsgType, web
except ImportError:  # pragma: no cover - surfaced at startup
    WSMsgType = None  # type: ignore[assignment]
    web = None  # type: ignore[assignment]

_LOGGER = logging.getLogger(__name__)
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 7860
DEFAULT_PATH = "/api/hermes/ws"

_AssistHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]


def _response(payload: Mapping[str, Any], *, text: str, ok: bool, error: str | None = None) -> dict[str, Any]:
    """Build the correlated response Home Assistant's conversation agent needs."""
    result: dict[str, Any] = {
        "type": "assist_response",
        "ok": ok,
        "text": text,
        "conversation_id": payload.get("conversation_id"),
        "language": payload.get("language"),
        "speech": {"plain": {"speech": text}},
    }
    if "id" in payload:
        result["id"] = payload["id"]
    if error:
        result["error"] = error
    return result


async def handle_assist_query(payload: dict[str, Any], handler: _AssistHandler) -> dict[str, Any]:
    """Run a validated Assist text request through the registered handler."""
    text = str(payload.get("text") or "").strip()
    if not text:
        return _response(payload, ok=False, text="I didn't catch that. Could you repeat?", error="empty assist_query text")
    try:
        result = handler(payload)
        if inspect.isawaitable(result):
            result = await result
    except Exception:  # Do not return implementation details to a voice client.
        _LOGGER.exception("Hermes Assist request failed")
        return _response(payload, ok=False, text="Sorry, Hermes could not process that request.", error="handler failure")

    if not isinstance(result, dict):
        result = {"text": str(result)}
    response_text = str(result.get("text") or "").strip()
    if not response_text:
        response_text = "I processed that, but did not get a response."
    return _response(payload, ok=bool(result.get("ok", True)), text=response_text, error=result.get("error"))


class AssistBridgeServer:
    """One token-authenticated aiohttp WebSocket listener owned by this plugin."""

    def __init__(self, handler: _AssistHandler, token: str, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, path: str = DEFAULT_PATH) -> None:
        if web is None:
            raise RuntimeError("aiohttp is required for the HA Assist bridge")
        if not token:
            raise ValueError("A Home Assistant bridge token is required")
        self._handler = handler
        self._token = token
        self.host = host
        self.port = int(port)
        self.path = path
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runner: Any = None
        self._started = threading.Event()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._started.is_set())

    def start(self) -> bool:
        """Start the listener in an owned daemon thread."""
        if self.running:
            return False
        self._thread = threading.Thread(target=self._run, name="hermes-ha-assist-bridge", daemon=True)
        self._thread.start()
        self._started.wait(timeout=5)
        return self.running

    def stop(self) -> None:
        """Stop the listener when Hermes unloads the plugin."""
        if not self._loop or not self.running:
            return
        future = asyncio.run_coroutine_threadsafe(self._shutdown(), self._loop)
        future.result(timeout=5)
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._start())
            self._started.set()
            loop.run_forever()
        except Exception:
            _LOGGER.exception("HA Assist bridge failed to start")
            self._started.set()
        finally:
            loop.run_until_complete(self._shutdown())
            loop.close()

    async def _start(self) -> None:
        assert web is not None
        app = web.Application()
        app.router.add_get(self.path, self._websocket)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, self.host, self.port).start()
        self._runner = runner

    async def _shutdown(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
        if self._loop and self._loop.is_running():
            self._loop.call_soon(self._loop.stop)

    def _authorized(self, headers: Mapping[str, str]) -> bool:
        header = headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[7:].strip(), self._token)

    async def _websocket(self, request: Any) -> Any:
        assert web is not None and WSMsgType is not None
        if not self._authorized(request.headers):
            raise web.HTTPUnauthorized(text="Invalid bearer token")
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        await ws.send_json({"type": "hello", "ok": True, "service": "hermes-ha-assist-bridge"})
        async for message in ws:
            if message.type != WSMsgType.TEXT:
                continue
            try:
                payload = json.loads(message.data)
                if not isinstance(payload, dict):
                    raise ValueError("payload must be a JSON object")
                if payload.get("type") != "assist_query":
                    response = {"type": "error", "ok": False, "error": "Unsupported message type"}
                else:
                    response = await handle_assist_query(payload, self._handler)
            except Exception:
                _LOGGER.exception("Invalid HA Assist WebSocket payload")
                response = {"type": "error", "ok": False, "error": "Invalid request"}
            await ws.send_json(response)
        return ws
