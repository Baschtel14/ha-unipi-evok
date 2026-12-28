"""Unipi Neuron / Patron / Axon via Evok 3.x."""

from __future__ import annotations

from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SSL,
    CONF_VERIFY_SSL,
    Platform,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    EvokClient,
    controller_id,
    controller_name,
    has_pwm,
    is_controller_id,
)
from .const import (
    CONF_DIMMABLE_OUTPUTS,
    CONF_OUTPUT_TYPE,
    CONF_TOKEN,
    CONF_USE_WEBSOCKET,
    DEFAULT_USE_WEBSOCKET,
    DEV_DEVICE_INFO,
    DEV_DIGITAL_INPUT,
    DEV_DIGITAL_OUTPUT,
    DEV_LED,
    DEV_MODBUS_SLAVE,
    DOMAIN,
    OUTPUT_LIGHT,
)
from .coordinator import EvokConfigEntry, EvokCoordinator
from .entity import device_model

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: EvokConfigEntry) -> bool:
    _identify_by_registry(hass, entry)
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
        name=controller_name(coordinator.data.values(), entry.data[CONF_HOST]),
        serial_number=str(info["sn"]) if info.get("sn") else None,
        sw_version=coordinator.evok_version,
        configuration_url=coordinator.client.web_url,
    )
    coordinator.hub_device_id = hub.id
    _remove_misplaced_children(registry, entry)
    _remove_led_switches(hass, entry)
    _migrate_output_type(hass, entry)
    _remove_replaced_entities(hass, entry)

    @callback
    def _update_version() -> None:
        """Follow an update of Evok without a reload."""
        device = registry.async_get(hub.id)
        if device and device.sw_version != coordinator.evok_version:
            registry.async_update_device(hub.id, sw_version=coordinator.evok_version)

    entry.async_on_unload(coordinator.async_add_listener(_update_version))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_empty_children(hass, entry)

    if entry.options.get(CONF_USE_WEBSOCKET, DEFAULT_USE_WEBSOCKET):
        entry.async_create_background_task(
            hass, coordinator.async_run_websocket(), f"{DOMAIN}_websocket"
        )

    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    return True


@callback
def _identify_by_registry(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Replace the former unique ID host:port without a connection.

    The address can have changed before the first start with a version that uses
    the serial number, the controller is then only found by its ID.
    """
    if is_controller_id(entry.unique_id):
        return
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if (DOMAIN, entry.entry_id) not in device.identifiers or not device.model:
            continue
        info = {
            "dev": DEV_DEVICE_INFO,
            "model": device.model.split()[-1],
            "sn": device.serial_number,
        }
        _set_unique_id(hass, entry, controller_id([info]))


@callback
def _set_unique_id(
    hass: HomeAssistant, entry: EvokConfigEntry, unique_id: str | None
) -> None:
    """Set the ID of the controller, never replace it by nothing."""
    if entry.unique_id == unique_id:
        return
    if unique_id is None and is_controller_id(entry.unique_id):
        return
    if unique_id and hass.config_entries.async_entry_for_domain_unique_id(
        DOMAIN, unique_id
    ):
        return
    hass.config_entries.async_update_entry(entry, unique_id=unique_id)


@callback
def _identify_by_serial_number(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Replace the former unique ID host:port and title, the address can change."""
    records = entry.runtime_data.data.values()
    host = entry.data[CONF_HOST]
    if entry.title == f"Unipi ({host})":
        hass.config_entries.async_update_entry(
            entry, title=controller_name(records, host)
        )
    _set_unique_id(hass, entry, controller_id(records))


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


@callback
def _remove_led_switches(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Remove the switches of the user LEDs, since 1.3.0 they are lights."""
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_{DEV_LED}_"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain == Platform.SWITCH and entity.unique_id.startswith(prefix):
            registry.async_remove(entity.entity_id)


@callback
def _migrate_output_type(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Replace the former option for all digital outputs by the selection."""
    if CONF_OUTPUT_TYPE not in entry.options:
        return
    options = dict(entry.options)
    if options.pop(CONF_OUTPUT_TYPE) == OUTPUT_LIGHT:
        outputs = set(options.get(CONF_DIMMABLE_OUTPUTS, ()))
        outputs.update(
            circuit
            for (dev, circuit), rec in entry.runtime_data.data.items()
            if dev == DEV_DIGITAL_OUTPUT and has_pwm(rec)
        )
        # Lights of an extension that is missing at the moment
        prefix = f"{entry.entry_id}_{DEV_DIGITAL_OUTPUT}_"
        outputs.update(
            entity.unique_id.removeprefix(prefix)
            for entity in er.async_entries_for_config_entry(
                er.async_get(hass), entry.entry_id
            )
            if entity.domain == Platform.LIGHT and entity.unique_id.startswith(prefix)
        )
        options[CONF_DIMMABLE_OUTPUTS] = sorted(outputs)
    hass.config_entries.async_update_entry(entry, options=options)


@callback
def _remove_replaced_entities(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Remove the entities of the other type of digital inputs and outputs."""
    registry = er.async_get(hass)
    coordinator = entry.runtime_data
    for (dev, circuit), rec in coordinator.data.items():
        unique_id = f"{entry.entry_id}_{dev}_{circuit}"
        if dev == DEV_DIGITAL_INPUT:
            button = coordinator.is_button(rec)
            replaced = [
                (Platform.BINARY_SENSOR if button else Platform.EVENT, unique_id)
            ]
        elif dev != DEV_DIGITAL_OUTPUT:
            continue
        elif not coordinator.is_dimmable_light(rec):
            replaced = [(Platform.LIGHT, unique_id)]
        else:
            replaced = [
                (Platform.SWITCH, unique_id),
                (Platform.NUMBER, f"{unique_id}_pwm_duty"),
            ]
        for platform, old_id in replaced:
            if entity_id := registry.async_get_entity_id(platform, DOMAIN, old_id):
                registry.async_remove(entity_id)


@callback
def _remove_empty_children(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    """Remove the child devices of the other device structure.

    The platforms have moved the entities, so they keep their IDs and settings.
    """
    registry = dr.async_get(hass)
    used = {
        entity.device_id
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    }
    for device in dr.async_child_entries_for_config_entry(registry, entry.entry_id):
        if device.id not in used:
            registry.async_remove_device(device.id)


async def _async_reload_on_update(hass: HomeAssistant, entry: EvokConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EvokConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
