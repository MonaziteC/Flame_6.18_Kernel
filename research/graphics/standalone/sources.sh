#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"
cd "$1"
for name in minigbm libdrm drm_hwcomposer; do
    git -c http.version=HTTP/1.1 clone -q --depth 1 -b android-17.0.0_r1 "https://android.googlesource.com/platform/external/$name" "$name"
    echo "$name $(git -C "$name" rev-parse HEAD)"
done
for pair in minigbm:ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 libdrm:12b44e2c3b5186a7e84a5f21830b077cb8587861 drm_hwcomposer:87daba89b05fabc7f1e9316e3f283f19fd0c45cd; do
    test "$(git -C "${pair%:*}" rev-parse HEAD)" = "${pair#*:}"
done
