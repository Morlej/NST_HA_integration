"""Data coordinator for NST integration."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from statistics import fmean
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NstAckError, NstApiClient, NstCommunicationError, NstProtocolError
from .const import (
    CONF_OUTPUT_GROUPS,
    CONF_POLL_INTERVAL,
    CONF_PRESET_REFRESH_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_PRESET_REFRESH_INTERVAL,
    DOMAIN,
)
from .models import (
    CoordinatorSnapshot,
    DeviceInfo,
    GroupConfig,
    GroupState,
    PresetEntry,
    ResolvedGroupConfig,
)

_LOGGER = logging.getLogger(__name__)


class NstDataCoordinator(DataUpdateCoordinator[CoordinatorSnapshot]):
    """NST data coordinator with split fast/slow polling."""

    def __init__(self, hass: HomeAssistant, api: NstApiClient, entry) -> None:
        self.api = api
        self.entry = entry

        poll_interval = int(entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))
        self._preset_refresh_interval = int(
            entry.options.get(
                CONF_PRESET_REFRESH_INTERVAL,
                DEFAULT_PRESET_REFRESH_INTERVAL,
            )
        )

        self._device_info: DeviceInfo | None = None
        self._channel_names: list[str] = []
        self._used_flags: list[bool] = []
        self._preset_names: dict[int, str] = {}
        self._last_slow_poll_ts = 0.0
        self._active_preset_index: int | None = None
        self._active_preset_name: str | None = None

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=poll_interval),
        )

    async def _async_update_data(self) -> CoordinatorSnapshot:
        try:
            if self._device_info is None:
                self._device_info = await self.api.get_device_info()

            gains = await self.api.get_channel_gains()
            mutes = await self.api.get_channel_mutes()

            if len(gains) != len(mutes):
                raise UpdateFailed(
                    f"Channel length mismatch between gains({len(gains)}) and mutes({len(mutes)})"
                )

            now = time.monotonic()
            if (
                not self._channel_names
                or not self._used_flags
                or now - self._last_slow_poll_ts >= self._preset_refresh_interval
            ):
                self._channel_names = await self.api.get_channel_names()
                self._used_flags = await self.api.get_preset_status()
                self._preset_names = await self.api.get_all_preset_names(len(self._used_flags))
                self._last_slow_poll_ts = now

            used_presets = [
                PresetEntry(
                    index_0based=idx,
                    index_1based=idx + 1,
                    name=self._preset_names[idx],
                )
                for idx, used in enumerate(self._used_flags)
                if used or idx in self._preset_names
            ]

            resolved_groups, invalid_groups = self._resolve_groups(
                self.entry.options.get(CONF_OUTPUT_GROUPS, []),
                self._device_info,
                self._channel_names,
            )
            group_states = self._compute_group_states(resolved_groups, gains, mutes)

            return CoordinatorSnapshot(
                device_info=self._device_info,
                channel_names=self._channel_names,
                gains_hundredth_db=gains,
                mutes=mutes,
                used_presets=used_presets,
                active_preset_index=self._active_preset_index,
                active_preset_name=self._active_preset_name,
                resolved_groups=resolved_groups,
                group_states=group_states,
                invalid_groups=invalid_groups,
            )
        except (NstCommunicationError, NstProtocolError, NstAckError, OSError) as err:
            raise UpdateFailed(f"NST communication/parsing error: {err}") from err

    def record_active_preset(self, index_0based: int, name: str) -> None:
        """Persist the last successfully recalled preset so entities can reflect it."""
        self._active_preset_index = index_0based
        self._active_preset_name = name

    @staticmethod
    def _resolve_groups(
        raw_groups: list[dict[str, Any]],
        device_info: DeviceInfo,
        channel_names: list[str],
    ) -> tuple[list[ResolvedGroupConfig], dict[str, str]]:
        resolved: list[ResolvedGroupConfig] = []
        invalid: dict[str, str] = {}

        output_names = channel_names[device_info.num_inputs : device_info.num_inputs + device_info.num_outputs]
        output_name_map = {name.casefold(): idx + 1 for idx, name in enumerate(output_names) if name}

        for raw in raw_groups:
            try:
                group = GroupConfig(
                    group_id=str(raw["group_id"]),
                    name=str(raw.get("name", raw["group_id"])),
                    channels=list(raw.get("channels", [])),
                    trim_offsets_db=dict(raw.get("trim_offsets_db", {})),
                )
            except (KeyError, TypeError, ValueError) as err:
                key = str(raw.get("group_id", "unknown_group"))
                invalid[key] = f"Invalid group schema: {err}"
                continue

            if not group.channels:
                invalid[group.group_id] = "Group has no channels"
                continue

            output_indices_1based: list[int] = []
            unresolved_entries: list[str] = []

            for item in group.channels:
                if isinstance(item, int):
                    out_idx = item
                elif isinstance(item, str) and item.isdigit():
                    out_idx = int(item)
                elif isinstance(item, str):
                    out_idx = output_name_map.get(item.casefold(), -1)
                else:
                    out_idx = -1

                if out_idx < 1 or out_idx > device_info.num_outputs:
                    unresolved_entries.append(str(item))
                    continue

                if out_idx not in output_indices_1based:
                    output_indices_1based.append(out_idx)

            if not output_indices_1based:
                invalid[group.group_id] = (
                    "No valid output channels resolved"
                    + (f" (unresolved: {', '.join(unresolved_entries)})" if unresolved_entries else "")
                )
                continue

            absolute_indices = [
                device_info.num_inputs + (output_idx - 1)
                for output_idx in output_indices_1based
            ]

            resolved.append(
                ResolvedGroupConfig(
                    group_id=group.group_id,
                    name=group.name,
                    output_indices_1based=output_indices_1based,
                    absolute_channel_indices=absolute_indices,
                    unresolved_entries=unresolved_entries,
                )
            )

        return resolved, invalid

    @staticmethod
    def _compute_group_states(
        groups: list[ResolvedGroupConfig], gains: list[int], mutes: list[bool]
    ) -> dict[str, GroupState]:
        states: dict[str, GroupState] = {}

        for group in groups:
            valid_channel_indices = [
                idx for idx in group.absolute_channel_indices if 0 <= idx < len(gains)
            ]
            if not valid_channel_indices:
                states[group.group_id] = GroupState(
                    group_id=group.group_id,
                    name=group.name,
                    volume_db=None,
                    muted=None,
                )
                continue

            gains_db = [gains[idx] / 100.0 for idx in valid_channel_indices]
            mute_values = [mutes[idx] for idx in valid_channel_indices if idx < len(mutes)]

            states[group.group_id] = GroupState(
                group_id=group.group_id,
                name=group.name,
                volume_db=round(fmean(gains_db), 2),
                muted=all(mute_values) if mute_values else None,
            )

        return states
