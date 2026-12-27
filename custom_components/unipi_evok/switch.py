"""Relay and digital output switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_DIGITAL_OUTPUT, DEV_RELAY
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities, to_bool

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_RELAY, DEV_DIGITAL_OUTPUT}),
        EvokSwitch,
    )


class EvokSwitch(EvokEntity, SwitchEntity):
    """Relay (ro) or digital output (do)."""

    @property
    def _label(self) -> str:  # type: ignore[override]
        return "Relay" if self._key[0] == DEV_RELAY else "Digital output"

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        return None if rec is None else to_bool(rec.get("value"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_write(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_write(0)
