"""Relays, digital outputs and user LEDs."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_DIGITAL_OUTPUT, DEV_LED, DEV_RELAY
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities, to_bool

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_RELAY, DEV_DIGITAL_OUTPUT, DEV_LED}),
        EvokSwitch,
    )


class EvokSwitch(EvokEntity, SwitchEntity):
    """Relay (ro), digital output (do) or user LED (led)."""

    @property
    def translation_key(self) -> str | None:
        """Only for the icon."""
        return "led" if self._key[0] == DEV_LED else None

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
