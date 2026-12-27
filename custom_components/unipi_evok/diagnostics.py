"""Diagnostics."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_TOKEN
from .coordinator import EvokConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EvokConfigEntry
) -> dict[str, Any]:
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_HOST, CONF_TOKEN}),
        "options": dict(entry.options),
        "evok_version": entry.runtime_data.evok_version,
        "websocket_connected": entry.runtime_data.websocket_connected,
        "records": [
            async_redact_data({"dev": k[0], "circuit": k[1], **v}, {"sn"})
            for k, v in entry.runtime_data.data.items()
        ],
    }
