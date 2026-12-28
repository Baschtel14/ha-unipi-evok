"""Base entity and dynamic entity discovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import EvokAuthError, EvokError, Key
from .const import (
    DEV_ANALOG_INPUT,
    DEV_ANALOG_OUTPUT,
    DEV_DEVICE_INFO,
    DEV_DIGITAL_INPUT,
    DEV_DIGITAL_OUTPUT,
    DEV_LED,
    DEV_MODBUS_SLAVE,
    DEV_RELAY,
    DEV_TEMPERATURE,
    DOMAIN,
)
from .coordinator import EvokConfigEntry, EvokCoordinator

LABELS = {
    DEV_ANALOG_INPUT: "Analog input",
    DEV_ANALOG_OUTPUT: "Analog output",
    DEV_DIGITAL_INPUT: "Digital input",
    DEV_DIGITAL_OUTPUT: "Digital output",
    DEV_LED: "User LED",
    DEV_RELAY: "Relay",
    DEV_TEMPERATURE: "Temperature",
}
PORT_DEVS = {
    DEV_ANALOG_INPUT,
    DEV_ANALOG_OUTPUT,
    DEV_DIGITAL_INPUT,
    DEV_DIGITAL_OUTPUT,
    DEV_RELAY,
}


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


def circuit_name(coordinator: EvokCoordinator, key: Key) -> str:
    """Return the alias of a circuit or a name like Relay 2.01."""
    dev, circuit = key
    alias = coordinator.data.get(key, {}).get("alias")
    return alias or f"{LABELS[dev]} {circuit.replace('_', '.')}"


def is_port_device(coordinator: EvokCoordinator, key: Key) -> bool:
    """Return if the circuit has its own device."""
    return coordinator.port_devices and key[0] in PORT_DEVS


def device_info(coordinator: EvokCoordinator, key: Key) -> DeviceInfo | ChildDeviceInfo:
    """Return the device of a record: controller, section, port or extension."""
    unit = unit_of(key)
    if not is_port_device(coordinator, key):
        return unit_device_info(coordinator, unit)
    entry_id = coordinator.config_entry.entry_id
    parent_id = coordinator.hub_device_id
    if unit is not None and not coordinator.is_section(unit):
        # The extension has to exist before its ports
        registry = dr.async_get(coordinator.hass)
        parent_id = registry.async_get_or_create(
            config_entry_id=entry_id, **unit_device_info(coordinator, unit)
        ).id
    return ChildDeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_{key[0]}_{key[1]}")},
        name=circuit_name(coordinator, key),
        parent_device_id=parent_id,
    )


def unit_device_info(
    coordinator: EvokCoordinator, unit: str | None
) -> DeviceInfo | ChildDeviceInfo:
    """Return the device of a Modbus unit, None is the controller."""
    entry_id = coordinator.config_entry.entry_id
    # Without section devices the rest of a section belongs to the controller
    if unit is None or (coordinator.port_devices and coordinator.is_section(unit)):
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

    def __init__(self, coordinator: EvokCoordinator, key: Key) -> None:
        super().__init__(coordinator)
        self._key = key
        dev, circuit = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{dev}_{circuit}"
        self._attr_device_info = device_info(coordinator, key)
        # Without a label the name comes from the translations
        if dev in LABELS:
            self._set_name(
                None
                if is_port_device(coordinator, key)
                else circuit_name(coordinator, key)
            )

    def _set_name(self, circuit: str | None) -> None:
        """Set the name, None if the device already has the name of the circuit."""
        self._attr_name = circuit

    @property
    def record(self) -> dict[str, Any] | None:
        return self.coordinator.data.get(self._key) if self.coordinator.data else None

    @property
    def available(self) -> bool:
        rec = self.record
        return super().available and rec is not None and not rec.get("lost", False)

    async def _async_write(self, **params: Any) -> None:
        """Set parameters of the circuit, e.g. value=1."""
        rec = self.record or {}
        dev = str(rec.get("dev", self._key[0]))
        try:
            state = await self.coordinator.async_write(dev, self._key[1], params)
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
        # Evok can round a value, but older versions return the state before the write
        for param, value in params.items():
            if state.get(param) in (None, rec.get(param)):
                state = {**state, param: value}
        self.coordinator.async_merge([{**state, "dev": dev, "circuit": self._key[1]}])


class EvokPropertyEntity(EvokEntity):
    """A further property of a circuit, e.g. the counter of an input.

    Not everyone needs them, so they are disabled by default.
    """

    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: EvokCoordinator, key: Key, prop: str) -> None:
        self._attr_translation_key = prop
        super().__init__(coordinator, key)
        self._attr_unique_id = f"{self._attr_unique_id}_{prop}"

    def _set_name(self, circuit: str | None) -> None:
        self._attr_translation_placeholders = {"circuit": circuit or ""}

    @property
    def name(self) -> str | None:
        """Return the translated name, it starts with the circuit if it has one."""
        if not isinstance(name := super().name, str):
            return name
        name = name.strip()
        return name[:1].upper() + name[1:]

    async def _async_write(self, **params: Any) -> None:
        await super()._async_write(**params)
        # The setting can change other values and circuits, too, e.g. the unit or
        # the PWM frequency of the other outputs of the group
        await self.coordinator.async_request_refresh()


@callback
def async_add_dynamic_entities(
    entry: EvokConfigEntry,
    async_add_entities: AddEntitiesCallback,
    devs: frozenset[str],
    factory: Callable[[EvokCoordinator, Key], Entity],
    supported: Callable[[dict[str, Any]], bool] = lambda rec: True,
) -> None:
    """Add entities now and whenever new circuits show up."""
    coordinator = entry.runtime_data
    known: set[Key] = set()

    @callback
    def _add() -> None:
        new = []
        for key, rec in (coordinator.data or {}).items():
            if key[0] in devs and key not in known and supported(rec):
                known.add(key)
                new.append(factory(coordinator, key))
        if new:
            async_add_entities(new)

    _add()
    entry.async_on_unload(coordinator.async_add_listener(_add))
