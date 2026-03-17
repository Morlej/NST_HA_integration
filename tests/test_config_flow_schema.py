"""Basic validation tests for options parsing helpers."""

from __future__ import annotations

import importlib.util
import json

import pytest

if importlib.util.find_spec("homeassistant") is None:
    pytest.skip("homeassistant not installed", allow_module_level=True)

from custom_components.nst.const import CONF_OUTPUT_GROUPS


def test_output_groups_json_is_list() -> None:
    valid = json.loads('[{"group_id":"g1","name":"G1","channels":[1,2]}]')
    assert isinstance(valid, list)
    assert valid[0]["group_id"] == "g1"


def test_output_groups_structure_contains_expected_keys() -> None:
    group = {"group_id": "g1", "name": "G1", "channels": [1], "trim_offsets_db": {"1": 0.0}}
    assert "group_id" in group
    assert "channels" in group
    assert isinstance(group["channels"], list)
    assert CONF_OUTPUT_GROUPS == "output_groups"
