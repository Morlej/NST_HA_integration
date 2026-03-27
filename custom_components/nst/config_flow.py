"""Config flow for NST integration."""

from __future__ import annotations

import json
import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .api import NstAckError, NstApiClient, NstCommunicationError, NstProtocolError
from .const import (
    CONF_FRIENDLY_NAME,
    CONF_OUTPUT_GROUPS,
    CONF_OUTPUT_GROUPS_JSON,
    CONF_POLL_INTERVAL,
    CONF_PRESET_REFRESH_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_PRESET_REFRESH_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class NstConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """NST config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            port = user_input[CONF_PORT]
            unique_id = f"{host}:{port}"

            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            api = NstApiClient(host, port)
            try:
                device = await api.get_device_info()
            except (NstCommunicationError, NstProtocolError, NstAckError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected exception validating NST device")
                errors["base"] = "unknown"
            else:
                if not device.is_supported:
                    errors["base"] = "unsupported_device"
                    _LOGGER.warning(
                        "Unsupported NST device type: %s (%s)",
                        device.device_type_name,
                        device.device_type,
                    )
                else:
                    title = user_input.get(CONF_FRIENDLY_NAME) or device.device_name or unique_id
                    return self.async_create_entry(title=title, data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_FRIENDLY_NAME, default=""): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return NstOptionsFlow(config_entry)


class NstOptionsFlow(config_entries.OptionsFlow):
    """NST options flow."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            options = dict(self._config_entry.options)
            options[CONF_POLL_INTERVAL] = user_input[CONF_POLL_INTERVAL]
            options[CONF_PRESET_REFRESH_INTERVAL] = user_input[CONF_PRESET_REFRESH_INTERVAL]

            raw_groups = user_input.get(CONF_OUTPUT_GROUPS_JSON, "").strip()
            if raw_groups:
                try:
                    parsed = json.loads(raw_groups)
                    if not isinstance(parsed, list):
                        raise ValueError("Output groups JSON must be a list")
                    options[CONF_OUTPUT_GROUPS] = parsed
                except (ValueError, json.JSONDecodeError):
                    errors[CONF_OUTPUT_GROUPS_JSON] = "invalid_output_groups_json"
            elif CONF_OUTPUT_GROUPS not in options:
                options[CONF_OUTPUT_GROUPS] = []

            if not errors:
                return self.async_create_entry(title="", data=options)

        existing_groups = self._config_entry.options.get(CONF_OUTPUT_GROUPS, [])
        groups_default = json.dumps(existing_groups, indent=2) if existing_groups else "[]"

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_POLL_INTERVAL,
                    default=self._config_entry.options.get(
                        CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                    ),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=120)),
                vol.Required(
                    CONF_PRESET_REFRESH_INTERVAL,
                    default=self._config_entry.options.get(
                        CONF_PRESET_REFRESH_INTERVAL,
                        DEFAULT_PRESET_REFRESH_INTERVAL,
                    ),
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
                vol.Optional(CONF_OUTPUT_GROUPS_JSON, default=groups_default): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
