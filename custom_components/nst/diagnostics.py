"""Diagnostics support for NST integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import DOMAIN


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
) -> dict:
    """Return diagnostics for a config entry."""
    runtime = hass.data[DOMAIN][config_entry.entry_id]
    coordinator = runtime.coordinator

    data = coordinator.data
    options = dict(config_entry.options)

    masked_data = dict(config_entry.data)
    if CONF_HOST in masked_data:
        masked_data[CONF_HOST] = "REDACTED"

    return {
        "entry": {
            "entry_id": config_entry.entry_id,
            "title": config_entry.title,
            "data": masked_data,
            "options": options,
        },
        "device_info": {
            "device_type": data.device_info.device_type,
            "num_inputs": data.device_info.num_inputs,
            "num_outputs": data.device_info.num_outputs,
            "device_name": data.device_info.device_name,
        },
        "channel_count": len(data.channel_names),
        "used_presets_count": len(data.used_presets),
        "resolved_groups": [
            {
                "group_id": group.group_id,
                "name": group.name,
                "output_indices_1based": group.output_indices_1based,
                "absolute_channel_indices": group.absolute_channel_indices,
                "unresolved_entries": group.unresolved_entries,
            }
            for group in data.resolved_groups
        ],
        "invalid_groups": data.invalid_groups,
        "last_update_success": coordinator.last_update_success,
        "last_update_success_time": coordinator.last_update_success_time,
    }
