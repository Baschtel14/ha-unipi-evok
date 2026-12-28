"""Unipi Neuron / Patron / Axon via Evok 3.x."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SSL, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EvokClient, controller_id
from .const import (
    CONF_TOKEN,
    CONF_USE_WEBSOCKET,
    DEFAULT_USE_WEBSOCKET,
    DEV_MODBUS_SLAVE,
    DOMAIN,
)
from .coordinator import EvokConfigEntry, EvokCoordinator
from .entity import device_model

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: EvokConfigEntry) -> bool:
    session = async_get_clientsession(
        hass, verify_ssl=entry.data.get(CONF_VERIFY_SSL, True)
    )
    client = EvokClient(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data.get(CONF_TOKEN),
        entry.data.get(CONF_SSL, False),
    )
    coordinator = EvokCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _identify_by_serial_number(hass, entry)

    registry = dr.async_get(hass)
    info = coordinator.controller_info
    hub = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer="Unipi technology",
        model=device_model(info),
        name=f"Unipi ({entry.data[CONF_HOST]})",
        serial_number=str(info["sn"]) if info.get("sn") else None,
        sw_version=coordinator.evok_version,
        configuration_url=client.base_url,
    )
    coordinator.hub_device_id = hub.id
    _remove_misplaced_children(registry, entry)

    @callback
    def _update_version() -> None:
        """Follow an update of Evok without a reload."""
        device = registry.async_get(hub.id)
        if device and device.sw_version != coordinator.evok_version:
            registry.async_update_device(hub.id, sw_version=coordinator.evok_version)

    entry.async_on_unload(coordinator.async_add_listener(_update_version))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if entry.options.get(CONF_USE_WEBSOCKET, DEFAULT_USE_WEBSOCKET):
        entry.async_create_background_task(
            hass, coordinator.async_run_websocket(), f"{DOMAIN}_websocket"
        )

    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    return True


@callback
def _identify_by_serial_number(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Replace the former unique ID host:port, the address can change."""
    unique_id = controller_id(entry.runtime_data.data.values())
    if unique_id is None or entry.unique_id == unique_id:
        return
    if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id):
        return
    hass.config_entries.async_update_entry(entry, unique_id=unique_id)


@callback
def _remove_misplaced_children(
    registry: dr.DeviceRegistry, entry: EvokConfigEntry
) -> None:
    """Remove child devices which are extensions, e.g. named by a number.

    A child device can not be converted to a main device. The entities add the
    device again, Home Assistant then restores their settings.
    """
    coordinator = entry.runtime_data
    units = {circuit for dev, circuit in coordinator.data if dev == DEV_MODBUS_SLAVE}
    for unit in units:
        if coordinator.is_section(unit):
            continue
        child = registry.async_get_child_device_by_identifier(
            (DOMAIN, f"{entry.entry_id}_{unit}"), entry.entry_id
        )
        if child is not None:
            registry.async_remove_device(child.id)


async def _async_reload_on_update(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EvokConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
