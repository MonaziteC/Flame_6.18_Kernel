#!/usr/bin/env bash
set -euo pipefail
cd "$1"
sed -n '56,70p;127,166p' minigbm/Android.bp
grep -h '^#include' minigbm/cros_gralloc/*.{h,cc} | sort -u
grep -nE 'name:|shared_libs:|static_libs:|libminigbm_gralloc' minigbm/cros_gralloc/*/Android.bp || true
grep -nE 'gralloc|usage|DRM_FORMAT_|native_handle|property' minigbm/cros_gralloc/cros_gralloc_driver.cc | head -85 || true
grep -nE 'HAL_PIXEL|#include|native_handle' minigbm/cros_gralloc/cros_gralloc_handle.h
