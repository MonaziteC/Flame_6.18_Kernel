#!/usr/bin/env bash
# Public graphics sources only; never prepares or alters authentication, init or VINTF.
set -euo pipefail
action=${1:?usage: selective_profile.sh apply-or-verify PIXELOS_ROOT}
top=$(cd "${2:?missing source root}" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
[[ "$action" == apply || "$action" == verify ]] || exit 2
device="$top/device/google/coral"
hwc="$top/external/drm_hwcomposer"
gbm="$top/external/minigbm"
pin() { test "$(git -C "$1" rev-parse HEAD)" = "$2"; }
pin "$device" 938cd7d973142fa13514e3b763a2c1bb7267bbfd
pin "$hwc" 87daba89b05fabc7f1e9316e3f283f19fd0c45cd
pin "$gbm" ce79bbee67b3e2ea7abb110e1415e9ceceaa6471
pin "$top/external/libdrm" 12b44e2c3b5186a7e84a5f21830b077cb8587861

device_patch="$here/../flame-integration/flame-drm.patch"
include=(--include=BoardConfig-common.mk --include=device-common.mk)
auto="$here/../flame-integration/flame-scanout.patch"
explicit="$here/android17-split/0002-minigbm-msm-strict-linear.patch"
selector="$here/android17-split/0001-composer-select-kms-driver.patch"
if [[ "$action" == apply ]]; then
    # Use on the new dedicated graphics checkout. Precheck all patches before changing any.
    for dir in "$device" "$hwc" "$gbm"; do
        test -z "$(git -C "$dir" status --porcelain --untracked-files=no)"
    done
    git -C "$device" apply --check "${include[@]}" "$device_patch"
    git -C "$hwc" apply --check "$selector"
    git -C "$gbm" apply --check "$auto" "$explicit"
    git -C "$device" apply "${include[@]}" "$device_patch"
    git -C "$hwc" apply "$selector"
    git -C "$gbm" apply "$auto" "$explicit"
fi
paths() {
    local dir="$1"; shift
    diff -u <(printf '%s\n' "$@" | LC_ALL=C sort) <(git -C "$dir" diff --name-only HEAD | LC_ALL=C sort)
    git -C "$dir" diff --check HEAD
}
paths "$device" BoardConfig-common.mk device-common.mk
paths "$hwc" drm/DrmDevice.cpp drm/DrmDevice.h drm/ResourceManager.cpp
paths "$gbm" msm.c
git -C "$device" apply --reverse --check "${include[@]}" "$device_patch"
git -C "$hwc" apply --reverse --check "$selector"
git -C "$gbm" apply --reverse --check "$explicit" "$auto"
