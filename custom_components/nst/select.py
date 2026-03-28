"""Select platform for NST integration (preset recall)."""

from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import make_device_info
from .const import DOMAIN
from .coordinator import NstDataCoordinator
from .models import CoordinatorSnapshot

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up NST select entities from config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: NstDataCoordinator = runtime.coordinator

    if coordinator.data.used_presets:
        async_add_entities([NstPresetSelect(coordinator, entry)])


class NstPresetSelect(CoordinatorEntity[NstDataCoordinator], SelectEntity):
    """Preset recall select entity."""

    _attr_has_entity_name = True
    _attr_name = "Preset"
    _attr_icon = "mdi:playlist-play"

    def __init__(self, coordinator: NstDataCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        host = entry.data["host"]
        port = entry.data["port"]
        self._attr_unique_id = f"{host}:{port}:preset_select"
        self._update_options()

    @property
    def device_info(self):
        data: CoordinatorSnapshot = self.coordinator.data
        model = data.device_info.device_type_name
        return make_device_info(self._entry, model=model)

    def _update_options(self) -> None:
        self._preset_map: dict[str, int] = {}
        self._index_to_label: dict[int, str] = {}
        options: list[str] = []
        for preset in self.coordinator.data.used_presets:
            label = f"{preset.index_1based}: {preset.name}"
            options.append(label)
            self._preset_map[label] = preset.index_0based
            self._index_to_label[preset.index_0based] = label
        self._attr_options = options

    def _handle_coordinator_update(self) -> None:
        self._update_options()
        active_index = self.coordinator.data.active_preset_index
        if active_index is not None:
            self._attr_current_option = self._index_to_label.get(active_index)
        super()._handle_coordinator_update()

    async def async_select_option(self, option: str) -> None:
        """Recall the selected preset."""
        index = self._preset_map.get(option)
        if index is None:
            _LOGGER.warning("Unknown preset option: %s", option)
            return
        await self.coordinator.api.recall_preset(index)
        preset = next(
            (p for p in self.coordinator.data.used_presets if p.index_0based == index),
            None,
        )
        self.coordinator.record_active_preset(index, preset.name if preset else option)
        self._attr_current_option = option
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()
