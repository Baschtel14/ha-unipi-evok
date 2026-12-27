"""Analog inputs and 1-Wire temperature sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricCurrent, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_ANALOG_INPUT, DEV_TEMPERATURE
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities

PARALLEL_UPDATES = 0

UNIT_MAP = {
    "V": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    "mA": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.MILLIAMPERE),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_ANALOG_INPUT, DEV_TEMPERATURE}),
        EvokSensor,
    )


class EvokSensor(EvokEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def _label(self) -> str:  # type: ignore[override]
        return "Temperature" if self._key[0] == DEV_TEMPERATURE else "Analog input"

    @property
    def device_class(self) -> SensorDeviceClass | None:
        if self._key[0] == DEV_TEMPERATURE:
            return SensorDeviceClass.TEMPERATURE
        unit = (self.record or {}).get("unit")
        return UNIT_MAP.get(unit, (None, None))[0]

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._key[0] == DEV_TEMPERATURE:
            return UnitOfTemperature.CELSIUS
        unit = (self.record or {}).get("unit")
        return UNIT_MAP.get(unit, (None, None))[1]

    @property
    def native_value(self) -> float | None:
        rec = self.record or {}
        value = rec.get("value")
        if value is None:
            value = rec.get("temp")
        try:
            return None if value is None else round(float(value), 3)
        except (TypeError, ValueError):
            return None
