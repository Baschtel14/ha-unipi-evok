"""Coordinator: REST polling as safety net, WebSocket for push updates."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    EvokAuthError,
    EvokClient,
    EvokError,
    Key,
    parse_records,
    record_key,
)
from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEV_DEVICE_INFO,
    DEV_MODBUS_SLAVE,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

type EvokConfigEntry = ConfigEntry[EvokCoordinator]


class EvokCoordinator(DataUpdateCoordinator[dict[Key, dict[str, Any]]]):
    """Hold the state of all Evok devices."""

    config_entry: EvokConfigEntry
    # Registry ID of the controller, set before the platforms are loaded
    hub_device_id: str

    def __init__(
        self, hass: HomeAssistant, entry: EvokConfigEntry, client: EvokClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.host}",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self.evok_version: str | None = None
        self.websocket_connected = False

    @property
    def controller_info(self) -> dict[str, Any]:
        """Return the device_info record of the controller itself.

        Evok also has a device_info record per extension, its circuit is the name
        of the Modbus unit.
        """
        data = self.data or {}
        for (dev, circuit), rec in data.items():
            if dev == DEV_DEVICE_INFO and (DEV_MODBUS_SLAVE, circuit) not in data:
                return rec
        return {}

    def is_section(self, unit: str) -> bool:
        """Return if a unit is a built-in section of the controller.

        Evok numbers the built-in sections (1, 2, 3). Units on a serial bus are
        extensions, whatever their name is.
        """
        slave = (self.data or {}).get((DEV_MODBUS_SLAVE, unit), {})
        return unit.isdecimal() and slave.get("modbus_type") != "RTU"

    async def _async_update_data(self) -> dict[Key, dict[str, Any]]:
        try:
            records = await self.client.async_get_all()
        except EvokAuthError as err:
            raise ConfigEntryAuthFailed from err
        except EvokError as err:
            raise UpdateFailed(f"Error talking to Evok: {err}") from err
        self.evok_version = await self.client.async_get_version() or self.evok_version
        data: dict[Key, dict[str, Any]] = {}
        for rec in records:
            if (key := record_key(rec)) is not None:
                data[key] = rec
        return data

    @callback
    def async_merge(self, records: list[dict[str, Any]]) -> None:
        """Merge (partial) records into the current state and notify."""
        data = dict(self.data or {})
        changed = False
        for rec in records:
            if (key := record_key(rec)) is None:
                continue
            merged = {**data.get(key, {}), **rec}
            if merged != data.get(key):
                data[key] = merged
                changed = True
        if changed:
            self.async_set_updated_data(data)

    @callback
    def _set_websocket_connected(self, connected: bool) -> None:
        if self.websocket_connected != connected:
            self.websocket_connected = connected
            self.async_update_listeners()

    async def async_run_websocket(self) -> None:
        """Keep a WebSocket open and merge incoming events (runs as background task)."""
        backoff = 5
        while True:
            try:
                async with self.client.session.ws_connect(
                    self.client.ws_url, headers=self.client.headers, heartbeat=30
                ) as ws:
                    _LOGGER.debug("WebSocket connected to %s", self.client.ws_url)
                    await ws.send_json({"cmd": "all"})
                    backoff = 5
                    self._set_websocket_connected(True)
                    async for msg in ws:
                        if msg.type is aiohttp.WSMsgType.TEXT:
                            self._handle_ws_message(msg.data)
                        elif msg.type in (
                            aiohttp.WSMsgType.CLOSED,
                            aiohttp.WSMsgType.ERROR,
                        ):
                            break
            except asyncio.CancelledError:
                raise
            except aiohttp.WSServerHandshakeError as err:
                if err.status in (401, 403):
                    _LOGGER.warning("Evok WebSocket rejected the token; using polling only")
                    return
                _LOGGER.debug(
                    "WebSocket handshake failed (%s); is `enabled: true` set for the "
                    "WebSocket in the Evok config?",
                    err.status,
                )
            except (aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("WebSocket error: %s", err)
            finally:
                self._set_websocket_connected(False)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 300)

    @callback
    def _handle_ws_message(self, raw: str) -> None:
        try:
            payload = json.loads(raw)
        except ValueError:
            return
        if records := parse_records(payload):
            self.async_merge(records)
