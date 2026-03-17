"""Binary sensor platform for NST integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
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
    """Set up NST binary sensors from config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: NstDataCoordinator = runtime.coordinator

    entities = [
        NstGroupMuteBinarySensor(coordinator, entry, group.group_id, group.name)
        for group in coordinator.data.resolved_groups
    ]
    async_add_entities(entities)


class NstBaseBinaryEntity(CoordinatorEntity[NstDataCoordinator], BinarySensorEntity):
    """Base NST binary sensor entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: NstDataCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self):
        data: CoordinatorSnapshot = self.coordinator.data
        model = f"Type {data.device_info.device_type}"
        return make_device_info(self._entry, model=model)


class NstGroupMuteBinarySensor(NstBaseBinaryEntity):
    """Read-only binary sensor for a configured output group mute state."""

    def __init__(
        self,
        coordinator: NstDataCoordinator,
        entry: ConfigEntry,
        group_id: str,
        group_name: str,
    ) -> None:
        super().__init__(coordinator, entry)
        host = entry.data["host"]
        port = entry.data["port"]
        self._group_id = group_id
        self._attr_unique_id = f"{host}:{port}:group_muted:{group_id}"
        self._attr_name = f"{group_name} Muted"

    @property
    def is_on(self) -> bool | None:
        group_state = self.coordinator.data.group_states.get(self._group_id)
        if group_state is None:
            return None
        return group_state.muted
