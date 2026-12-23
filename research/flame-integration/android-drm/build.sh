#!/usr/bin/env bash
set -euo pipefail
cd "$1"
for n in minigbm libdrm drm_hwcomposer; do
    echo "$n"
    ls "$n"
    grep -nE 'name:|srcs:|\.c"|msm|USE_|include_dirs' "$n/Android.bp" | head -150 || true
done
grep -nE 'renderD|card[0-9]|drmOpen|DRM_NODE|OpenDrm' minigbm/cros_gralloc/*.cc || true
grep -rnE '/dev/dri|vendor.hwc.drm' drm_hwcomposer --include='*.cpp' --include='*.h' || true
sudo apt-get update -qq
sudo apt-get install -y libdrm-dev
make -C minigbm -j4 DRV_MSM=1
