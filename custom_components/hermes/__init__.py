"""Minimal Home Assistant integration for the Hermes Assist conversation agent."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, WS_TYPE_ASSIST_RESPONSE

_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[Platform | str] = [getattr(Platform, "CONVERSATION", "conversation")]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up YAML compatibility without adding a second configuration path."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Create the bridge and expose only the Conversation platform."""
    hass.data.setdefault(DOMAIN, {})
    bridge = HermesBridge(
        url=entry.data[CONF_URL],
        token=entry.data[CONF_TOKEN],
        verify_ssl=bool(entry.options.get("verify_ssl", True)),
    )
    await bridge.async_connect()
    hass.data[DOMAIN][entry.entry_id] = bridge
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the conversation entity and close its WebSocket cleanly."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    bridge: HermesBridge | None = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if bridge:
        await bridge.async_shutdown()
    return unloaded


class HermesBridge:
    """One persistent authenticated WebSocket connection to the Hermes plugin."""

    def __init__(self, url: str, token: str, verify_ssl: bool) -> None:
        self._url = url.rstrip("/")
        self._token = token
        self._verify_ssl = verify_ssl
        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader: asyncio.Task[None] | None = None
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}

    async def async_connect(self) -> None:
        """Connect once; a later conversation reports a clear unavailable message."""
        ssl = self._verify_ssl
        self._session = aiohttp.ClientSession()
        try:
            self._ws = await self._session.ws_connect(
                f"{self._url}/api/hermes/ws",
                headers={"Authorization": f"Bearer {self._token}"},
                heartbeat=30,
                ssl=ssl,
            )
            self._reader = asyncio.create_task(self._read(), name="hermes-assist-reader")
        except Exception:
            await self.async_shutdown()
            _LOGGER.warning("Unable to connect to the Hermes Assist bridge")

    async def _read(self) -> None:
        assert self._ws is not None
        try:
            async for message in self._ws:
                if message.type != aiohttp.WSMsgType.TEXT:
                    continue
                data = json.loads(message.data)
                if data.get("type") != WS_TYPE_ASSIST_RESPONSE:
                    continue
                conversation_id = str(data.get("conversation_id") or "")
                pending = self._pending.pop(conversation_id, None)
                if pending and not pending.done():
                    pending.set_result(data)
        except Exception:
            _LOGGER.warning("Hermes Assist bridge connection ended")
        finally:
            for pending in self._pending.values():
                if not pending.done():
                    pending.set_exception(ConnectionError("Hermes Assist bridge disconnected"))
            self._pending.clear()

    async def async_send_conversation_query(self, *, text: str, conversation_id: str | None, language: str) -> dict[str, Any]:
        """Send one Assist query and await its correlated reply for at most 30s."""
        if not self._ws or self._ws.closed:
            raise ConnectionError("Hermes Assist bridge is not connected")
        query_id = conversation_id or __import__("uuid").uuid4().hex
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[query_id] = future
        try:
            await self._ws.send_json({"type": "assist_query", "text": text, "conversation_id": query_id, "language": language})
            return await asyncio.wait_for(future, timeout=30)
        except Exception:
            self._pending.pop(query_id, None)
            raise

    async def async_shutdown(self) -> None:
        """Release all network resources."""
        if self._reader:
            self._reader.cancel()
            try:
                await self._reader
            except asyncio.CancelledError:
                pass
            self._reader = None
        if self._ws:
            await self._ws.close()
            self._ws = None
        if self._session:
            await self._session.close()
            self._session = None
