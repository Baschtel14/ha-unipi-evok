"""Digital inputs used as buttons."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.event import (
    ButtonEventType,
    EventDeviceClass,
    EventEntity,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .api import Key
from .const import (
    CONF_HOLD_REPEAT,
    CONF_HOLD_TIME,
    DEFAULT_HOLD_REPEAT,
    DEFAULT_HOLD_TIME,
    DEV_DIGITAL_INPUT,
    EVENT_KEYPRESS,
)
from .coordinator import EvokConfigEntry, EvokCoordinator
from .entity import EvokEntity, async_add_dynamic_entities, circuit_name, to_bool

PARALLEL_UPDATES = 0

# Shortest repeat interval in ms
MIN_HOLD_REPEAT = 100
# A stuck contact or a switch instead of a button must not repeat forever
MAX_HOLD_SECONDS = 60


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_INPUT}),
        EvokButtonEvent,
        entry.runtime_data.is_button,
    )


class EvokButtonEvent(EvokEntity, EventEntity):
    """Button on a digital input.

    The entity has the standard event types of Home Assistant. The event bus gets
    init, press, hold and hold_released, hold is repeated until the release.
    """

    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = [
        ButtonEventType.PRESS_START,
        ButtonEventType.PRESS_END,
        ButtonEventType.LONG_PRESS_START,
        ButtonEventType.LONG_PRESS_END,
    ]

    def __init__(self, coordinator: EvokCoordinator, key: Key) -> None:
        super().__init__(coordinator, key)
        options = coordinator.config_entry.options
        self._hold_time = options.get(CONF_HOLD_TIME, DEFAULT_HOLD_TIME) / 1000
        repeat = options.get(CONF_HOLD_REPEAT, DEFAULT_HOLD_REPEAT)
        self._hold_repeat = max(repeat, MIN_HOLD_REPEAT) / 1000 if repeat else None
        # Last known level, None if a change since then could have been missed
        self._level: bool | None = None
        self._pressed = False
        # Number of hold events of the current press
        self._holds = 0
        self._cancel_timer: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._update_level()

    async def async_will_remove_from_hass(self) -> None:
        self._stop_timer()
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_level()
        super()._handle_coordinator_update()

    @callback
    def _update_level(self) -> None:
        rec = self.record or {}
        # Polling is too slow for a button, it would see a short press as a long one
        live = (
            self.available
            and self.coordinator.websocket_connected
            and rec.get("comm", "ok") == "ok"
        )
        if not live or rec.get("value") is None:
            self._level = None
            self._abort()
            return
        level = to_bool(rec["value"]) != self.coordinator.is_inverted(rec)
        previous = self._level
        self._level = level
        if previous is None or level == previous:
            return
        if level:
            self._pressed = True
            self._holds = 0
            self._cancel_timer = async_call_later(
                self.hass, self._hold_time, self._async_hold
            )
            self._send(ButtonEventType.PRESS_START, "init")
        elif self._pressed:
            self._release()

    @callback
    def _release(self) -> None:
        self._stop_timer()
        self._pressed = False
        if self._holds:
            self._send(ButtonEventType.LONG_PRESS_END, "hold_released")
        else:
            self._send(ButtonEventType.PRESS_END, "press")

    @callback
    def _abort(self) -> None:
        """End a press whose release can not be seen, so that nothing dims forever."""
        if self._holds and self._pressed:
            self._release()
        self._stop_timer()
        self._pressed = False

    @callback
    def _async_hold(self, _now: datetime) -> None:
        self._cancel_timer = None
        self._holds += 1
        if self._hold_repeat and self._holds * self._hold_repeat < MAX_HOLD_SECONDS:
            self._cancel_timer = async_call_later(
                self.hass, self._hold_repeat, self._async_hold
            )
        # The standard type is only sent once per hold
        event_type = ButtonEventType.LONG_PRESS_START if self._holds == 1 else None
        self._send(event_type, "hold", repeat=self._holds - 1)

    @callback
    def _stop_timer(self) -> None:
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    @callback
    def _send(
        self, event_type: ButtonEventType | None, keypress: str, **data: Any
    ) -> None:
        if event_type:
            self._trigger_event(event_type)
            self.async_write_ha_state()
        entry = self.coordinator.config_entry
        circuit = self._key[1]
        self.hass.bus.async_fire(
            EVENT_KEYPRESS,
            {
                "id": f"{entry.unique_id or entry.entry_id}_{circuit}",
                "type": keypress,
                "circuit": circuit,
                "name": circuit_name(self.coordinator, self._key),
                "entity_id": self.entity_id,
                **data,
            },
        )
