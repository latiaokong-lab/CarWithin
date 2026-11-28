#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Protocol facts: Copyright (C) 2026 Vincenzo Buonomano and MOTO-HUB contributors.
"""Offline evidence triage; no Bluetooth/Wi-Fi connections, writes, or external dependencies.

Frame facts adapted from MOTO-HUB under AGPL-3.0-only; see docs/kove450rr/SOURCES.json.
Reports intentionally omit raw names, QR values, credentials, MACs and frame payloads.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

EC_SERVICES = {"0000b360-d6d8-c7ec-bdf0-eab1bfc6bcbc", "0000b363-d6d8-c7ec-bdf0-eab1bfc6bcbc"}
UNSUPPORTED = "0000b364-d6d8-c7ec-bdf0-eab1bfc6bcbc"
THINKER = "0000e0ff-3c17-d293-8e48-14fe2e4da212"
LIMIT = 1024 * 1024


def parse_frame(data):
    if len(data) < 5 or data[0] != 0x24 or data[-1] != 0x0A:
        return None
    if data[2] < 4 or data[2] + 1 != len(data):
        return None
    checksum = 0
    for byte in data[:-2]:
        checksum ^= byte
    return (data[1], data[3:-2]) if checksum == data[-2] else None


class FrameStream:
    """Same length-first framing policy as the Swift preparation; pending is <256 bytes."""
    def __init__(self):
        self.pending = bytearray()

    def append(self, chunk):
        frames = []
        for byte in chunk:
            self.pending.append(byte)
            while self.pending:
                if self.pending[0] != 0x24:
                    del self.pending[0]
                    continue
                if len(self.pending) < 3:
                    break
                if self.pending[2] < 4:
                    del self.pending[0]
                    continue
                size = self.pending[2] + 1
                if len(self.pending) < size:
                    break
                frame = parse_frame(self.pending[:size])
                if frame is None:
                    del self.pending[0]
                else:
                    frames.append(frame)
                    del self.pending[:size]
        return frames


def _strings(data, key):
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return value


def _string(data, key):
    value = data.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value.strip()


def inspect(data):
    if not isinstance(data, dict):
        raise ValueError("input must be a JSON object")
    evidence = []
    strong = set()
    hints = set()
    blocked = False

    def add(family, code, strength):
        evidence.append({"family": family, "code": code, "strength": strength})
        (strong if strength == "protocol" else hints).add(family)

    services = {value.lower() for value in _strings(data, "gatt_services")}
    advertised = {value.lower() for value in _strings(data, "advertised_services")}
    if services & EC_SERVICES:
        add("ec_btp_easyconn", "provisioning_gatt_service", "protocol")
    if UNSUPPORTED in services:
        blocked = True
        add("ec_btp_variant", "b364_variant_unimplemented", "protocol")
    if THINKER in services:
        add("thinkerride", "thinkerride_gatt_service", "protocol")
    if advertised & {"6967", "b360", "00006967-0000-1000-8000-00805f9b34fb", "0000b360-0000-1000-8000-00805f9b34fb"}:
        add("ec_btp_easyconn", "advertisement_hint_requires_gatt", "hint")

    bluetooth = _string(data, "bluetooth_name").upper()
    wifi = _string(data, "wifi_name").upper()
    if bluetooth.startswith("KY"):
        add("ec_btp_easyconn", "ky_name_prefix_only", "hint")
    if bluetooth.startswith(("KTEY_", "EY_")) or wifi.startswith(("KTEY_", "EY_")):
        add("eylink_erya", "ey_name_prefix_only", "hint")
    if wifi.startswith("CQKY_"):
        add("thinkerride", "cqky_network_prefix_only", "hint")
    if wifi.startswith("KY_ADV_"):
        add("yunmo_jpeg", "ky_adv_network_prefix_only", "hint")

    qr = _string(data, "qr_text")
    qr_shape = "absent"
    if qr:
        qr_shape = "unrecognised"
        # No URLs are opened, and no query parameters are copied into the report.
        try:
            parsed = urlsplit(qr)
            host = (parsed.hostname or "").lower()
            parameters = parse_qs(parsed.query, keep_blank_values=True)
        except ValueError:
            host, parameters = "", {}
        product = parameters.get("productid", [""])[0].upper()
        device = parameters.get("device", [""])[0].upper()
        if product == "EYLINK" or device.startswith(("KTEY_", "EY_")):
            add("eylink_erya", "eylink_qr_dialect", "protocol")
            qr_shape = "eylink_url"
        if host == "thinkerride.com" or host.endswith(".thinkerride.com"):
            add("thinkerride", "thinkerride_qr_domain", "protocol")
            qr_shape = "thinkerride_url"
        if qr.startswith("CARBIT") and len(qr) == 18 and all(c in "0123456789abcdefABCDEF" for c in qr[6:]):
            add("ec_btp_easyconn", "opaque_carbit_qr", "hint")
            qr_shape = "opaque_carbit"

    stream = FrameStream()
    commands = []
    network_statuses = []
    for item in _strings(data, "ec_btp_rx_hex"):
        if len(item) > LIMIT:
            raise ValueError("notification exceeds limit")
        try:
            raw = bytes.fromhex(item)
        except ValueError:
            raise ValueError("ec_btp_rx_hex contains invalid hex") from None
        for command, payload in stream.append(raw):
            commands.append(f"0x{command:02x}")
            try:
                obj = json.loads(payload)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(obj, dict):
                continue
            support = obj.get("supportFunction")
            if command in (0x30, 0x58) and type(support) is int and support & 2:
                add("ec_btp_easyconn", "build_net_handshake_received", "protocol")
            status = obj.get("status")
            if command == 0x50 and type(status) is int and status in (-2, -1, 0, 1, 2):
                network_statuses.append(status)

    if len(strong) > 1:
        decision = "conflicting_evidence"
        candidate = None
    elif blocked:
        decision = "unsupported_variant"
        candidate = None
    elif strong:
        decision = "protocol_candidate_requires_vehicle_validation"
        candidate = next(iter(strong))
    else:
        decision = "insufficient_evidence"
        candidate = None

    fields = ["vehicle_year", "dashboard_firmware", "official_app", "iphone_model", "ios_version"]
    # Only presence is exposed; arbitrary text fields can accidentally contain personal data.
    return {
        "schema_version": 1,
        "vehicle_compatibility": "unverified",
        "decision": decision,
        "candidate": candidate,
        "hints": sorted(hints),
        "evidence": evidence,
        "qr_shape": qr_shape,
        "received_commands": commands,
        "network_statuses": network_statuses,
        "incomplete_frame_bytes": len(stream.pending),
        "missing_fields": [key for key in fields if not _string(data, key)],
        "next_step": "collect_missing_evidence" if candidate is None else "review_protocol_then_test_parked",
        "redaction": "raw names, QR parameters, identifiers, credentials and payloads omitted",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and args.output.resolve() == args.evidence.resolve():
            raise ValueError("report must not overwrite raw evidence")
        if args.evidence.stat().st_size > LIMIT:
            raise ValueError("evidence file exceeds 1 MiB")
        result = inspect(json.loads(args.evidence.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, RecursionError) as error:
        # Never echo input text or JSON parser context (it may contain a password).
        parser.exit(2, f"Cannot inspect evidence ({type(error).__name__}); check schema and JSON/hex formatting.\n")
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
