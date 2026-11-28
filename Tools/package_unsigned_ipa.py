#!/usr/bin/env python3
"""Package an unsigned iphoneos .app for subsequent re-signing; never signs or installs."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import stat
import struct
import zipfile


def iphone_arm64(executable):
    data = executable.read_bytes()
    if len(data) < 32:
        raise ValueError("truncated executable")
    magic, cpu, _, kind, count, command_bytes, _, _ = struct.unpack_from("<IiiIIIII", data)
    if magic != 0xFEEDFACF or cpu != 0x0100000C or kind != 2:
        raise ValueError("requires a thin arm64 Mach-O application executable")
    end = 32 + command_bytes
    if end > len(data) or count > command_bytes // 8:
        raise ValueError("invalid Mach-O load commands")
    position = 32
    platform = None
    for _ in range(count):
        if position + 8 > end:
            raise ValueError("truncated Mach-O command")
        command, size = struct.unpack_from("<II", data, position)
        if size < 8 or size % 8 or position + size > end:
            raise ValueError("invalid Mach-O command size")
        if command == 0x32:  # LC_BUILD_VERSION; platform 2 is iOS, 7 is the simulator.
            if size < 24:
                raise ValueError("truncated build version")
            found = struct.unpack_from("<I", data, position + 8)[0]
            if found != 2:
                raise ValueError("executable was built for a non-iPhoneOS platform")
            platform = "iOS"
        elif command == 0x25:  # LC_VERSION_MIN_IPHONEOS (older toolchains).
            if size < 16:
                raise ValueError("truncated minimum OS version")
            platform = "iOS"
        elif command == 0x2C:  # LC_ENCRYPTION_INFO_64.
            if size < 24 or struct.unpack_from("<I", data, position + 16)[0] != 0:
                raise ValueError("encrypted executables cannot be packaged as unsigned test builds")
        position += size
    if position != end or platform != "iOS":
        raise ValueError("missing or inconsistent iPhoneOS platform information")


def package(app, output, revision="unknown"):
    app, output = Path(app).resolve(), Path(output).resolve()
    if app.suffix != ".app" or not app.is_dir():
        raise ValueError("input must be an existing .app bundle")
    if output.suffix != ".ipa" or output == app or app in output.parents:
        raise ValueError("output must be an .ipa outside the application bundle")
    if output.exists() or output.with_suffix(output.suffix + ".json").exists():
        raise ValueError("refusing to overwrite an existing artifact")
    info = plistlib.loads((app / "Info.plist").read_bytes())
    executable_name = info.get("CFBundleExecutable")
    if not isinstance(executable_name, str) or not executable_name or Path(executable_name).name != executable_name or "\\" in executable_name:
        raise ValueError("invalid CFBundleExecutable")
    bundle_id = info.get("CFBundleIdentifier", "")
    if not isinstance(bundle_id, str) or not bundle_id or "$" in bundle_id:
        raise ValueError("unresolved bundle identifier")
    if info.get("CFBundlePackageType") != "APPL":
        raise ValueError("input is not an application bundle")
    if info.get("DTPlatformName") != "iphoneos":
        raise ValueError("DTPlatformName must be iphoneos")
    executable = app / executable_name
    if executable.is_symlink():
        raise ValueError("application executable must be a regular file")
    iphone_arm64(executable)
    entries = sorted(app.rglob("*"))
    for path in entries:
        if path.name == "embedded.mobileprovision" or path.name == "_CodeSignature":
            raise ValueError("expected an unsigned app without signing/profile residue")
        if path.is_symlink() and not path.resolve().is_relative_to(app):
            raise ValueError("bundle contains an external symlink")
        if path.suffix.lower() in {".p7b", ".x963", ".p12", ".p8", ".pk8", ".mobileprovision"}:
            raise ValueError("accessory/signing material is excluded from this test artifact")
    output.parent.mkdir(parents=True, exist_ok=True)
    # ZIP Unix modes retain executable bits even when an artifact ZIP is downloaded on Windows.
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in [app, *entries]:
            archive_name = "Payload/" + path.relative_to(app.parent).as_posix()
            if path.is_symlink():
                entry = zipfile.ZipInfo(archive_name)
                entry.create_system = 3
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(entry, path.readlink().as_posix().encode("utf-8"))
            elif path.is_dir():
                entry = zipfile.ZipInfo(archive_name + "/")
                entry.create_system = 3
                entry.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
                archive.writestr(entry, b"")
            else:
                entry = zipfile.ZipInfo.from_file(path, archive_name)
                entry.create_system = 3
                # The executable must remain executable even in portable fixture tests on Windows.
                mode = stat.S_IFREG | (0o755 if path == executable or path.stat().st_mode & 0o111 else 0o644)
                entry.external_attr = mode << 16
                archive.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("IPA ZIP integrity check failed")
        if f"Payload/{app.name}/Info.plist" not in archive.namelist():
            raise ValueError("IPA payload layout invalid")
    metadata = {
        "ipa": output.name, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "bytes": output.stat().st_size, "revision": revision, "bundle_id": bundle_id,
        "version": str(info.get("CFBundleShortVersionString", "unknown")),
        "build": str(info.get("CFBundleVersion", "unknown")), "architecture": "arm64",
        "platform": "iphoneos", "signing": "unsigned; requires re-signing before installation",
        "accessory_identity_bundled": False, "kove450rr_vehicle_validation": "not performed",
        "kove450rr_live_integration": "not enabled; protocol preparation only",
    }
    output.with_suffix(output.suffix + ".json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(output.suffix + ".sha256").write_text(f"{metadata['sha256']}  {output.name}\n", encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--revision", default="unknown")
    args = parser.parse_args()
    try:
        result = package(args.app, args.output, args.revision)
    except (ValueError, OSError, plistlib.InvalidFileException) as error:
        parser.exit(1, f"IPA packaging failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
