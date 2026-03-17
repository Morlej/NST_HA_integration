"""Tests for NST protocol utilities."""

from __future__ import annotations

import struct

from custom_components.nst.api import NstApiClient
from custom_components.nst.const import HEADER_FORMAT, HEADER_SIZE, MSG_DIRECTION_ACK_SUCCESS


def test_build_packet_header_and_payload() -> None:
    client = NstApiClient("127.0.0.1", 7090)
    payload = struct.pack("<I", 123)
    packet = client._build_packet(8, payload)

    assert len(packet) == HEADER_SIZE + len(payload)

    message_type, message_size, counter, direction, reserved = struct.unpack(
        HEADER_FORMAT, packet[:HEADER_SIZE]
    )
    assert message_type == 8
    assert message_size == len(payload)
    assert counter == 1
    assert direction == 0
    assert reserved == 0


def test_validate_response_happy_path() -> None:
    client = NstApiClient("127.0.0.1", 7090)
    payload = b"abcd"
    header = struct.pack(
        HEADER_FORMAT,
        2,
        len(payload),
        99,
        MSG_DIRECTION_ACK_SUCCESS,
        0,
    )

    assert client._validate_response(header + payload, 2) == payload
