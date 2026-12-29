"""User LEDs and digital outputs with PWM as dimmable lights."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_DIGITAL_OUTPUT, DEV_LED
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities, to_bool

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(entry, async_add_entities, frozenset({DEV_LED}), EvokLed)
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_OUTPUT}),
        EvokDimmableOutput,
        entry.runtime_data.is_dimmable_light,
    )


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


class EvokDimmableOutput(EvokEntity, LightEntity):
    """Digital output, the brightness is the duty cycle of its PWM."""

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    @property
    def is_on(self) -> bool | None:
        return None if self.record is None else bool(self.brightness)

    @property
    def brightness(self) -> int | None:
        rec = self.record or {}
        if duty := rec.get("pwm_duty"):
            return max(1, round(duty * 255 / 100))
        return 255 if to_bool(rec.get("value")) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        # Full brightness after off, a light that is already on keeps its brightness
        brightness = kwargs.get(ATTR_BRIGHTNESS, self.brightness or 255)
        if brightness == 255:
            await self._async_write(value=1)
        else:
            # Some boards round to 1 %, less would turn the output off
            await self._async_write(pwm_duty=max(1, round(brightness * 100 / 255, 1)))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_write(value=0)
