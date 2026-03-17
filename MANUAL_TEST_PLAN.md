# Manual Test Plan (Real NST Device)

## Preconditions
- Home Assistant instance is running.
- NST device is reachable from Home Assistant host.
- Custom component copied to `<config>/custom_components/nst`.

## Optional: Probe Without Home Assistant
Run a direct read probe from this repository:

```bash
cd /Users/morlej/git/NST_HA_integration
PYTHONPATH=. python3 scripts/nst_probe.py --host <NST_IP> --port 7090
```

With group calculation checks:

```bash
PYTHONPATH=. python3 scripts/nst_probe.py \
  --host <NST_IP> \
  --port 7090 \
  --groups-json examples/output_groups.example.json
```

Expected:
- Device information prints correctly.
- Channel/gain/mute snapshots are shown.
- Used preset names are listed.
- Group averages and mute state are computed when groups JSON is provided.

## Steps

### 1. Install and restart
1. Place integration files in Home Assistant config directory.
2. Restart Home Assistant.

Expected:
- No startup import errors in HA logs for `custom_components.nst`.

### 2. Add integration
1. Go to **Settings > Devices & Services > Add Integration**.
2. Select **NST Audio**.
3. Enter host/port/friendly name.

Expected:
- Config flow succeeds when command `1` validation passes.
- A new NST device is created.

### 3. Verify read entities
1. Open the device page.
2. Check sensor states:
   - Connection
   - Device type
   - Input channels
   - Output channels
   - Group volume sensors (if groups configured)
   - Group muted binary sensors (if groups configured)
   - Active preset sensors

Expected:
- Connection shows `connected` while online.
- Metadata values are populated.
- Group entities reflect current read state.

### 4. Verify polling behavior
1. Set `poll_interval` low (e.g. `3`) and `preset_refresh_interval` to a known value (e.g. `15`).
2. Observe entity updates over time.

Expected:
- Gains/mutes update at fast interval.
- Preset/name and channel name refreshes follow slow interval.

### 5. Verify presets list
1. Open `Active Preset Name` sensor attributes.
2. Inspect `used_presets` attribute.

Expected:
- Only presets with status `used` are listed.
- Preset names are included.

### 6. Unavailable/recovery behavior
1. Disconnect power/network from NST device briefly.
2. Wait through at least one poll cycle.
3. Reconnect device.

Expected:
- Entities become unavailable during outage.
- Entities recover automatically once communication resumes.

## Log Collection Tips
- Enable debug logs for `custom_components.nst`.
- Capture:
  - config flow errors
  - timeout/retry debug entries
  - payload/parse failure details
- Include timestamps and poll intervals used during test runs.
