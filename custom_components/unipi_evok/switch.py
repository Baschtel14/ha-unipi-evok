"""Relays and digital outputs."""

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
        lambda rec: (
            rec["dev"] == DEV_RELAY or not entry.runtime_data.is_dimmable_light(rec)
        ),
    )


class EvokSwitch(EvokEntity, SwitchEntity):
    """Relay (ro) or digital output (do)."""

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        if rec is None:
            return None
        # With PWM the value is 0, but the output is active
        return to_bool(rec.get("value")) or bool(rec.get("pwm_duty"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_write(value=1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_write(value=0)
