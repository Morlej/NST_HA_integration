"""Switch platform for NST integration (mute control)."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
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
    """Set up NST switch entities from config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: NstDataCoordinator = runtime.coordinator

    entities: list[SwitchEntity] = [NstGlobalMuteSwitch(coordinator, entry)]

    for group in coordinator.data.resolved_groups:
        entities.append(
            NstGroupMuteSwitch(coordinator, entry, group.group_id, group.name)
        )

    async_add_entities(entities)


class NstGlobalMuteSwitch(CoordinatorEntity[NstDataCoordinator], SwitchEntity):
    """Global mute switch."""

    _attr_has_entity_name = True
    _attr_name = "Global Mute"

    def __init__(self, coordinator: NstDataCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        host = entry.data["host"]
        port = entry.data["port"]
        self._attr_unique_id = f"{host}:{port}:global_mute_switch"

    @property
    def device_info(self):
        data: CoordinatorSnapshot = self.coordinator.data
        model = f"Type {data.device_info.device_type}"
        return make_device_info(self._entry, model=model)

    @property
    def is_on(self) -> bool | None:
        mutes = self.coordinator.data.mutes
        if not mutes:
            return None
        return all(mutes)

    @property
    def icon(self) -> str:
        return "mdi:volume-off" if self.is_on else "mdi:volume-high"

    async def async_turn_on(self, **kwargs) -> None:
        """Activate global mute."""
        await self.coordinator.api.set_global_mute(True)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        """Deactivate global mute."""
        await self.coordinator.api.set_global_mute(False)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()


class NstGroupMuteSwitch(CoordinatorEntity[NstDataCoordinator], SwitchEntity):
    """Per-group mute switch."""

    _attr_has_entity_name = True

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
        self._attr_unique_id = f"{host}:{port}:group_mute_switch:{group_id}"
        self._attr_name = f"{group_name} Mute"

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
    def is_on(self) -> bool | None:
        group_state = self.coordinator.data.group_states.get(self._group_id)
        if group_state is None:
            return None
        return group_state.muted

    @property
    def icon(self) -> str:
        return "mdi:volume-off" if self.is_on else "mdi:volume-high"

    async def async_turn_on(self, **kwargs) -> None:
        """Mute the group."""
        indices = self._get_channel_indices()
        if indices:
            await self.coordinator.api.set_channel_mute(
                [(idx, True) for idx in indices]
            )
            self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        """Unmute the group."""
        indices = self._get_channel_indices()
        if indices:
            await self.coordinator.api.set_channel_mute(
                [(idx, False) for idx in indices]
            )
            self.async_write_ha_state()
