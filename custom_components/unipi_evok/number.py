"""Analog outputs and PWM of the digital outputs."""

from __future__ import annotations

import asyncio

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Key
from .const import DEV_ANALOG_OUTPUT, DEV_DIGITAL_INPUT, DEV_DIGITAL_OUTPUT
from .coordinator import EvokConfigEntry, EvokCoordinator
from .entity import EvokEntity, EvokPropertyEntity, async_add_dynamic_entities

# EvokNumberBase queues the writes, a newer value has to replace a waiting one
PARALLEL_UPDATES = 0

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
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_INPUT}),
        lambda coordinator, key: EvokDebounce(coordinator, key, "debounce"),
        lambda rec: rec.get("debounce") is not None,
    )
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_OUTPUT}),
        lambda coordinator, key: EvokPwmFrequency(coordinator, key, "pwm_freq"),
        lambda rec: rec.get("pwm_freq") is not None,
    )
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_OUTPUT}),
        lambda coordinator, key: EvokPwmDuty(coordinator, key, "pwm_duty"),
        # The brightness of a light is the duty cycle
        lambda rec: (
            rec.get("pwm_freq") is not None
            and not entry.runtime_data.is_dimmable_light(rec)
        ),
    )


class EvokNumberBase(EvokEntity, NumberEntity):
    """Number which can be changed faster than Evok writes it.

    The arrow keys of an input box send a value per step. The entity has the
    newest one at once, otherwise the answer to an earlier step would put the
    input box back. Steps in between are not written.
    """

    _param: str

    def __init__(self, coordinator: EvokCoordinator, key: Key, *args: str) -> None:
        super().__init__(coordinator, key, *args)
        self._requested: float | None = None
        self._request = 0
        self._write_lock = asyncio.Lock()

    @property
    def native_value(self) -> float | None:
        if self._requested is not None:
            return self._requested
        try:
            return self._from_evok(float((self.record or {}).get(self._param)))
        except (TypeError, ValueError):
            return None

    def _from_evok(self, value: float) -> float:
        return value

    def _to_evok(self, value: float) -> float:
        return value

    async def async_set_native_value(self, value: float) -> None:
        self._request += 1
        request = self._request
        self._requested = value
        self.async_write_ha_state()
        async with self._write_lock:
            if request != self._request:
                return
            try:
                await self._async_write(**{self._param: self._to_evok(value)})
            finally:
                if request == self._request:
                    self._requested = None
                    self.async_write_ha_state()


class EvokNumber(EvokNumberBase):
    """Analog output, its unit and range depend on the mode."""

    _param = "value"
    _attr_entity_registry_enabled_default = False
    _attr_mode = NumberMode.BOX

    @property
    def _percent(self) -> tuple[float, float] | None:
        return self.coordinator.percent_range(self._key)

    def _from_evok(self, value: float) -> float:
        if self._percent is None:
            return value
        low, high = self._percent
        return round((value - low) / (high - low) * 100, 2)

    def _to_evok(self, value: float) -> float:
        if self._percent is None:
            return value
        low, high = self._percent
        return round(low + value / 100 * (high - low), 3)

    @property
    def native_step(self) -> float:
        return 0.1 if self._percent else 0.01

    @property
    def _unit(self) -> tuple[NumberDeviceClass | None, str | None]:
        if self._percent:
            return None, PERCENTAGE
        return UNIT_MAP.get((self.record or {}).get("unit", "V"), (None, None))

    @property
    def device_class(self) -> NumberDeviceClass | None:
        return self._unit[0]

    @property
    def native_unit_of_measurement(self) -> str | None:
        return self._unit[1]

    @property
    def native_min_value(self) -> float:
        return 0 if self._percent else ((self.record or {}).get("range") or (0, 10))[0]

    @property
    def native_max_value(self) -> float:
        if self._percent:
            return 100
        return ((self.record or {}).get("range") or (0, 10))[1]


class EvokDebounce(EvokPropertyEntity, EvokNumberBase):
    """Time a digital input has to be stable, 0 turns the debounce off."""

    _param = "debounce"
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_native_min_value = 0
    _attr_native_max_value = 6553.5
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    # Evok counts in steps of 100 µs, 50 is 5 ms
    def _from_evok(self, value: float) -> float:
        return value / 10

    def _to_evok(self, value: float) -> float:
        return round(value * 10)


class EvokPwmDuty(EvokPropertyEntity, EvokNumberBase):
    """Duty cycle of a digital output, 0 turns the PWM off."""

    _param = "pwm_duty"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX


class EvokPwmFrequency(EvokPropertyEntity, EvokNumberBase):
    """PWM frequency, shared by the digital outputs of a group."""

    _param = "pwm_freq"
    _attr_device_class = NumberDeviceClass.FREQUENCY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
    # Evok refuses 0, but the browser counts the steps from the minimum
    _attr_native_min_value = 0
    # Limit of the hardware timer, Evok refuses more on outputs with a lower one
    _attr_native_max_value = 50000
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        """Return the frequency by the step.

        Evok rounds e.g. 20010 Hz to 20008.3 Hz, a step up would end there again.
        """
        if (freq := super().native_value) is None or self._requested is not None:
            return freq
        step = self._step(freq)
        return round(round(freq / step) * step, 1)

    @property
    def native_step(self) -> float:
        return self._step(super().native_value or 0)

    @staticmethod
    def _step(freq: float) -> float:
        """Return a step the hardware timer can follow.

        It divides 48 MHz, so the possible frequencies are freq² / 48 MHz apart,
        with a margin for the rounding.
        """
        gap = 1.1 * freq**2 / 48_000_000
        return next((step for step in (0.1, 1, 10) if gap <= step), 100)
