#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <clean-ack-3dd93d5-dir> <patches-dir>" >&2
    exit 1
fi

ACK_DIR="$1"
PATCH_DIR="$2"

for p in \
    01-dts-bindings-core-fs.patch \
    02-drm-panel-camera-peripherals.patch \
    03-flame-security-qseecom-ion.patch \
    04-audio-flame-new-subsystems.patch \
    05-audio-qdsp6-codec-machine-f25.patch; do
    echo "Applying $p ..."
    patch -d "$ACK_DIR" -p1 --batch --fuzz=0 < "$PATCH_DIR/$p"
done

echo "All 5 R23-F25 baseline patches applied cleanly with --fuzz=0."
