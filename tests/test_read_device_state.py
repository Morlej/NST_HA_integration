"""Test that we can read full device state via the NST UDP protocol.

Uses a real UDP socket (localhost) to simulate the device, so no mocking
of transport internals — the API client sends real packets and parses
real responses, just like it would with hardware.
"""

from __future__ import annotations

import asyncio
import struct
import socket
import pytest
import pytest_asyncio

from custom_components.nst.api import NstApiClient
from custom_components.nst.const import (
    HEADER_FORMAT,
    HEADER_SIZE,
    MSG_DIRECTION_ACK_SUCCESS,
)


def _build_response(message_type: int, payload: bytes) -> bytes:
    """Build a valid NST response packet."""
    header = struct.pack(
        HEADER_FORMAT,
        message_type,
        len(payload),
        1,  # counter (arbitrary)
        MSG_DIRECTION_ACK_SUCCESS,
        0,
    )
    return header + payload


class FakeNstDevice:
    """A minimal UDP server that responds like an NST device."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.setblocking(False)
        self.port = self._sock.getsockname()[1]
        self._running = False
        self._task: asyncio.Task | None = None

        # Device state — 2 inputs, 4 outputs
        self.device_type = 42
        self.num_inputs = 2
        self.num_outputs = 4
        self.device_name = "TestDSP"

        # Channel names: 2 inputs + 4 outputs = 6 total, 16 chars each
        self.channel_names = ["In1", "In2", "Out1", "Out2", "Out3", "Out4"]
        self.chars_per_name = 16

        # Gains in hundredths of dB for all 6 channels
        self.gains = [-100, -200, -300, -400, -500, -600]

        # Mutes for all 6 channels (True = muted)
        self.mutes = [False, False, True, False, True, False]

        # Presets: 4 slots, only 0 and 2 used
        self.preset_flags = [True, False, True, False]
        self.preset_names = ["Live Show", "", "Rehearsal", ""]

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._serve())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._sock.close()

    async def _serve(self) -> None:
        loop = asyncio.get_running_loop()
        while self._running:
            try:
                data, addr = await asyncio.wait_for(
                    loop.sock_recvfrom(self._sock, 65535), timeout=0.1
                )
            except (TimeoutError, asyncio.TimeoutError):
                continue

            # Parse request header
            msg_type = struct.unpack("<I", data[:4])[0]
            response = self._handle_command(msg_type, data[HEADER_SIZE:])
            if response is not None:
                await loop.sock_sendto(self._sock, response, addr)

    def _handle_command(self, cmd: int, request_payload: bytes) -> bytes | None:
        if cmd == 1:  # device info
            name_bytes = self.device_name.encode("ascii").ljust(50, b"\x00")[:50]
            payload = struct.pack("<III", self.device_type, self.num_inputs, self.num_outputs) + name_bytes
            return _build_response(1, payload)

        if cmd == 2:  # channel names
            total = len(self.channel_names)
            payload = struct.pack("<II", total, self.chars_per_name)
            for name in self.channel_names:
                payload += name.encode("ascii").ljust(self.chars_per_name, b"\x00")[:self.chars_per_name]
            return _build_response(2, payload)

        if cmd == 3:  # gains
            total = len(self.gains)
            payload = struct.pack("<I", total) + struct.pack(f"<{total}i", *self.gains)
            return _build_response(3, payload)

        if cmd == 4:  # mutes
            total = len(self.mutes)
            payload = struct.pack("<I", total) + bytes(0x01 if m else 0x00 for m in self.mutes)
            return _build_response(4, payload)

        if cmd == 7:  # preset status
            count = len(self.preset_flags)
            payload = struct.pack("<I", count) + bytes(0x01 if f else 0x00 for f in self.preset_flags)
            return _build_response(7, payload)

        if cmd == 8:  # preset name
            idx = struct.unpack("<I", request_payload[:4])[0]
            name_bytes = self.preset_names[idx].encode("ascii").ljust(64, b"\x00")[:64]
            payload = struct.pack("<I", idx) + name_bytes
            return _build_response(8, payload)

        return None


@pytest_asyncio.fixture
async def fake_device():
    device = FakeNstDevice()
    await device.start()
    yield device
    await device.stop()


@pytest.mark.asyncio
async def test_read_device_info(fake_device: FakeNstDevice) -> None:
    """Verify we can read device info (command 1)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    info = await client.get_device_info()

    assert info.device_type == 42
    assert info.num_inputs == 2
    assert info.num_outputs == 4
    assert info.device_name == "TestDSP"


@pytest.mark.asyncio
async def test_read_channel_names(fake_device: FakeNstDevice) -> None:
    """Verify we can read channel names (command 2)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    names = await client.get_channel_names()

    assert names == ["In1", "In2", "Out1", "Out2", "Out3", "Out4"]


@pytest.mark.asyncio
async def test_read_channel_gains(fake_device: FakeNstDevice) -> None:
    """Verify we can read channel gains (command 3)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    gains = await client.get_channel_gains()

    assert gains == [-100, -200, -300, -400, -500, -600]


@pytest.mark.asyncio
async def test_read_channel_mutes(fake_device: FakeNstDevice) -> None:
    """Verify we can read channel mutes (command 4)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    mutes = await client.get_channel_mutes()

    assert mutes == [False, False, True, False, True, False]


@pytest.mark.asyncio
async def test_read_preset_status(fake_device: FakeNstDevice) -> None:
    """Verify we can read preset status flags (command 7)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    flags = await client.get_preset_status()

    assert flags == [True, False, True, False]


@pytest.mark.asyncio
async def test_read_preset_names_for_used(fake_device: FakeNstDevice) -> None:
    """Verify we can read preset names for used slots (commands 7+8)."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    flags = await client.get_preset_status()
    names = await client.get_preset_names_for_used(flags)

    assert names == {0: "Live Show", 2: "Rehearsal"}


@pytest.mark.asyncio
async def test_get_all_preset_names_returns_named_only(fake_device: FakeNstDevice) -> None:
    """Verify get_all_preset_names fetches all slots and skips unnamed ones."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    flags = await client.get_preset_status()
    names = await client.get_all_preset_names(len(flags))

    # Slots 0 and 2 have names; slots 1 and 3 are empty and should be excluded.
    assert names == {0: "Live Show", 2: "Rehearsal"}


@pytest.mark.asyncio
async def test_get_all_preset_names_finds_named_unused(fake_device: FakeNstDevice) -> None:
    """Verify get_all_preset_names discovers named presets even when not flagged as used."""
    # Give slot 1 (currently unused) a custom name — simulates device with stale used-flags.
    fake_device.preset_names[1] = "Soundcheck"

    client = NstApiClient("127.0.0.1", fake_device.port)
    flags = await client.get_preset_status()
    names = await client.get_all_preset_names(len(flags))

    assert 1 in names
    assert names[1] == "Soundcheck"


@pytest.mark.asyncio
async def test_read_full_device_state(fake_device: FakeNstDevice) -> None:
    """End-to-end: read all device state in one go, as the coordinator would."""
    client = NstApiClient("127.0.0.1", fake_device.port)

    # Read everything
    info = await client.get_device_info()
    names = await client.get_channel_names()
    gains = await client.get_channel_gains()
    mutes = await client.get_channel_mutes()
    preset_flags = await client.get_preset_status()
    preset_names = await client.get_preset_names_for_used(preset_flags)

    # Verify complete device picture
    assert info.device_name == "TestDSP"
    assert info.num_inputs == 2
    assert info.num_outputs == 4

    assert len(names) == 6
    assert names[2] == "Out1"  # first output channel

    assert len(gains) == 6
    assert gains[2] == -300  # Out1 gain

    assert len(mutes) == 6
    assert mutes[2] is True   # Out1 muted
    assert mutes[3] is False  # Out2 not muted

    assert len(preset_names) == 2
    assert preset_names[0] == "Live Show"
    assert preset_names[2] == "Rehearsal"
