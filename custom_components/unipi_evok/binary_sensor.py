"""Digital inputs."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Key
from .const import (
    CONF_USE_WEBSOCKET,
    DEFAULT_USE_WEBSOCKET,
    DEV_DIGITAL_INPUT,
    DEV_MODBUS_SLAVE,
)
from .coordinator import EvokConfigEntry, EvokCoordinator
from .entity import (
    EvokControllerEntity,
    EvokEntity,
    async_add_dynamic_entities,
    to_bool,
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_INPUT}),
        EvokBinarySensor,
        lambda rec: not entry.runtime_data.is_button(rec),
    )
    async_add_dynamic_entities(
        entry, async_add_entities, frozenset({DEV_MODBUS_SLAVE}), EvokUnitStatus
    )
    if entry.options.get(CONF_USE_WEBSOCKET, DEFAULT_USE_WEBSOCKET):
        async_add_entities([EvokWebSocketStatus(entry.runtime_data, "websocket")])


class EvokBinarySensor(EvokEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        rec = self.record
        if rec is None or rec.get("value") is None:
            return None
        return to_bool(rec["value"]) != self.coordinator.is_inverted(rec)


class EvokUnitStatus(EvokEntity, BinarySensorEntity):
    """Communication of Evok with a section or an extension."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: EvokCoordinator, key: Key) -> None:
        self._attr_translation_key = "communication"
        if coordinator.port_devices and coordinator.is_section(key[1]):
            # It belongs to the controller, together with the other sections
            self._attr_translation_key = "section_communication"
            self._attr_translation_placeholders = {"number": key[1]}
        super().__init__(coordinator, key)

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        if rec is None or "scan_error" not in rec:
            return None
        return rec["scan_error"] is None


class EvokWebSocketStatus(EvokControllerEntity, BinarySensorEntity):
    """Push connection to Evok, without it the values are only polled."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self) -> bool:
        return self.coordinator.websocket_connected
