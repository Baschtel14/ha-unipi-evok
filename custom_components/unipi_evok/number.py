"""Analog outputs and PWM of the digital outputs."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_ANALOG_OUTPUT, DEV_DIGITAL_OUTPUT
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, EvokPropertyEntity, async_add_dynamic_entities

PARALLEL_UPDATES = 1

UNIT_MAP = {
    "V": (NumberDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    "mA": (NumberDeviceClass.CURRENT, UnitOfElectricCurrent.MILLIAMPERE),
    "Ohm": (None, "Ω"),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry, async_add_entities, frozenset({DEV_ANALOG_OUTPUT}), EvokNumber
    )
    for factory in (
        lambda coordinator, key: EvokPwmDuty(coordinator, key, "pwm_duty"),
        lambda coordinator, key: EvokPwmFrequency(coordinator, key, "pwm_freq"),
    ):
        async_add_dynamic_entities(
            entry,
            async_add_entities,
            frozenset({DEV_DIGITAL_OUTPUT}),
            factory,
            lambda rec: rec.get("pwm_freq") is not None,
        )


class EvokNumber(EvokEntity, NumberEntity):
    """Analog output, its unit and range depend on the mode."""

    _attr_native_step = 0.01
    _attr_mode = NumberMode.BOX

    @property
    def _unit(self) -> tuple[NumberDeviceClass | None, str | None]:
        return UNIT_MAP.get((self.record or {}).get("unit", "V"), (None, None))

    @property
    def device_class(self) -> NumberDeviceClass | None:
        return self._unit[0]

    @property
    def native_unit_of_measurement(self) -> str | None:
        return self._unit[1]

    @property
    def native_min_value(self) -> float:
        return ((self.record or {}).get("range") or (0, 10))[0]

    @property
    def native_max_value(self) -> float:
        return ((self.record or {}).get("range") or (0, 10))[1]

    @property
    def native_value(self) -> float | None:
        try:
            return float((self.record or {}).get("value"))
        except (TypeError, ValueError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        await self._async_write(value=value)


class EvokPwmDuty(EvokPropertyEntity, NumberEntity):
    """Duty cycle of a digital output, 0 turns the PWM off."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 0.1

    @property
    def native_value(self) -> float | None:
        return (self.record or {}).get("pwm_duty")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_write(pwm_duty=value)


class EvokPwmFrequency(EvokPropertyEntity, NumberEntity):
    """PWM frequency, shared by the digital outputs of a group."""

    _attr_device_class = NumberDeviceClass.FREQUENCY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
    _attr_native_min_value = 0.1
    # Limit of the hardware timer, Evok refuses more on outputs with a lower one
    _attr_native_max_value = 50000
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        return (self.record or {}).get("pwm_freq")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_write(pwm_freq=value)
