"""Mode of the analog inputs and outputs."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEV_ANALOG_INPUT, DEV_ANALOG_OUTPUT
from .coordinator import EvokConfigEntry
from .entity import EvokPropertyEntity, async_add_dynamic_entities

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: EvokConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_dynamic_entities(
        entry,
        async_add_entities,
        frozenset({DEV_ANALOG_INPUT, DEV_ANALOG_OUTPUT}),
        lambda coordinator, key: EvokAnalogMode(coordinator, key, "analog_mode"),
        lambda rec: len(rec.get("modes") or ()) > 1,
    )


class EvokAnalogMode(EvokPropertyEntity, SelectEntity):
    """Mode of an analog input or output, e.g. voltage or current."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def _modes(self) -> dict[str, str]:
        """Map the options to the modes of Evok, translations need lower case."""
        return {mode.lower(): mode for mode in (self.record or {}).get("modes") or ()}

    @property
    def options(self) -> list[str]:
        return list(self._modes)

    @property
    def current_option(self) -> str | None:
        mode = (self.record or {}).get("mode")
        return mode.lower() if mode else None

    async def async_select_option(self, option: str) -> None:
        await self._async_write(mode=self._modes[option])
