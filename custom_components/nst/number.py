"""Number platform for NST integration (gain control)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import make_device_info
from .const import DOMAIN
from .coordinator import NstDataCoordinator
from .models import CoordinatorSnapshot


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up NST number entities from config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: NstDataCoordinator = runtime.coordinator

    entities = [
        NstGroupGainNumber(coordinator, entry, group.group_id, group.name)
        for group in coordinator.data.resolved_groups
    ]
    async_add_entities(entities)


class NstGroupGainNumber(CoordinatorEntity[NstDataCoordinator], NumberEntity):
    """Per-group gain control."""

    _attr_has_entity_name = True
    _attr_native_min_value = -30.0
    _attr_native_max_value = 15.0
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = "dB"
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:volume-medium"

    def __init__(
        self,
        coordinator: NstDataCoordinator,
        entry: ConfigEntry,
        group_id: str,
        group_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._group_id = group_id
        host = entry.data["host"]
        port = entry.data["port"]
        self._attr_unique_id = f"{host}:{port}:group_gain:{group_id}"
        self._attr_name = f"{group_name} Gain"

    @property
    def device_info(self):
        data: CoordinatorSnapshot = self.coordinator.data
        model = f"Type {data.device_info.device_type}"
        return make_device_info(self._entry, model=model)

    def _get_channel_indices(self) -> list[int]:
        for group in self.coordinator.data.resolved_groups:
            if group.group_id == self._group_id:
                return group.absolute_channel_indices
        return []

    @property
    def native_value(self) -> float | None:
        group_state = self.coordinator.data.group_states.get(self._group_id)
        if group_state is None:
            return None
        return group_state.volume_db

    async def async_set_native_value(self, value: float) -> None:
        """Set gain for all channels in the group."""
        gain_hundredths = int(round(value * 100))
        indices = self._get_channel_indices()
        if indices:
            await self.coordinator.api.set_channel_gain(
                [(idx, gain_hundredths) for idx in indices]
            )
            self._attr_native_value = value
            self.async_write_ha_state()
