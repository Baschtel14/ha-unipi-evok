"""Analog inputs, input counters and 1-Wire temperature sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_ANALOG_INPUT, DEV_DIGITAL_INPUT, DEV_TEMPERATURE
from .coordinator import EvokConfigEntry
from .entity import (
    EvokControllerEntity,
    EvokEntity,
    EvokPropertyEntity,
    async_add_dynamic_entities,
)

PARALLEL_UPDATES = 0

UNIT_MAP = {
    "V": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    "mA": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.MILLIAMPERE),
    "Ohm": (None, "Ω"),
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
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_INPUT}),
        lambda coordinator, key: EvokCounter(coordinator, key, "counter"),
        lambda rec: rec.get("counter") is not None,
    )
    async_add_entities([EvokVersionSensor(entry.runtime_data, "evok_version")])


class EvokSensor(EvokEntity, SensorEntity):
    """Analog input (ai) or temperature sensor (temp)."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def entity_registry_enabled_default(self) -> bool:
        return self._key[0] != DEV_ANALOG_INPUT

    @property
    def device_class(self) -> SensorDeviceClass | None:
        if self._key[0] == DEV_TEMPERATURE:
            return SensorDeviceClass.TEMPERATURE
        if self.coordinator.percent_range(self._key):
            return None
        unit = (self.record or {}).get("unit")
        return UNIT_MAP.get(unit, (None, None))[0]

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._key[0] == DEV_TEMPERATURE:
            return UnitOfTemperature.CELSIUS
        if self.coordinator.percent_range(self._key):
            return PERCENTAGE
        unit = (self.record or {}).get("unit")
        return UNIT_MAP.get(unit, (None, None))[1]

    @property
    def native_value(self) -> float | None:
        rec = self.record or {}
        value = rec.get("value")
        if value is None:
            value = rec.get("temp")
        try:
            if value is not None and (limits := self.coordinator.percent_range(self._key)):
                low, high = limits
                return round((float(value) - low) / (high - low) * 100, 2)
            return None if value is None else round(float(value), 3)
        except (TypeError, ValueError):
            return None


class EvokCounter(EvokPropertyEntity, SensorEntity):
    """Counter of the pulses of a digital input."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self) -> int | None:
        rec = self.record or {}
        # Evok reports a disabled counter as 0
        return None if rec.get("counter_mode") == "Disabled" else rec.get("counter")


class EvokVersionSensor(EvokControllerEntity, SensorEntity):
    """Version of Evok on the controller."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        return self.coordinator.evok_version
