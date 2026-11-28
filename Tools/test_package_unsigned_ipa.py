import json
from pathlib import Path
import plistlib
import stat
import struct
import tempfile
import unittest
import zipfile
from package_unsigned_ipa import package


def executable(platform=2, cpu=0x0100000C, encrypted=False):
    command = struct.pack("<IIIIII", 0x32, 24, platform, 0x100000, 0x1A0000, 0)
    if encrypted:
        command += struct.pack("<IIIIII", 0x2C, 24, 0, 0, 1, 0)
    return struct.pack("<IiiIIIII", 0xFEEDFACF, cpu, 0, 2, 2 if encrypted else 1, len(command), 0, 0) + command


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.app = self.root / "Test.app"
        self.app.mkdir()
        self.info = {"CFBundleExecutable": "Test", "CFBundleIdentifier": "local.test.carwithin",
                     "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "1.0.6", "CFBundleVersion": "18", "DTPlatformName": "iphoneos"}
        self.write_info()
        (self.app / "Test").write_bytes(executable())
        self.output = self.root / "artifacts" / "test-unsigned.ipa"

    def write_info(self):
        (self.app / "Info.plist").write_bytes(plistlib.dumps(self.info))

    def test_valid_device_payload_and_provenance(self):
        result = package(self.app, self.output, "test-revision")
        self.assertEqual(result["revision"], "test-revision")
        self.assertEqual(result["platform"], "iphoneos")
        self.assertFalse(result["accessory_identity_bundled"])
        self.assertEqual(json.loads(self.output.with_suffix(".ipa.json").read_text())["sha256"], result["sha256"])
        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            item = archive.getinfo("Payload/Test.app/Test")
            self.assertTrue(item.external_attr >> 16 & stat.S_IXUSR)
            self.assertEqual(plistlib.loads(archive.read("Payload/Test.app/Info.plist")), self.info)

    def test_simulator_or_mac_rejected_even_with_device_plist(self):
        for platform in [1, 6, 7]:
            (self.app / "Test").write_bytes(executable(platform=platform))
            with self.assertRaises(ValueError):
                package(self.app, self.output)

    def test_x86_or_encrypted_executable_rejected(self):
        for data in [executable(cpu=0x01000007), executable(encrypted=True), b"bad"]:
            (self.app / "Test").write_bytes(data)
            with self.assertRaises(ValueError):
                package(self.app, self.output)

    def test_signing_residue_or_identity_rejected(self):
        for name in ["embedded.mobileprovision", "certificate.p7b", "private.x963", "_CodeSignature"]:
            file = self.app / name
            file.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                package(self.app, self.output)
            file.unlink()

    def test_unresolved_or_wrong_plist_rejected(self):
        for key, value in [("CFBundleIdentifier", "$(PRODUCT_BUNDLE_IDENTIFIER)"), ("CFBundleExecutable", "../outside"), ("DTPlatformName", "iphonesimulator")]:
            previous = self.info[key]
            self.info[key] = value
            self.write_info()
            with self.assertRaises(ValueError):
                package(self.app, self.output)
            self.info[key] = previous

    def test_no_overwrite_or_recursive_output(self):
        package(self.app, self.output)
        original = self.output.read_bytes()
        with self.assertRaises(ValueError):
            package(self.app, self.output)
        self.assertEqual(self.output.read_bytes(), original)
        with self.assertRaises(ValueError):
            package(self.app, self.app / "nested.ipa")

    def test_truncated_load_commands_rejected(self):
        data = bytearray(executable())
        struct.pack_into("<I", data, 36, 8)
        (self.app / "Test").write_bytes(data)
        with self.assertRaises(ValueError):
            package(self.app, self.output)


if __name__ == "__main__":
    unittest.main()
