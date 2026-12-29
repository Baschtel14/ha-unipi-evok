"""Coordinator: REST polling as safety net, WebSocket for push updates."""

from __future__ import annotations

import asyncio
from copy import copy
from datetime import timedelta
import json
import logging
from typing import Any

import aiohttp
from zeroconf import AddressResolverIPv4, IPVersion

from homeassistant.components import dhcp, zeroconf
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.network import is_ip_address

from .api import (
    EvokAuthError,
    EvokClient,
    EvokConnectionError,
    EvokError,
    Key,
    controller_id,
    controller_info,
    has_pwm,
    is_controller_id,
    parse_records,
    record_key,
)
from .const import (
    CONF_BUTTONS,
    CONF_DEVICE_STRUCTURE,
    CONF_DIMMABLE_OUTPUTS,
    CONF_INVERTED_INPUTS,
    CONF_PERCENT_INPUTS,
    CONF_PERCENT_OUTPUTS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEV_ANALOG_INPUT,
    DEV_MODBUS_SLAVE,
    DOMAIN,
    STRUCTURE_PORTS,
)

_LOGGER = logging.getLogger(__name__)

MDNS_TIMEOUT_MS = 3000
# Without the WebSocket short input pulses are missed, so do not wait long
WEBSOCKET_MAX_BACKOFF = 30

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
        self._writes = 0
        # Changes since the start of the last poll, they are newer than its result
        self._changes: dict[Key, dict[str, Any]] = {}

    @property
    def controller_info(self) -> dict[str, Any]:
        """Return the device_info record of the controller itself."""
        return controller_info((self.data or {}).values())

    @property
    def _expected_id(self) -> str | None:
        """Return the ID of the configured controller, None if it has no serial number."""
        unique_id = self.config_entry.unique_id
        return unique_id if is_controller_id(unique_id) else None

    @property
    def port_devices(self) -> bool:
        """Return if every port is a device instead of every section."""
        return self.config_entry.options.get(CONF_DEVICE_STRUCTURE) == STRUCTURE_PORTS

    def is_dimmable_light(self, rec: dict[str, Any]) -> bool:
        """Return if a digital output is a light, it needs PWM for the brightness."""
        outputs = self.config_entry.options.get(CONF_DIMMABLE_OUTPUTS, ())
        return str(rec["circuit"]) in outputs and has_pwm(rec)

    def is_button(self, rec: dict[str, Any]) -> bool:
        """Return if a digital input is used as a button."""
        buttons = self.config_entry.options.get(CONF_BUTTONS, ())
        return str(rec["circuit"]) in buttons

    def is_inverted(self, rec: dict[str, Any]) -> bool:
        """Return if a digital input is inverted, e.g. for a normally closed contact."""
        inputs = self.config_entry.options.get(CONF_INVERTED_INPUTS, ())
        return str(rec["circuit"]) in inputs

    def percent_range(self, key: Key) -> tuple[float, float] | None:
        """Return the range of an analog channel in percent, None if it has a unit.

        A resistance is a measured value, a percentage of its range has no meaning.
        """
        dev, circuit = key
        option = CONF_PERCENT_INPUTS if dev == DEV_ANALOG_INPUT else CONF_PERCENT_OUTPUTS
        rec = (self.data or {}).get(key, {})
        if (
            circuit not in self.config_entry.options.get(option, ())
            or rec.get("unit") not in ("V", "mA")
            or not rec.get("range")
        ):
            return None
        low, high = rec["range"]
        return (low, high) if high > low else None

    def is_section(self, unit: str) -> bool:
        """Return if a unit is a built-in section of the controller.

        Evok numbers the built-in sections (1, 2, 3). Units on a serial bus are
        extensions, whatever their name is.
        """
        slave = (self.data or {}).get((DEV_MODBUS_SLAVE, unit), {})
        return unit.isdecimal() and slave.get("modbus_type") != "RTU"

    async def _async_get_records(self) -> list[dict[str, Any]]:
        """Read all records, look for the controller if its IP address has changed."""
        try:
            records = await self.client.async_get_all()
            found = controller_id(records)
            if self._expected_id and found and found != self._expected_id:
                raise EvokConnectionError(
                    f"{self.client.host} is {found} instead of {self._expected_id}"
                )
        except EvokError:
            if (moved := await self._async_find_new_address()) is None:
                raise
            return moved
        return records

    async def _async_find_new_address(self) -> list[dict[str, Any]] | None:
        """Look up the controller by mDNS, then DHCP, and store its new IP address.

        A configured host name is not replaced, it is resolved on every connection.
        """
        old = self.client.host
        if not self._expected_id or not is_ip_address(old):
            return None
        for lookup in (self._async_mdns_addresses, self._async_dhcp_addresses):
            for new in await lookup():
                if new == old:
                    continue
                if (records := await self._async_try_address(new)) is not None:
                    self._store_address(old, new)
                    return records
        return None

    async def _async_mdns_addresses(self) -> list[str]:
        """Return the addresses of the controller found by mDNS."""
        resolver = AddressResolverIPv4(f"{self._expected_id}.local.")
        aiozc = await zeroconf.async_get_async_instance(self.hass)
        if not await resolver.async_request(aiozc.zeroconf, MDNS_TIMEOUT_MS):
            return []
        return [str(ip) for ip in resolver.ip_addresses_by_version(IPVersion.V4Only)]

    async def _async_dhcp_addresses(self) -> list[str]:
        """Return the addresses of the controller in the DHCP data of Home Assistant."""
        return [
            info.ip
            for info in dhcp.async_discovered_service_info(self.hass)
            if info.hostname.partition(".")[0] == self._expected_id
        ]

    async def _async_try_address(self, host: str) -> list[dict[str, Any]] | None:
        """Use an address if the controller with the expected ID answers there."""
        # Writes go to the known client until the controller is identified
        client = copy(self.client)
        client.host = host
        try:
            records = await client.async_get_all()
        except EvokError as err:
            _LOGGER.debug("%s does not work as new address: %s", host, err)
            return None
        if controller_id(records) != self._expected_id:
            return None
        self.client = client
        return records

    @callback
    def _store_address(self, old: str, new: str) -> None:
        _LOGGER.info("%s has moved from %s to %s", self._expected_id, old, new)
        entry = self.config_entry
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_HOST: new}
        )

    async def _async_update_data(self) -> dict[Key, dict[str, Any]]:
        try:
            # A write during the request can make its result outdated
            for _ in range(3):
                writes = self._writes
                self._changes = {}
                records = await self._async_get_records()
                if writes == self._writes:
                    break
        except EvokAuthError as err:
            raise ConfigEntryAuthFailed from err
        except EvokError as err:
            raise UpdateFailed(f"Error talking to Evok: {err}") from err
        self.evok_version = await self.client.async_get_version() or self.evok_version
        data: dict[Key, dict[str, Any]] = {}
        for rec in records:
            if (key := record_key(rec)) is not None:
                data[key] = rec
        for key, rec in self._changes.items():
            data[key] = {**data.get(key, {}), **rec}
        return data

    async def async_write(
        self, dev: str, circuit: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Set parameters of a circuit, return its new state if Evok tells it."""
        try:
            return await self.client.async_set(dev, circuit, params)
        finally:
            self._writes += 1

    @callback
    def async_merge(self, records: list[dict[str, Any]]) -> None:
        """Merge (partial) records into the current state and notify."""
        data = dict(self.data or {})
        changed = False
        for rec in records:
            if (key := record_key(rec)) is None:
                continue
            self._changes[key] = {**self._changes.get(key, {}), **rec}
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
            backoff = min(backoff * 2, WEBSOCKET_MAX_BACKOFF)

    @callback
    def _handle_ws_message(self, raw: str) -> None:
        try:
            payload = json.loads(raw)
        except ValueError:
            return
        if records := parse_records(payload):
            self.async_merge(records)
