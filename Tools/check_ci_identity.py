#!/usr/bin/env python3
"""This unsigned CI job deliberately builds without accessory credentials."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
files = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode("utf-8").split("\0")
forbidden_suffixes = {".p7b", ".x963", ".p12", ".p8", ".pk8", ".mobileprovision", ".provisionprofile"}
for name in filter(None, files):
    path = Path(name)
    if path.suffix.lower() in forbidden_suffixes or name.startswith("App/BundledIdentity/"):
        raise SystemExit("Refusing credential-bearing sources in the unsigned CI job.")
identity = root / "App/BundledIdentity"
if identity.exists() and any(path.is_file() for path in identity.rglob("*")):
    raise SystemExit("Unsigned CI expects App/BundledIdentity to be empty.")
print("PASS: no staged accessory identity or Apple signing material in unsigned CI input")
