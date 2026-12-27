"""Digital inputs."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_DIGITAL_INPUT
from .coordinator import EvokConfigEntry
from .entity import EvokEntity, async_add_dynamic_entities, to_bool

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry, async_add_entities, frozenset({DEV_DIGITAL_INPUT}), EvokBinarySensor
    )


class EvokBinarySensor(EvokEntity, BinarySensorEntity):
    _label = "Digital input"

    @property
    def is_on(self) -> bool | None:
        rec = self.record
        return None if rec is None else to_bool(rec.get("value"))
