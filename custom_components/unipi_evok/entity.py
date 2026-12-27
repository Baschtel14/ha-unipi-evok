"""Base entity and dynamic entity discovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import EvokAuthError, EvokError, Key
from .const import DEV_DEVICE_INFO, DEV_MODBUS_SLAVE, DEV_TEMPERATURE, DOMAIN
from .coordinator import EvokConfigEntry, EvokCoordinator


def to_bool(value: Any) -> bool:
    """Interpret Evok values (0/1, "0"/"1", bool) as bool."""
    try:
        return float(value) != 0
    except (TypeError, ValueError):
        return str(value).lower() in ("true", "on")


def device_model(info: dict[str, Any]) -> str | None:
    """Return the model of a device_info record, e.g. Neuron M203."""
    parts = [info.get("family"), info.get("model")]
    return " ".join(str(p) for p in parts if p and p != "unknown") or None


def unit_of(key: Key) -> str | None:
    """Return the Modbus unit of a record, None if it belongs to the controller."""
    dev, circuit = key
    if dev == DEV_MODBUS_SLAVE:
        return circuit
    if dev == DEV_TEMPERATURE or "_" not in circuit:
        return None
    return circuit.rsplit("_", 1)[0]


def device_info(coordinator: EvokCoordinator, key: Key) -> DeviceInfo | ChildDeviceInfo:
    """Return the device of a record: the controller, a section or an extension."""
    entry_id = coordinator.config_entry.entry_id
    unit = unit_of(key)
    if unit is None:
        return DeviceInfo(identifiers={(DOMAIN, entry_id)})
    identifiers = {(DOMAIN, f"{entry_id}_{unit}")}
    if coordinator.is_section(unit):
        return ChildDeviceInfo(
            identifiers=identifiers,
            translation_key="section",
            translation_placeholders={"number": unit},
            parent_device_id=coordinator.hub_device_id,
        )
    # Extensions (e.g. xS51) are separate products behind the controller
    info = coordinator.data.get((DEV_DEVICE_INFO, unit), {})
    return DeviceInfo(
        identifiers=identifiers,
        name=f"Unipi unit {unit}",
        manufacturer="Unipi technology",
        model=device_model(info),
        serial_number=str(info["sn"]) if info.get("sn") else None,
        via_device_id=coordinator.hub_device_id,
    )


class EvokControllerEntity(CoordinatorEntity[EvokCoordinator]):
    """Entity of the controller itself, without a circuit."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EvokCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})


class EvokEntity(CoordinatorEntity[EvokCoordinator]):
    """Entity for one (dev, circuit) pair."""

    _attr_has_entity_name = True
    # None takes the name from the translations
    _label: str | None = "Circuit"

    def __init__(self, coordinator: EvokCoordinator, key: Key) -> None:
        super().__init__(coordinator)
        self._key = key
        dev, circuit = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{dev}_{circuit}"
        if self._label is not None:
            alias = (self.record or {}).get("alias")
            self._attr_name = alias or f"{self._label} {circuit.replace('_', '.')}"
        self._attr_device_info = device_info(coordinator, key)

    @property
    def record(self) -> dict[str, Any] | None:
        return self.coordinator.data.get(self._key) if self.coordinator.data else None

    @property
    def available(self) -> bool:
        rec = self.record
        return super().available and rec is not None and not rec.get("lost", False)

    async def _async_write(self, value: Any) -> None:
        rec = self.record or {}
        dev = str(rec.get("dev", self._key[0]))
        try:
            await self.coordinator.client.async_set(dev, self._key[1], value)
        except EvokAuthError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="write_denied"
            ) from err
        except EvokError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self.coordinator.async_merge(
            [{"dev": dev, "circuit": self._key[1], "value": value}]
        )


@callback
def async_add_dynamic_entities(
    entry: EvokConfigEntry,
    async_add_entities: AddEntitiesCallback,
    devs: frozenset[str],
    factory: Callable[[EvokCoordinator, Key], Entity],
) -> None:
    """Add entities now and whenever new circuits show up."""
    coordinator = entry.runtime_data
    known: set[Key] = set()

    @callback
    def _add() -> None:
        new = []
        for key in coordinator.data or {}:
            if key[0] in devs and key not in known:
                known.add(key)
                new.append(factory(coordinator, key))
        if new:
            async_add_entities(new)

    _add()
    entry.async_on_unload(coordinator.async_add_listener(_add))
