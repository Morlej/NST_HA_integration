"""NST integration setup."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from .api import NstApiClient
from .const import DOMAIN, PLATFORMS
from .coordinator import NstDataCoordinator


@dataclass(slots=True)
class NstRuntimeData:
    """Runtime state for one config entry."""

    api: NstApiClient
    coordinator: NstDataCoordinator


NstConfigEntry = ConfigEntry[NstRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: NstConfigEntry) -> bool:
    """Set up NST from config entry."""
    api = NstApiClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
    coordinator = NstDataCoordinator(hass, api, entry)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = NstRuntimeData(api=api, coordinator=coordinator)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = entry.runtime_data
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NstConfigEntry) -> bool:
    """Unload NST config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: NstConfigEntry) -> None:
    """Reload config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)


def make_device_info(entry: ConfigEntry, model: str | None = None) -> DeviceInfo:
    """Build HA device info for NST entities."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    unique = f"{host}:{port}"
    name = entry.data.get("friendly_name") or f"NST {unique}"

    return DeviceInfo(
        identifiers={(DOMAIN, unique)},
        name=name,
        manufacturer="NST Audio",
        model=model or "NST DSP",
        configuration_url=f"http://{host}",
    )
