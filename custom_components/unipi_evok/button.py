"""Reset of the input counters."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_DIGITAL_INPUT
from .coordinator import EvokConfigEntry
from .entity import EvokPropertyEntity, async_add_dynamic_entities

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_DIGITAL_INPUT}),
        lambda coordinator, key: EvokCounterReset(coordinator, key, "counter_reset"),
        lambda rec: rec.get("counter") is not None,
    )


class EvokCounterReset(EvokPropertyEntity, ButtonEntity):
    """Set the counter of a digital input to 0."""

    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self._async_write(counter=0)
