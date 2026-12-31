#!/usr/bin/env bash
set -euo pipefail
[[ $# == 2 ]] || { echo 'usage: apply-combined.sh ACK_TREE FLAME_REPO'; exit 2; }
ack=$(realpath "$1"); repo=$(realpath "$2")
for f in "$repo"/research/coral-port/after-f18/*.patch "$repo"/research/coral-port/slpi-manual-next/flame-slpi-manual-boot.patch; do
 git -C "$ack" apply --check "$f"
 git -C "$ack" apply "$f"
done
patch -d "$ack" -p1 --batch --fuzz=0 -R --dry-run <"$repo/research/flame-audio/r23-f25/patches/05-audio-qdsp6-codec-machine-f25.patch"
