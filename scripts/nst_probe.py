#!/usr/bin/env python3
"""Standalone NST read-only probe (outside Home Assistant)."""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean

from custom_components.nst.api import (
    NstAckError,
    NstApiClient,
    NstCommunicationError,
    NstProtocolError,
)


@dataclass(slots=True)
class ResolvedGroup:
    group_id: str
    name: str
    output_indices_1based: list[int]
    absolute_indices: list[int]
    unresolved_entries: list[str]


def _resolve_groups(raw_groups: list[dict], num_inputs: int, num_outputs: int, channel_names: list[str]) -> tuple[list[ResolvedGroup], dict[str, str]]:
    output_names = channel_names[num_inputs : num_inputs + num_outputs]
    output_name_map = {name.casefold(): idx + 1 for idx, name in enumerate(output_names) if name}

    resolved: list[ResolvedGroup] = []
    invalid: dict[str, str] = {}

    for group in raw_groups:
        group_id = str(group.get("group_id", "unknown_group"))
        name = str(group.get("name", group_id))
        channels = list(group.get("channels", []))

        if not channels:
            invalid[group_id] = "Group has no channels"
            continue

        output_indices_1based: list[int] = []
        unresolved_entries: list[str] = []

        for item in channels:
            if isinstance(item, int):
                out_idx = item
            elif isinstance(item, str) and item.isdigit():
                out_idx = int(item)
            elif isinstance(item, str):
                out_idx = output_name_map.get(item.casefold(), -1)
            else:
                out_idx = -1

            if out_idx < 1 or out_idx > num_outputs:
                unresolved_entries.append(str(item))
                continue

            if out_idx not in output_indices_1based:
                output_indices_1based.append(out_idx)

        if not output_indices_1based:
            invalid[group_id] = (
                "No valid output channels resolved"
                + (f" (unresolved: {', '.join(unresolved_entries)})" if unresolved_entries else "")
            )
            continue

        absolute_indices = [num_inputs + (output_idx - 1) for output_idx in output_indices_1based]
        resolved.append(
            ResolvedGroup(
                group_id=group_id,
                name=name,
                output_indices_1based=output_indices_1based,
                absolute_indices=absolute_indices,
                unresolved_entries=unresolved_entries,
            )
        )

    return resolved, invalid


def _print_header(title: str) -> None:
    print(f"\n=== {title} ===")


async def run_probe(host: str, port: int, groups_json_path: str | None) -> int:
    api = NstApiClient(host, port)

    try:
        device = await api.get_device_info()
        channel_names = await api.get_channel_names()
        gains = await api.get_channel_gains()
        mutes = await api.get_channel_mutes()
        used_flags = await api.get_preset_status()
        preset_names = await api.get_preset_names_for_used(used_flags)
    except (NstCommunicationError, NstProtocolError, NstAckError, OSError) as err:
        print(f"Probe failed: {err}")
        return 1

    _print_header("Device")
    print(f"Host: {host}:{port}")
    print(f"Device type: {device.device_type}")
    print(f"Device name: {device.device_name or '<empty>'}")
    print(f"Inputs: {device.num_inputs}")
    print(f"Outputs: {device.num_outputs}")

    _print_header("Channel Snapshot")
    print(f"Total channels returned: names={len(channel_names)}, gains={len(gains)}, mutes={len(mutes)}")

    preview_count = min(12, len(gains))
    for idx in range(preview_count):
        name = channel_names[idx] if idx < len(channel_names) else ""
        gain_db = gains[idx] / 100.0
        muted = "ON" if idx < len(mutes) and mutes[idx] else "OFF"
        print(f"[{idx:02d}] {name or '<unnamed>'}  gain={gain_db:6.2f} dB  mute={muted}")

    if len(gains) > preview_count:
        print(f"... ({len(gains) - preview_count} more channels omitted)")

    _print_header("Presets (Used)")
    used_indices = [idx for idx, used in enumerate(used_flags) if used]
    if not used_indices:
        print("No used presets reported.")
    else:
        for idx in used_indices:
            print(f"Preset {idx + 1:02d}: {preset_names.get(idx, f'Preset {idx + 1}')}")

    if groups_json_path:
        raw_groups = json.loads(Path(groups_json_path).read_text(encoding="utf-8"))
        if not isinstance(raw_groups, list):
            print("Groups JSON must be a list of group objects")
            return 2

        resolved_groups, invalid_groups = _resolve_groups(
            raw_groups,
            device.num_inputs,
            device.num_outputs,
            channel_names,
        )

        _print_header("Groups")
        for group in resolved_groups:
            valid_abs = [idx for idx in group.absolute_indices if 0 <= idx < len(gains)]
            if not valid_abs:
                print(f"{group.group_id} ({group.name}): no valid channel data")
                continue

            gains_db = [gains[idx] / 100.0 for idx in valid_abs]
            mute_values = [mutes[idx] for idx in valid_abs if idx < len(mutes)]
            volume_db = round(fmean(gains_db), 2)
            muted = all(mute_values) if mute_values else None

            print(
                f"{group.group_id} ({group.name}): outputs={group.output_indices_1based} "
                f"abs={group.absolute_indices} avg_volume={volume_db:.2f}dB muted={muted}"
            )
            if group.unresolved_entries:
                print(f"  unresolved entries: {group.unresolved_entries}")

        if invalid_groups:
            print("\nInvalid groups:")
            for group_id, reason in invalid_groups.items():
                print(f"- {group_id}: {reason}")

    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NST read-only probe")
    parser.add_argument("--host", required=True, help="NST device host or IP")
    parser.add_argument("--port", type=int, default=7090, help="NST UDP port (default: 7090)")
    parser.add_argument(
        "--groups-json",
        help="Optional path to output groups JSON for derived group-state checks",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    return asyncio.run(run_probe(args.host, args.port, args.groups_json))


if __name__ == "__main__":
    raise SystemExit(main())
