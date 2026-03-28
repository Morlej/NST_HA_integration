"""NST UDP protocol client."""

from __future__ import annotations

import asyncio
import logging
import socket
import struct
from collections.abc import Sequence

from .const import (
    CMD_GET_CHANNEL_GAINS,
    CMD_GET_CHANNEL_MUTES,
    CMD_GET_CHANNEL_NAMES,
    CMD_GET_DEVICE_INFO,
    CMD_GET_PRESET_NAME,
    CMD_GET_PRESET_STATUS,
    CMD_GLOBAL_MUTE,
    CMD_RECALL_PRESET,
    CMD_SET_GAIN,
    CMD_SET_MUTE,
    GAIN_MAX_HUNDREDTH_DB,
    GAIN_MIN_HUNDREDTH_DB,
    HEADER_FORMAT,
    HEADER_SIZE,
    MSG_DIRECTION_ACK_FAILURE,
    MSG_DIRECTION_ACK_SUCCESS,
    MSG_DIRECTION_REQUEST,
    UDP_BUFFER_SIZE,
    UDP_MAX_RETRIES,
    UDP_TIMEOUT_PRESET_RECALL,
    UDP_TIMEOUT_SECONDS,
)
from .models import DeviceInfo

_LOGGER = logging.getLogger(__name__)


class NstProtocolError(Exception):
    """Raised for malformed or invalid protocol payloads."""


class NstCommunicationError(Exception):
    """Raised for transport-level communication failures."""


class NstAckError(Exception):
    """Raised when the device replies with ACK failure direction."""


class NstApiClient:
    """NST protocol client."""

    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port
        self._counter = 0
        self._expected_channels: int | None = None

    def _next_counter(self) -> int:
        self._counter = (self._counter + 1) & 0xFFFFFFFF
        return self._counter

    def _build_packet(self, message_type: int, payload: bytes = b"") -> bytes:
        return struct.pack(
            HEADER_FORMAT,
            message_type,
            len(payload),
            self._next_counter(),
            MSG_DIRECTION_REQUEST,
            0,
        ) + payload

    async def _send_and_receive(
        self,
        packet: bytes,
        expected_message_type: int,
        timeout: float | None = None,
    ) -> bytes:
        loop = asyncio.get_running_loop()
        last_error: Exception | None = None
        effective_timeout = timeout if timeout is not None else UDP_TIMEOUT_SECONDS

        for attempt in range(UDP_MAX_RETRIES + 1):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setblocking(False)
                sock.connect((self._host, self._port))
                await loop.sock_sendall(sock, packet)
                response = await asyncio.wait_for(
                    loop.sock_recv(sock, UDP_BUFFER_SIZE), timeout=effective_timeout
                )
                return self._validate_response(response, expected_message_type)
            except TimeoutError as err:
                last_error = err
                _LOGGER.debug(
                    "NST timeout waiting for response (attempt=%s/%s, type=%s)",
                    attempt + 1,
                    UDP_MAX_RETRIES + 1,
                    expected_message_type,
                )
            except (OSError, NstProtocolError, NstAckError) as err:
                last_error = err
                _LOGGER.debug(
                    "NST request failed (attempt=%s/%s, type=%s): %s",
                    attempt + 1,
                    UDP_MAX_RETRIES + 1,
                    expected_message_type,
                    err,
                )
            finally:
                sock.close()

        if isinstance(last_error, NstAckError | NstProtocolError):
            raise last_error
        raise NstCommunicationError(
            f"No response from NST device at {self._host}:{self._port}"
        ) from last_error

    def _validate_response(self, response: bytes, expected_message_type: int) -> bytes:
        if len(response) < HEADER_SIZE:
            raise NstProtocolError(
                f"Response too short for header: {len(response)} bytes"
            )

        msg_type, msg_size, _counter, msg_dir, _reserved = struct.unpack(
            HEADER_FORMAT, response[:HEADER_SIZE]
        )
        payload = response[HEADER_SIZE:]

        if msg_type != expected_message_type:
            raise NstProtocolError(
                f"Unexpected message type: expected={expected_message_type}, got={msg_type}"
            )

        if msg_size != len(payload):
            raise NstProtocolError(
                f"Payload length mismatch: header={msg_size}, actual={len(payload)}"
            )

        if msg_dir == MSG_DIRECTION_ACK_FAILURE:
            raise NstAckError(f"Device ACK failure for message type {msg_type}")

        if msg_dir not in (MSG_DIRECTION_ACK_SUCCESS, MSG_DIRECTION_REQUEST):
            raise NstProtocolError(f"Unexpected message direction {msg_dir}")

        return payload

    @staticmethod
    def _decode_ascii_nt(data: bytes) -> str:
        return data.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()

    async def get_device_info(self) -> DeviceInfo:
        payload = await self._send_and_receive(self._build_packet(CMD_GET_DEVICE_INFO), 1)

        expected = 4 + 4 + 4 + 50
        if len(payload) != expected:
            raise NstProtocolError(
                f"Invalid device info payload size: {len(payload)} (expected {expected})"
            )

        device_type, num_inputs, num_outputs = struct.unpack("<III", payload[:12])
        name = self._decode_ascii_nt(payload[12:62])

        self._expected_channels = num_inputs + num_outputs

        return DeviceInfo(
            device_type=device_type,
            num_inputs=num_inputs,
            num_outputs=num_outputs,
            device_name=name,
        )

    async def get_channel_names(self) -> list[str]:
        payload = await self._send_and_receive(self._build_packet(CMD_GET_CHANNEL_NAMES), 2)

        if len(payload) < 8:
            raise NstProtocolError("Channel names payload too short")

        total_channels, chars_per_name = struct.unpack("<II", payload[:8])
        expected_len = 8 + (total_channels * chars_per_name)
        if len(payload) != expected_len:
            raise NstProtocolError(
                f"Invalid channel names payload size: {len(payload)} (expected {expected_len})"
            )

        names_blob = payload[8:]
        names: list[str] = []
        offset = 0
        for _ in range(total_channels):
            chunk = names_blob[offset : offset + chars_per_name]
            names.append(self._decode_ascii_nt(chunk))
            offset += chars_per_name

        return names

    def _has_count_prefix(self, payload: bytes, item_size: int) -> bool:
        """Detect whether payload starts with a channel-count uint prefix.

        Some firmware versions include a leading uint with the channel count,
        others send raw channel data directly.  When we already know the
        expected channel count from device info we use that; otherwise we fall
        back to a size-based heuristic.
        """
        if len(payload) < 4:
            return False
        candidate_count = struct.unpack("<I", payload[:4])[0]
        prefixed_size = 4 + candidate_count * item_size
        raw_count = len(payload) // item_size if len(payload) % item_size == 0 else -1

        if self._expected_channels is not None:
            # Trust device info: if raw data matches expected channels, no prefix.
            if raw_count == self._expected_channels:
                return False
            if candidate_count == self._expected_channels and len(payload) == prefixed_size:
                return True

        # Fallback: accept prefix only if sizes are consistent.
        return len(payload) == prefixed_size

    async def get_channel_gains(self) -> list[int]:
        payload = await self._send_and_receive(self._build_packet(CMD_GET_CHANNEL_GAINS), 3)

        if len(payload) < 4:
            raise NstProtocolError("Channel gains payload too short")

        if self._has_count_prefix(payload, item_size=4):
            total_channels = struct.unpack("<I", payload[:4])[0]
            gains_blob = payload[4:]
        elif len(payload) % 4 == 0:
            total_channels = len(payload) // 4
            gains_blob = payload
        else:
            raise NstProtocolError(
                f"Invalid channel gains payload size: {len(payload)}"
            )

        gains = list(struct.unpack(f"<{total_channels}i", gains_blob))

        for gain in gains:
            if gain < GAIN_MIN_HUNDREDTH_DB or gain > GAIN_MAX_HUNDREDTH_DB:
                _LOGGER.debug("Gain value out of expected range: %s", gain)

        return gains

    async def get_channel_mutes(self) -> list[bool]:
        payload = await self._send_and_receive(self._build_packet(CMD_GET_CHANNEL_MUTES), 4)

        if len(payload) < 1:
            raise NstProtocolError("Channel mutes payload too short")

        if self._has_count_prefix(payload, item_size=1):
            mutes_raw = payload[4:]
        else:
            mutes_raw = payload

        return [value == 0x01 for value in mutes_raw]

    async def get_preset_status(self) -> list[bool]:
        payload = await self._send_and_receive(self._build_packet(CMD_GET_PRESET_STATUS), 7)

        if len(payload) < 4:
            raise NstProtocolError("Preset status payload too short")

        preset_count = struct.unpack("<I", payload[:4])[0]
        expected_len = 4 + preset_count
        if len(payload) != expected_len:
            raise NstProtocolError(
                f"Invalid preset status payload size: {len(payload)} (expected {expected_len})"
            )

        flags = payload[4:]
        return [flag == 0x01 for flag in flags]

    async def get_preset_name(self, preset_index_0based: int) -> str:
        payload = struct.pack("<I", preset_index_0based)
        response = await self._send_and_receive(
            self._build_packet(CMD_GET_PRESET_NAME, payload), 8
        )

        expected_len = 4 + 64
        if len(response) != expected_len:
            raise NstProtocolError(
                f"Invalid preset name payload size: {len(response)} (expected {expected_len})"
            )

        returned_index = struct.unpack("<I", response[:4])[0]
        if returned_index != preset_index_0based:
            raise NstProtocolError(
                "Preset name response index mismatch: "
                f"expected={preset_index_0based}, got={returned_index}"
            )

        return self._decode_ascii_nt(response[4:68])

    async def get_all_preset_names(self, count: int) -> dict[int, str]:
        """Fetch names for every preset slot 0..count-1; return those with non-empty names."""
        names: dict[int, str] = {}
        for idx in range(count):
            try:
                name = await self.get_preset_name(idx)
            except (NstCommunicationError, NstProtocolError, NstAckError) as err:
                _LOGGER.debug("Failed to fetch preset name for index %s: %s", idx, err)
                continue
            if name:
                names[idx] = name
        return names

    async def get_preset_names_for_used(self, used_flags: Sequence[bool]) -> dict[int, str]:
        names: dict[int, str] = {}
        for idx, used in enumerate(used_flags):
            if not used:
                continue
            try:
                name = await self.get_preset_name(idx)
            except (NstCommunicationError, NstProtocolError, NstAckError) as err:
                _LOGGER.debug("Failed to fetch preset name for index %s: %s", idx, err)
                name = ""
            names[idx] = name or f"Preset {idx + 1}"

        return names

    # ---- Set commands ----

    async def _send_set_command(
        self, message_type: int, payload: bytes, timeout: float | None = None
    ) -> None:
        """Send a set command and validate the ACK response."""
        await self._send_and_receive(
            self._build_packet(message_type, payload), message_type, timeout=timeout
        )

    async def recall_preset(self, preset_index_0based: int) -> None:
        """Recall a preset by zero-based index (command 1001)."""
        payload = struct.pack("<I", preset_index_0based)
        await self._send_set_command(
            CMD_RECALL_PRESET, payload, timeout=UDP_TIMEOUT_PRESET_RECALL
        )

    async def set_channel_gain(
        self, channel_pairs: Sequence[tuple[int, int]]
    ) -> None:
        """Set gain for one or more channels (command 1002).

        Each pair is (channel_index_0based, gain_in_hundredths_of_db).
        Gain range: -3000 (-30dB) to 1500 (+15dB).
        """
        count = len(channel_pairs)
        payload = struct.pack("<I", count)
        for channel_index, gain_hundredth_db in channel_pairs:
            gain_clamped = max(
                GAIN_MIN_HUNDREDTH_DB, min(GAIN_MAX_HUNDREDTH_DB, gain_hundredth_db)
            )
            payload += struct.pack("<Ii", channel_index, gain_clamped)
        await self._send_set_command(CMD_SET_GAIN, payload)

    async def set_channel_mute(
        self, channel_pairs: Sequence[tuple[int, bool]]
    ) -> None:
        """Set mute for one or more channels (command 1003).

        Each pair is (channel_index_0based, muted).
        """
        count = len(channel_pairs)
        payload = struct.pack("<I", count)
        for channel_index, muted in channel_pairs:
            payload += struct.pack("<IB", channel_index, 0x01 if muted else 0x00)
        await self._send_set_command(CMD_SET_MUTE, payload)

    async def set_global_mute(self, muted: bool) -> None:
        """Set global mute on or off (command 1006)."""
        payload = struct.pack("B", 0x01 if muted else 0x00)
        await self._send_set_command(CMD_GLOBAL_MUTE, payload)
