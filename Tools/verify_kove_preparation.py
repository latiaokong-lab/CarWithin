#!/usr/bin/env python3
"""Verify checkout provenance and Xcode source registration; does not compile Swift."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

app = Path(__file__).resolve().parents[1]
workspace = app.parent
manifest = json.loads((app / "docs/kove450rr/SOURCES.json").read_text(encoding="utf-8"))
for repo in manifest["repositories"]:
    checkout = workspace / repo["directory"]
    if repo["directory"] == "CarWithin":
        # This is the adaptation repository: subsequent commits must descend from the pinned base.
        subprocess.run(["git", "-C", str(checkout), "merge-base", "--is-ancestor", repo["revision"], "HEAD"], check=True)
    else:
        revision = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        assert revision == repo["revision"], f"reference revision changed: {repo['directory']}"
for source in manifest["source_files"]:
    actual = hashlib.sha256((workspace / source["path"]).read_bytes()).hexdigest()
    assert actual == source["sha256_checkout_bytes"], f"source changed: {source['path']}"

project = (app / "TDSCarKit.xcodeproj/project.pbxproj").read_text(encoding="utf-8")
definitions = re.findall(r"^([0-9A-F]{24}) = \{", project, re.M)
assert len(definitions) == len(set(definitions)), "duplicate Xcode object ID"
group = re.search(r"isa = PBXGroup; children = \(([^)]*)\)", project).group(1)
phase = re.search(r"isa = PBXSourcesBuildPhase; [^\n]*?files = \(([^)]*)\)", project).group(1)
for path in ["Sources/TDSCarKitCore/EcBtpProtocol.swift", "Sources/TDSCarKitCore/EcBtpProvisioning.swift"]:
    ref = hashlib.sha1(("ref:" + path).encode()).hexdigest()[:24].upper()
    build = hashlib.sha1(("build:" + path).encode()).hexdigest()[:24].upper()
    assert project.count(f'path = "{path}"') == 1
    assert ref in definitions and build in definitions
    assert ref in group.split(",") and build in phase.split(",")
    assert f"{build} = {{ isa = PBXBuildFile; fileRef = {ref}; }};" in project
print(f"PASS provenance: CarWithin descends from pinned base; {len(manifest['repositories']) - 1} pinned reference repositories, {len(manifest['source_files'])} source hashes")
print("PASS static Xcode registration: two core sources, unique object IDs (Swift compilation NOT performed)")
