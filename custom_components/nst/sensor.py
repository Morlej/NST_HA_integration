"""Sensor platform for NST integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import make_device_info
from .const import ATTR_USED_PRESETS, DOMAIN
from .coordinator import NstDataCoordinator
from .models import CoordinatorSnapshot


@dataclass(frozen=True, kw_only=True)
class NstSensorEntityDescription(SensorEntityDescription):
    """NST sensor description."""

    value_key: str


STATIC_SENSOR_DESCRIPTIONS: tuple[NstSensorEntityDescription, ...] = (
    NstSensorEntityDescription(
        key="connection",
        translation_key="connection",
        name="Connection",
        value_key="connection",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    NstSensorEntityDescription(
        key="device_type",
        translation_key="device_type",
        name="Device Type",
        value_key="device_type",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    NstSensorEntityDescription(
        key="inputs",
        translation_key="inputs",
        name="Input Channels",
        value_key="inputs",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    NstSensorEntityDescription(
        key="outputs",
        translation_key="outputs",
        name="Output Channels",
        value_key="outputs",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    NstSensorEntityDescription(
        key="active_preset_index",
        translation_key="active_preset_index",
        name="Active Preset Index",
        value_key="active_preset_index",
    ),
    NstSensorEntityDescription(
        key="active_preset_name",
        translation_key="active_preset_name",
        name="Active Preset Name",
        value_key="active_preset_name",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up NST sensors from a config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: NstDataCoordinator = runtime.coordinator

    entities: list[SensorEntity] = [
        NstStaticSensor(coordinator, entry, description)
        for description in STATIC_SENSOR_DESCRIPTIONS
    ]

    for group in coordinator.data.resolved_groups:
        entities.append(NstGroupVolumeSensor(coordinator, entry, group.group_id, group.name))

    async_add_entities(entities)


class NstBaseEntity(CoordinatorEntity[NstDataCoordinator]):
    """Base NST entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: NstDataCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self):
        data: CoordinatorSnapshot = self.coordinator.data
        model = f"Type {data.device_info.device_type}"
        return make_device_info(self._entry, model=model)


class NstStaticSensor(NstBaseEntity, SensorEntity):
    """Static NST metadata/status sensor."""

    entity_description: NstSensorEntityDescription

    def __init__(
        self,
        coordinator: NstDataCoordinator,
        entry: ConfigEntry,
        description: NstSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        host = entry.data["host"]
        port = entry.data["port"]
        self._attr_unique_id = f"{host}:{port}:{description.key}"

    @property
    def native_value(self):
        data = self.coordinator.data
        key = self.entity_description.value_key

        if key == "connection":
            return "connected"
        if key == "device_type":
            return data.device_info.device_type
        if key == "inputs":
            return data.device_info.num_inputs
        if key == "outputs":
            return data.device_info.num_outputs
        if key == "active_preset_index":
            return data.active_preset_index + 1 if data.active_preset_index is not None else "unknown"
        if key == "active_preset_name":
            return data.active_preset_name or "unknown"

        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.value_key != "active_preset_name":
            return None

        used_presets = [
            {
                "index_1_based": preset.index_1based,
                "name": preset.name,
            }
            for preset in self.coordinator.data.used_presets
        ]
        return {ATTR_USED_PRESETS: used_presets}


class NstGroupVolumeSensor(NstBaseEntity, SensorEntity):
    """Read-only sensor for a configured output group volume."""

    _attr_native_unit_of_measurement = "dB"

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
        self._attr_unique_id = f"{host}:{port}:group_volume:{group_id}"
        self._attr_name = f"{group_name} Volume"

    @property
    def native_value(self):
        group_state = self.coordinator.data.group_states.get(self._group_id)
        if group_state is None:
            return None
        return group_state.volume_db
