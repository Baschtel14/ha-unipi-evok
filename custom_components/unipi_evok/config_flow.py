"""Config, reauth, reconfigure and options flow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SSL, CONF_VERIFY_SSL
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .api import (
    EvokAuthError,
    EvokClient,
    EvokConnectionError,
    EvokError,
    controller_id,
    controller_name,
    has_pwm,
    is_controller_id,
)
from .const import (
    CONF_BUTTONS,
    CONF_DEVICE_STRUCTURE,
    CONF_DIMMABLE_OUTPUTS,
    CONF_HOLD_REPEAT,
    CONF_HOLD_TIME,
    CONF_INVERTED_INPUTS,
    CONF_OUTPUT_TYPE,
    CONF_PERCENT_INPUTS,
    CONF_PERCENT_OUTPUTS,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_USE_WEBSOCKET,
    DEFAULT_HOLD_REPEAT,
    DEFAULT_HOLD_TIME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_USE_WEBSOCKET,
    DEV_ANALOG_INPUT,
    DEV_ANALOG_OUTPUT,
    DEV_DIGITAL_INPUT,
    DEV_DIGITAL_OUTPUT,
    DOMAIN,
    STRUCTURE_PORTS,
    STRUCTURE_SECTIONS,
)

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

DISCOVERY_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PORT, default=DEFAULT_PORT): NumberSelector(
            NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
        ),
        vol.Optional(CONF_TOKEN): TOKEN_SELECTOR,
        vol.Required(CONF_SSL, default=False): bool,
        vol.Required(CONF_VERIFY_SSL, default=True): bool,
    }
)
CONNECTION_SCHEMA = vol.Schema({vol.Required(CONF_HOST): str}).extend(
    DISCOVERY_SCHEMA.schema
)


async def _async_validate(
    hass, data: Mapping[str, Any]
) -> tuple[str | None, list[dict[str, Any]]]:
    """Return an error key or None if the connection works, and the records."""
    session = async_get_clientsession(hass, verify_ssl=data.get(CONF_VERIFY_SSL, True))
    client = EvokClient(
        session,
        data[CONF_HOST],
        int(data[CONF_PORT]),
        data.get(CONF_TOKEN),
        data.get(CONF_SSL, False),
    )
    try:
        records = await client.async_get_all()
    except EvokAuthError:
        return "invalid_auth", []
    except EvokConnectionError:
        return "cannot_connect", []
    except EvokError:
        return "unknown", []
    return None if records else "no_devices", records


class EvokConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _discovered_host: str

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> EvokOptionsFlow:
        return EvokOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_PORT] = int(user_input[CONF_PORT])
            error, records = await self._async_check_new(user_input)
            if error is None:
                return self._async_create(user_input, records)
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(CONNECTION_SCHEMA, user_input),
            errors=errors,
        )

    async def _async_check_new(
        self, data: dict[str, Any]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        """Test the connection to a new controller, abort if it is configured."""
        self._async_abort_entries_match(
            {CONF_HOST: data[CONF_HOST], CONF_PORT: data[CONF_PORT]}
        )
        error, records = await _async_validate(self.hass, data)
        if error is None:
            # None without a serial number, an address is no unique ID
            await self.async_set_unique_id(
                controller_id(records), raise_on_progress=False
            )
            # The same controller with a new address
            self._abort_if_unique_id_configured(updates=data)
        return error, records

    @callback
    def _async_create(
        self, data: dict[str, Any], records: list[dict[str, Any]]
    ) -> ConfigFlowResult:
        return self.async_create_entry(
            title=controller_name(records, data[CONF_HOST]), data=data
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a new address or a new controller in the DHCP data."""
        unique_id = discovery_info.hostname.partition(".")[0]
        if not is_controller_id(unique_id):
            return self.async_abort(reason="cannot_connect")
        entry = await self.async_set_unique_id(unique_id)
        if entry and entry.state is ConfigEntryState.LOADED:
            # It looks for the new address only if the known one does not work
            await entry.runtime_data.async_request_refresh()
        # Reloads an entry which waits for a retry
        self._abort_if_unique_id_configured()

        client = EvokClient(
            async_get_clientsession(self.hass), discovery_info.ip, DEFAULT_PORT
        )
        if await client.async_get_version() is None:
            return self.async_abort(reason="cannot_connect")
        self._discovered_host = discovery_info.ip
        model, serial = unique_id.upper().rsplit("-SN", 1)
        self.context["title_placeholders"] = {"name": f"Unipi {model} SN{serial}"}
        return await self.async_step_dhcp_confirm()

    async def async_step_dhcp_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                **user_input,
                CONF_HOST: self._discovered_host,
                CONF_PORT: int(user_input[CONF_PORT]),
            }
            error, records = await self._async_check_new(data)
            if error is None:
                return self._async_create(data, records)
            errors["base"] = error
        return self.async_show_form(
            step_id="dhcp_confirm",
            data_schema=self.add_suggested_values_to_schema(DISCOVERY_SCHEMA, user_input),
            description_placeholders={
                **self.context["title_placeholders"],
                "host": self._discovered_host,
            },
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data = {**entry.data, CONF_TOKEN: user_input.get(CONF_TOKEN)}
            error, _ = await _async_validate(self.hass, data)
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: user_input.get(CONF_TOKEN)}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_TOKEN): TOKEN_SELECTOR}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            user_input[CONF_PORT] = int(user_input[CONF_PORT])
            error, records = await _async_validate(self.hass, user_input)
            if error:
                errors["base"] = error
            else:
                unique_id = controller_id(records)
                other = await self.async_set_unique_id(unique_id)
                if other and other.entry_id != entry.entry_id:
                    return self.async_abort(reason="already_configured")
                title = entry.title
                if title == f"Unipi ({entry.data[CONF_HOST]})":
                    title = controller_name(records, user_input[CONF_HOST])
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=unique_id,
                    title=title,
                    data_updates=user_input,
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )


def _select(translation_key: str, *options: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(options),
            mode=SelectSelectorMode.LIST,
            translation_key=translation_key,
        )
    )


def _milliseconds(minimum: int, maximum: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=50,
            unit_of_measurement="ms",
            mode=NumberSelectorMode.BOX,
        )
    )


def _short_name(dev: str, circuit: str, names: Mapping[str, str | None]) -> str:
    """Return a name like DI1.01, followed by the name given by the user."""
    short = f"{dev.upper()}{circuit.replace('_', '.')}"
    name = names.get(circuit)
    return f"{short} | {name}" if name else short


class EvokOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            for key in (CONF_SCAN_INTERVAL, CONF_HOLD_TIME, CONF_HOLD_REPEAT):
                user_input[key] = int(user_input[key])
            if user_input[CONF_USE_WEBSOCKET] or not user_input[CONF_BUTTONS]:
                # Not migrated yet if there was no connection since the update
                if output_type := self.config_entry.options.get(CONF_OUTPUT_TYPE):
                    user_input[CONF_OUTPUT_TYPE] = output_type
                return self.async_create_entry(data=user_input)
            errors[CONF_BUTTONS] = "websocket_required"
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_USE_WEBSOCKET, default=DEFAULT_USE_WEBSOCKET
                ): bool,
                vol.Required(
                    CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=3600,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_DEVICE_STRUCTURE, default=STRUCTURE_SECTIONS
                ): _select(CONF_DEVICE_STRUCTURE, STRUCTURE_SECTIONS, STRUCTURE_PORTS),
                vol.Optional(
                    CONF_DIMMABLE_OUTPUTS, default=list
                ): self._select_circuits(DEV_DIGITAL_OUTPUT, CONF_DIMMABLE_OUTPUTS),
                vol.Optional(
                    CONF_INVERTED_INPUTS, default=list
                ): self._select_circuits(DEV_DIGITAL_INPUT, CONF_INVERTED_INPUTS),
                vol.Optional(CONF_BUTTONS, default=list): self._select_circuits(
                    DEV_DIGITAL_INPUT, CONF_BUTTONS
                ),
                vol.Required(CONF_HOLD_TIME, default=DEFAULT_HOLD_TIME): _milliseconds(
                    200, 5000
                ),
                vol.Required(
                    CONF_HOLD_REPEAT, default=DEFAULT_HOLD_REPEAT
                ): _milliseconds(0, 5000),
                vol.Optional(CONF_PERCENT_INPUTS, default=list): self._select_circuits(
                    DEV_ANALOG_INPUT, CONF_PERCENT_INPUTS
                ),
                vol.Optional(CONF_PERCENT_OUTPUTS, default=list): self._select_circuits(
                    DEV_ANALOG_OUTPUT, CONF_PERCENT_OUTPUTS
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or self.config_entry.options
            ),
            errors=errors,
        )

    @callback
    def _select_circuits(self, dev: str, option: str) -> SelectSelector:
        """Select inputs or outputs, without a connection only the selected ones."""
        entry = self.config_entry
        circuits = set(entry.options.get(option, ()))
        aliases: dict[str, str | None] = {}
        if entry.state is ConfigEntryState.LOADED:
            for (rec_dev, circuit), rec in entry.runtime_data.data.items():
                if rec_dev == dev and (dev != DEV_DIGITAL_OUTPUT or has_pwm(rec)):
                    circuits.add(circuit)
                    aliases[circuit] = rec.get("alias")
        names = aliases | self._user_names(dev)
        return SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(
                        value=circuit, label=_short_name(dev, circuit, names)
                    )
                    for circuit in sorted(circuits)
                ],
                multiple=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )

    @callback
    def _user_names(self, dev: str) -> dict[str, str]:
        """Return the names the user gave the entities or devices, by circuit."""
        entry_id = self.config_entry.entry_id
        prefix = f"{entry_id}_{dev}_"
        devices = dr.async_get(self.hass)
        names: dict[str, str] = {}
        for entity in er.async_entries_for_config_entry(
            er.async_get(self.hass), entry_id
        ):
            if not entity.unique_id.startswith(prefix):
                continue
            name = entity.name
            if not name and entity.device_id:
                device = devices.async_get(entity.device_id)
                # Only a device of the port itself, not of its section
                if device and (DOMAIN, entity.unique_id) in device.identifiers:
                    name = device.name_by_user
            if name:
                names[entity.unique_id.removeprefix(prefix)] = name
        return names
