"""Tests for group resolution, state calculations, and coordinator helpers."""

from __future__ import annotations

import importlib.util
from unittest.mock import MagicMock

import pytest

if importlib.util.find_spec("homeassistant") is None:
    pytest.skip("homeassistant not installed", allow_module_level=True)

from custom_components.nst.coordinator import NstDataCoordinator
from custom_components.nst.models import DeviceInfo, ResolvedGroupConfig


def test_resolve_groups_output_only_mapping() -> None:
    device_info = DeviceInfo(device_type=1, num_inputs=2, num_outputs=4, device_name="NST")
    channel_names = ["In1", "In2", "Out1", "Out2", "Out3", "Out4"]

    groups = [
        {"group_id": "main", "name": "Main", "channels": [1, "Out2", "bad"]},
    ]

    resolved, invalid = NstDataCoordinator._resolve_groups(groups, device_info, channel_names)

    assert not invalid
    assert len(resolved) == 1
    assert resolved[0].output_indices_1based == [1, 2]
    assert resolved[0].absolute_channel_indices == [2, 3]
    assert resolved[0].unresolved_entries == ["bad"]


def test_compute_group_states() -> None:
    groups = [
        ResolvedGroupConfig(
            group_id="g1",
            name="Group 1",
            output_indices_1based=[1, 2],
            absolute_channel_indices=[2, 3],
        )
    ]

    gains = [0, 0, -1000, -800]
    mutes = [False, False, True, True]
    states = NstDataCoordinator._compute_group_states(groups, gains, mutes)

    assert states["g1"].volume_db == -9.0
    assert states["g1"].muted is True


def _make_coordinator() -> NstDataCoordinator:
    """Build a coordinator with minimal mocked dependencies (no HA event loop needed)."""
    hass = MagicMock()
    api = MagicMock()
    entry = MagicMock()
    entry.options = {}
    coord = NstDataCoordinator.__new__(NstDataCoordinator)
    coord.hass = hass
    coord.api = api
    coord.entry = entry
    coord._active_preset_index = None
    coord._active_preset_name = None
    return coord


def test_record_active_preset_stores_values() -> None:
    coord = _make_coordinator()
    assert coord._active_preset_index is None
    assert coord._active_preset_name is None

    coord.record_active_preset(2, "Rehearsal")

    assert coord._active_preset_index == 2
    assert coord._active_preset_name == "Rehearsal"


def test_record_active_preset_updates_on_repeat_recall() -> None:
    coord = _make_coordinator()
    coord.record_active_preset(0, "Live Show")
    coord.record_active_preset(2, "Rehearsal")

    assert coord._active_preset_index == 2
    assert coord._active_preset_name == "Rehearsal"
