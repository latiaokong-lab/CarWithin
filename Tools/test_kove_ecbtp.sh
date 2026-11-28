#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d "${TMPDIR:-/tmp}/carwithin-kove-ecbtp.XXXXXX")"
trap 'rm -rf "$work"' EXIT
swiftc -swift-version 5 -parse-as-library \
  "$root/Sources/TDSCarKitCore/EcBtpProtocol.swift" \
  "$root/Sources/TDSCarKitCore/EcBtpProvisioning.swift" \
  "$root/Tools/KoveEcBtpSmoke.swift" -o "$work/kove-ecbtp"
"$work/kove-ecbtp"
