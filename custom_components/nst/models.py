"""Data models for the NST integration."""

from __future__ import annotations

from dataclasses import dataclass, field

from .const import DEVICE_TYPE_NAMES, SUPPORTED_DEVICE_TYPES


@dataclass(slots=True)
class DeviceInfo:
    """Device information returned by command 1."""

    device_type: int
    num_inputs: int
    num_outputs: int
    device_name: str

    @property
    def device_type_name(self) -> str:
        return DEVICE_TYPE_NAMES.get(self.device_type, f"Unknown ({self.device_type})")

    @property
    def is_supported(self) -> bool:
        return self.device_type in SUPPORTED_DEVICE_TYPES


@dataclass(slots=True)
class GroupConfig:
    """Configured output group definition."""

    group_id: str
    name: str
    channels: list[int | str]
    trim_offsets_db: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class ResolvedGroupConfig:
    """Output group resolved to protocol channel indices."""

    group_id: str
    name: str
    output_indices_1based: list[int]
    absolute_channel_indices: list[int]
    unresolved_entries: list[str] = field(default_factory=list)


@dataclass(slots=True)
class GroupState:
    """Derived group state from channel data."""

    group_id: str
    name: str
    volume_db: float | None
    muted: bool | None


@dataclass(slots=True)
class PresetEntry:
    """Used preset with display name."""

    index_0based: int
    index_1based: int
    name: str


@dataclass(slots=True)
class CoordinatorSnapshot:
    """Coordinator data snapshot used by entities."""

    device_info: DeviceInfo
    channel_names: list[str]
    gains_hundredth_db: list[int]
    mutes: list[bool]
    used_presets: list[PresetEntry]
    active_preset_index: int | None
    active_preset_name: str | None
    resolved_groups: list[ResolvedGroupConfig]
    group_states: dict[str, GroupState]
    invalid_groups: dict[str, str]
