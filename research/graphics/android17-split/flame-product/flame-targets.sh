#!/usr/bin/env bash
# A separate full PixelOS source tree on an approved, ordinary Unix builder.
set -euo pipefail
if [ "$#" -ne 2 ]; then
    echo "usage: $0 {manifest|apply|verify|build} <disposable PixelOS checkout>" >&2
    exit 2
fi
action="$1"
top=$(realpath -- "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
patch="$here/.."
manifest="$top/.repo/manifests"
device="$top/device/google/coral"
composer="$top/external/drm_hwcomposer"
minigbm="$top/external/minigbm"
declare -a roots=("$manifest" "$device" "$top/vendor/google/flame" "$composer" "$minigbm"
                  "$top/external/libdrm" "$top/external/mesa3d"
                  "$top/hardware/interfaces" "$top/frameworks/native")
declare -a revs=(f6569165434bab2e0e5b342d043aa873f66515c4 938cd7d973142fa13514e3b763a2c1bb7267bbfd
                  8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4 87daba89b05fabc7f1e9316e3f283f19fd0c45cd
                  ce79bbee67b3e2ea7abb110e1415e9ceceaa6471 12b44e2c3b5186a7e84a5f21830b077cb8587861
                  1d7b6318b9e4f86b4bb5a60c5d5fa873deb6e517 557052f4f3c8bbf3175e4dc74d428a13f298ccc1
                  3e11c2b9ced2443c1a3cfd9d839a6449318e85e6)

cmp -- "$here/40-flame-v18-graphics.xml" "$top/.repo/local_manifests/40-flame-v18-graphics.xml" || {
    echo "Refusing: V18 local manifest must be installed in a separate checkout before repo sync." >&2
    exit 1
}
test "$(git hash-object "$top/.repo/local_manifests/10-floral.xml")" = 1240db9a08b99c39aed51f0d533775b266975b3b
if [[ "$action" == manifest ]]; then
    python3 - "$top" "${roots[@]:1}" "${revs[@]:1}" <<'PY'
import sys, pathlib, xml.etree.ElementTree as ET
top = pathlib.Path(sys.argv[1])
root = ET.parse(top / ".flame-logs/resolved.xml")
n = (len(sys.argv)-2)//2
for path, sha in zip(sys.argv[2:2+n],sys.argv[2+n:],strict=True):
    rel = pathlib.Path(path).relative_to(top).as_posix()
    matches = [p for p in root.findall("project") if p.get("path",p.get("name"))==rel]
    if len(matches)!=1 or matches[0].get("revision")!=sha:
        raise SystemExit(f"Expected a single pin for {rel} at {sha}")
    print(rel, sha)
PY
    exit 0
fi
for i in "${!roots[@]}"; do
    got=$(git -C "${roots[i]}" rev-parse HEAD)
    if [ "$got" != "${revs[i]}" ]; then
        printf 'Wrong revision of %s: %s != %s\n' "${roots[i]}" "$got" "${revs[i]}" >&2
        exit 1
    fi
done
test "$(cat "$top/external/mesa3d/VERSION")" = 26.1.0
test -f "$top/external/mesa3d/android/Android.mk"
test -f "$top/external/mesa3d/src/util/u_gralloc/u_gralloc_imapper5_api.cpp"

precheck_patch() {
    local repo="$1" file="$2"
    if git -C "$repo" apply --reverse --check "$file" 2>/dev/null; then return; fi
    test -z "$(git -C "$repo" status --porcelain)"
    git -C "$repo" apply --check "$file"
}
stage_patch() {
    local repo="$1" file="$2"
    if git -C "$repo" apply --reverse --check "$file" 2>/dev/null; then return; fi
    git -C "$repo" apply "$file"
}
verify_changes() {
    local repo="$1" expected
    shift
    expected=$(printf '%s\n' "$@" | LC_ALL=C sort)
    test "$(git -C "$repo" diff --name-only HEAD | LC_ALL=C sort)" = "$expected"
    test -z "$(git -C "$repo" ls-files --others --exclude-standard)"
}
verify() {
    verify_changes "$composer" drm/DrmDevice.cpp drm/DrmDevice.h drm/ResourceManager.cpp
    verify_changes "$minigbm" msm.c
    python3 "$here/verify_flame_device.py" "$device"
    git -C "$composer" apply --reverse --check "$patch/0001-composer-select-kms-driver.patch"
    git -C "$minigbm" apply --reverse --check "$patch/0002-minigbm-msm-strict-linear.patch"
}
case "$action" in
    apply)
        precheck_patch "$device" "$here/0003-flame-source-product.patch"
        precheck_patch "$composer" "$patch/0001-composer-select-kms-driver.patch"
        precheck_patch "$minigbm" "$patch/0002-minigbm-msm-strict-linear.patch"
        stage_patch "$device" "$here/0003-flame-source-product.patch"
        stage_patch "$composer" "$patch/0001-composer-select-kms-driver.patch"
        stage_patch "$minigbm" "$patch/0002-minigbm-msm-strict-linear.patch"
        verify
        ;;
    verify) verify ;;
    build)
        verify
        if [ "${WITH_AVB:-true}" != true ]; then
            echo "Refusing to build with verification disabled." >&2
            exit 1
        fi
        export WITH_AVB=true USE_RBE=false USE_GOMA=false
        export OUT_DIR="$top/out-flame-v18-graphics"
        mkdir -p "$OUT_DIR"
        # Record exactly resolved projects, including any branch-pinned platform projects.
        (cd "$top" && repo manifest -r -o "$OUT_DIR/source-lock.xml")
        (
          set +u
          cd "$top"
          source build/envsetup.sh
          breakfast flame userdebug
          set -u
          test "$TARGET_PRODUCT" = custom_flame
          m -j"${FLAME_JOBS:-4}" nothing
          m -j"${FLAME_JOBS:-4}" \
            com.android.hardware.graphics.composer.drm_hwcomposer \
            android.hardware.graphics.allocator-service.minigbm mapper.minigbm \
            libgallium_dri libEGL_mesa libGLESv1_CM_mesa libGLESv2_mesa vulkan.freedreno
        )
        # Targeted products only. The staged vendor/system gate is separate.
        python3 "$here/audit_component_output.py" "$OUT_DIR/target/product/flame"
        ;;
    *) echo "Unknown action: $action" >&2; exit 2 ;;
esac
