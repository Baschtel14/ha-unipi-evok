"""Analog outputs (0-10 V)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_ANALOG_OUTPUT
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry, async_add_entities, frozenset({DEV_ANALOG_OUTPUT}), EvokNumber
    )


class EvokNumber(EvokEntity, NumberEntity):
    _label = "Analog output"
    _attr_device_class = NumberDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_native_min_value = 0.0
    _attr_native_max_value = 10.0
    _attr_native_step = 0.01
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        try:
            return float((self.record or {}).get("value"))
        except (TypeError, ValueError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        await self._async_write(value)
