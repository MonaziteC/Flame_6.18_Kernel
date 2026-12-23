#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"
cd "$1"
for name in minigbm libdrm drm_hwcomposer; do
    git -c http.version=HTTP/1.1 clone -q --depth 1 -b android-17.0.0_r1 "https://android.googlesource.com/platform/external/$name" "$name"
    echo "$name $(git -C "$name" rev-parse HEAD)"
done
