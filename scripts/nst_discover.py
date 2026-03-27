#!/usr/bin/env python3
"""Discover NST devices on the network by probing port 7090."""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import socket
import struct

from custom_components.nst.const import (
    DEVICE_TYPE_NAMES,
    HEADER_FORMAT,
    HEADER_SIZE,
    MSG_DIRECTION_ACK_SUCCESS,
    MSG_DIRECTION_REQUEST,
    SUPPORTED_DEVICE_TYPES,
)


def _build_device_info_request() -> bytes:
    return struct.pack(HEADER_FORMAT, 1, 0, 1, MSG_DIRECTION_REQUEST, 0)


async def _probe_host(host: str, port: int, timeout: float) -> dict | None:
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    try:
        sock.connect((host, port))
        await loop.sock_sendall(sock, _build_device_info_request())
        response = await asyncio.wait_for(
            loop.sock_recv(sock, 65535), timeout=timeout
        )
        if len(response) < HEADER_SIZE:
            return None
        msg_type, _size, _counter, msg_dir, _reserved = struct.unpack(
            HEADER_FORMAT, response[:HEADER_SIZE]
        )
        if msg_type != 1 or msg_dir != MSG_DIRECTION_ACK_SUCCESS:
            return None
        payload = response[HEADER_SIZE:]
        if len(payload) < 62:
            return None
        device_type, num_inputs, num_outputs = struct.unpack("<III", payload[:12])
        name = payload[12:62].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
        return {
            "host": host,
            "device_type": device_type,
            "device_type_name": DEVICE_TYPE_NAMES.get(device_type, f"Unknown ({device_type})"),
            "name": name,
            "inputs": num_inputs,
            "outputs": num_outputs,
            "supported": device_type in SUPPORTED_DEVICE_TYPES,
        }
    except (TimeoutError, OSError):
        return None
    finally:
        sock.close()


async def discover(
    subnet: str, port: int, timeout: float, concurrency: int, verbose: bool = False
) -> list[dict]:
    network = ipaddress.ip_network(subnet, strict=False)
    results: list[dict] = []
    hosts = [str(ip) for ip in network.hosts()]
    total = len(hosts)

    if verbose:
        print(f"Scanning {total} hosts on {network} (port {port})...")

    # Process in batches to avoid file descriptor exhaustion on large subnets.
    for i in range(0, total, concurrency):
        batch = hosts[i : i + concurrency]
        batch_results = await asyncio.gather(
            *[_probe_host(h, port, timeout) for h in batch]
        )
        results.extend(r for r in batch_results if r)
        if verbose:
            done = min(i + concurrency, total)
            print(f"  {done}/{total} ({len(results)} found)", end="\r")

    if verbose:
        print()

    results.sort(key=lambda r: ipaddress.ip_address(r["host"]))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover NST devices on the network")
    parser.add_argument(
        "--subnet", required=True, help="Subnet to scan (e.g. 10.42.0.0/16)"
    )
    parser.add_argument("--port", type=int, default=7090, help="UDP port (default: 7090)")
    parser.add_argument(
        "--timeout", type=float, default=1.0, help="Per-host timeout in seconds (default: 1.0)"
    )
    parser.add_argument(
        "--concurrency", type=int, default=256, help="Max concurrent probes (default: 256)"
    )
    args = parser.parse_args()

    results = asyncio.run(
        discover(args.subnet, args.port, args.timeout, args.concurrency, verbose=True)
    )

    if not results:
        print("No NST devices found.")
        return 1

    print(f"Found {len(results)} NST device(s):\n")
    for dev in results:
        status = "supported" if dev["supported"] else "NOT SUPPORTED"
        print(
            f"  {dev['host']:>15s}  {dev['device_type_name']:<20s}  "
            f"\"{dev['name']}\"  in={dev['inputs']} out={dev['outputs']}  [{status}]"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
