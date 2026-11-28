import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from kove_inspect import FrameStream, inspect, parse_frame, EC_SERVICES, THINKER, UNSUPPORTED


def packet(command, obj):
    payload = obj if isinstance(obj, bytes) else json.dumps(obj, separators=(",", ":")).encode()
    result = bytearray([0x24, command, len(payload) + 4]) + payload
    checksum = 0
    for byte in result:
        checksum ^= byte
    return bytes(result + bytes([checksum, 0x0A]))


class InspectTests(unittest.TestCase):
    def test_literal_wire_fixtures(self):
        self.assertEqual(parse_frame(bytes.fromhex("245004700a")), (0x50, b""))
        self.assertEqual(parse_frame(bytes.fromhex("245104710a")), (0x51, b""))
        self.assertIsNone(parse_frame(bytes.fromhex("245004710a")))
        self.assertIsNone(parse_frame(bytes.fromhex("245003700a")))

    def test_every_split_preserves_nested_frame(self):
        payload = b"\n" + bytes.fromhex("245004700a")
        raw = packet(0x53, payload)
        for index in range(len(raw) + 1):
            stream = FrameStream()
            self.assertEqual(stream.append(raw[:index]) + stream.append(raw[index:]), [(0x53, payload)])
            self.assertFalse(stream.pending)

    def test_stream_noise_and_concatenation(self):
        stream = FrameStream()
        frames = stream.append(b"garbage" + bytes.fromhex("245004710a245004700a245104710a"))
        self.assertEqual([command for command, _ in frames], [0x50, 0x51])
        stream.append(b"$" * 100_000)
        self.assertLess(len(stream.pending), 256)

    def test_empty_and_name_alone_not_supported(self):
        for data in [{}, {"bluetooth_name": "KY450RR"}, {"wifi_name": "CQKY_demo"}, {"wifi_name": "KY_ADV_demo"}]:
            result = inspect(data)
            self.assertIsNone(result["candidate"])
            self.assertEqual(result["vehicle_compatibility"], "unverified")

    def test_advertisement_not_gatt(self):
        self.assertIsNone(inspect({"advertised_services": ["b360"]})["candidate"])
        self.assertEqual(inspect({"gatt_services": [next(iter(EC_SERVICES)).upper()]})["candidate"], "ec_btp_easyconn")

    def test_fragmented_build_net_handshake(self):
        raw = packet(0x58, {"supportFunction": 2, "modelid": "private-id"})
        result = inspect({"ec_btp_rx_hex": [raw[:8].hex(), raw[8:].hex(), packet(0x50, {"status": 2}).hex()]})
        self.assertEqual(result["candidate"], "ec_btp_easyconn")
        self.assertEqual(result["network_statuses"], [2])
        self.assertNotIn("private-id", json.dumps(result))

    def test_wrong_json_types_not_handshake(self):
        for value in [True, "2", 2.5, None]:
            result = inspect({"ec_btp_rx_hex": [packet(0x58, {"supportFunction": value}).hex()]})
            self.assertIsNone(result["candidate"])

    def test_qr_dialects_and_lookalike_domain(self):
        self.assertEqual(inspect({"qr_text": "http://g.thinkerride.com/?ssid&secretpass&ap=1"})["candidate"], "thinkerride")
        self.assertIsNone(inspect({"qr_text": "http://g.thinkerride.com.attacker.example/?a&b&ap=1"})["candidate"])
        self.assertEqual(inspect({"qr_text": "https://appstore.eryanet.com?productid=EYLINK&device=EY_demo&pwd=secretpass"})["candidate"], "eylink_erya")
        self.assertEqual(inspect({"qr_text": "CARBIT012345ABCDEF"})["decision"], "insufficient_evidence")

    def test_conflicting_evidence_never_auto_routes(self):
        result = inspect({"gatt_services": [next(iter(EC_SERVICES)), THINKER]})
        self.assertEqual(result["decision"], "conflicting_evidence")
        self.assertIsNone(result["candidate"])

    def test_unsupported_variant(self):
        self.assertEqual(inspect({"gatt_services": [UNSUPPORTED]})["decision"], "unsupported_variant")

    def test_redaction(self):
        data = {"bluetooth_name": "KY_privateName", "wifi_name": "CQKY_privateSSID", "official_app": "privateUserText",
                "qr_text": "https://appstore.eryanet.com?productid=EYLINK&device=EY_privateID&pwd=privatePassword&key=privateKey"}
        output = json.dumps(inspect(data))
        for secret in ["privateName", "privateSSID", "privateUserText", "privateID", "privatePassword", "privateKey"]:
            self.assertNotIn(secret, output)

    def test_invalid_schema(self):
        for data in [[], {"gatt_services": "b360"}, {"ec_btp_rx_hex": ["not hex"]}, {"qr_text": 123}]:
            with self.assertRaises(ValueError):
                inspect(data)

    def test_cli_does_not_echo_malformed_secrets(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "evidence.json"
            source.write_text('{"pwd":"privatePassword",INVALID}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("kove_inspect.py")), str(source)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("privatePassword", result.stdout + result.stderr)

    def test_report_cannot_overwrite_raw_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "evidence.json"
            source.write_text('{"qr_text":"privateEvidence"}', encoding="utf-8")
            original = source.read_bytes()
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("kove_inspect.py")), str(source), "--output", str(source)], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
