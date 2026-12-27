"""Digital inputs."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_USE_WEBSOCKET,
    DEFAULT_USE_WEBSOCKET,
    DEV_DIGITAL_INPUT,
    DEV_MODBUS_SLAVE,
)
from .coordinator import EvokConfigEntry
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
        entry, async_add_entities, frozenset({DEV_DIGITAL_INPUT}), EvokBinarySensor
    )
    async_add_dynamic_entities(
        entry, async_add_entities, frozenset({DEV_MODBUS_SLAVE}), EvokUnitStatus
    )
    if entry.options.get(CONF_USE_WEBSOCKET, DEFAULT_USE_WEBSOCKET):
        async_add_entities([EvokWebSocketStatus(entry.runtime_data, "websocket")])


class EvokBinarySensor(EvokEntity, BinarySensorEntity):
    _label = "Digital input"

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        return None if rec is None else to_bool(rec.get("value"))


class EvokUnitStatus(EvokEntity, BinarySensorEntity):
    """Communication of Evok with a section or an extension."""

    _label = None
    _attr_translation_key = "communication"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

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
