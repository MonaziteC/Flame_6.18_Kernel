#!/usr/bin/env bash
set -euo pipefail
[[ $# == 2 ]] || { echo 'usage: apply-r2.sh ACK_TREE FLAME_REPO'; exit 2; }
ack=$(realpath "$1"); repo=$(realpath "$2"); here=$(cd "$(dirname "$0")" && pwd)
# Start only after the pinned five F25 patches have been applied.
for f in "$repo"/research/coral-port/after-f18/*.patch "$repo"/research/coral-port/slpi-manual-next/flame-slpi-manual-boot.patch; do
 git -C "$ack" apply --check "$f"
 git -C "$ack" apply "$f"
done
for f in "$here"/01-f25-preserve-cs35l36-limits.patch "$here"/02-f25-usb-profile1-dtb.patch "$here"/03-f25-usb-profile1-drivers.patch; do
 patch -d "$ack" -p1 --batch --fuzz=0 --dry-run <"$f"
 patch -d "$ack" -p1 --batch --fuzz=0 <"$f"
done
patch -d "$ack" -p1 --batch --fuzz=0 -R --dry-run <"$repo/research/flame-audio/r23-f25/patches/05-audio-qdsp6-codec-machine-f25.patch"
