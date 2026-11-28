#!/usr/bin/env python3
"""Write the observed build outcome, including failures, to the Actions summary."""
import json
import os
from pathlib import Path

report = Path("build/artifacts/CarWithin-kove450rr-prep-unsigned.ipa.json")
lines = ["## CarWithin iOS test build", "", f"- Source revision: `{os.environ.get('GITHUB_SHA', 'unknown')}`",
         f"- Swift test job: **{os.environ.get('TEST_RESULT', 'unknown')}**",
         f"- iOS build job before summary: **{os.environ.get('BUILD_STATUS', 'unknown')}**"]
if report.exists():
    metadata = json.loads(report.read_text(encoding="utf-8"))
    lines += [f"- IPA: `{metadata['ipa']}`", f"- SHA-256: `{metadata['sha256']}`",
              f"- Version: {metadata['version']} ({metadata['build']})", "- Signing: unsigned; re-sign before installing"]
else:
    lines.append("- IPA: **not produced**; inspect test/compiler logs")
lines += ["", "This build contains protocol preparation only; KOVE 450RR BLE/video integration is not enabled.",
          "No accessory authentication identity is bundled. Successful signing/installation does not prove a working local CarPlay session.", ""]
with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
    stream.write("\n".join(lines))
