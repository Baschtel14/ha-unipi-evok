"""User LEDs."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_LED
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities, to_bool

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(entry, async_add_entities, frozenset({DEV_LED}), EvokLed)


class EvokLed(EvokEntity, LightEntity):
    """User LED (led), it can only be switched on and off."""

    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}
    # Only for the icon
    _attr_translation_key = "led"

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        return None if rec is None else to_bool(rec.get("value"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_write(value=1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_write(value=0)
