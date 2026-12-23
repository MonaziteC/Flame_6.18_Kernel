#!/usr/bin/env bash
# Standard, developer-only graphics module build. No partition or boot image
# is generated or deployed. The ordinary AOSP checks must remain enabled.
set -eo pipefail
src=$(cd "$(dirname "$0")/../.." && pwd)
: "${RUNNER_TEMP:?Run on an isolated hosted CI machine}"
log="$RUNNER_TEMP/flame-selective-logs"
top="$RUNNER_TEMP/flame-selective-tree"
mkdir -p "$log"
test ! -e "$top"
mkdir "$top"
cd "$top"
manifest=c16cfd0c95c5c3d7f5f2ef85b5b3140787db2035
localmanifest=78114cf3aa3dc9d6f39a1174780fda8a22f1e784
command -v repo
git config --global user.name "Flame CI"
git config --global user.email "ci@example.invalid"
git lfs install
cache="$RUNNER_TEMP/flame-public-git-cache"
mkdir -p "$cache"
repo init --reference="$cache" -u https://github.com/PixelOS-AOSP/android_manifest.git -b "$manifest" \
    --manifest-upstream-branch=refs/heads/seventeen --depth=1 --git-lfs
test "$(git -C .repo/manifests rev-parse HEAD)" = "$manifest"
mkdir -p .repo/local_manifests
curl -fsSL --retry 3 "https://raw.githubusercontent.com/its-hecker/pixelos-flame-local-manifest/$localmanifest/floral.xml" >.repo/local_manifests/floral.xml
cp "$src/research/graphics/selective-revisions.xml" .repo/local_manifests/selective-revisions.xml
sha256sum .repo/local_manifests/floral.xml .repo/local_manifests/selective-revisions.xml
repo manifest -o "$log/manifest.xml"
# Fail rather than invent a project or disable missing dependencies.
repo list -a -p > "$log/manifest-paths.txt"
printf 'project\trevision\tproject_MiB\tworkspace_free_MiB\n' > "$log/selected.tsv"
while IFS= read -r p; do
    case "$p" in ''|\#*) continue;; esac
    grep -Fxq "$p" "$log/manifest-paths.txt"
    echo "=== SYNC $p ==="
    df -Pm "$top"
    timeout --foreground 12m repo sync --no-manifest-update --fail-fast --no-tags --no-clone-bundle -c -j1 "$p"
    rev=$(git -C "$p" rev-parse HEAD)
    printf '%s\t%s\t%s\t%s\n' "$p" "$rev" "$(du -sm "$p" | cut -f1)" "$(df -Pm "$top" | awk 'END {print $4}')" | tee -a "$log/selected.tsv"
    if [[ "$p" == external/go-cmp ]]; then
        # Exactly the native Go bootstrap commands from upstream soong_ui.bash.
        # Fail here before downloading the much larger toolchain worktrees.
        echo '=== NATIVE GO TOOL BOOTSTRAP ==='
        (
            export TOP="$top"
            source build/soong/scripts/microfactory.bash
            soong_build_go soong_ui android/soong/cmd/soong_ui
            soong_build_go mk2rbc android/soong/mk2rbc/mk2rbc
            soong_build_go rbcrun rbcrun/rbcrun
            soong_build_go release-config android/soong/cmd/release_config/release_config
        )
    fi
done < "$src/research/graphics/selective-projects.txt"
# Verify the already-pinned component inputs before touching their build config.
test "$(git -C external/minigbm rev-parse HEAD)" = ce79bbee67b3e2ea7abb110e1415e9ceceaa6471
test "$(git -C external/libdrm rev-parse HEAD)" = 12b44e2c3b5186a7e84a5f21830b077cb8587861
test "$(git -C external/drm_hwcomposer rev-parse HEAD)" = 87daba89b05fabc7f1e9316e3f283f19fd0c45cd
test "$(git -C device/google/coral rev-parse HEAD)" = 938cd7d973142fa13514e3b763a2c1bb7267bbfd
# Only include the existing graphics make/config hunks; do not apply init,
# manifest, service, permission, security or startup changes in this build.
p="$src/research/flame-integration/flame-drm.patch"
git -C device/google/coral apply --check --include=device-common.mk --include=BoardConfig-common.mk "$p"
git -C device/google/coral apply --include=device-common.mk --include=BoardConfig-common.mk "$p"
test "$(git -C device/google/coral diff --name-only | sort | tr '\n' ' ')" = "BoardConfig-common.mk device-common.mk "
git -C device/google/coral diff --check
p="$src/research/flame-integration/flame-scanout.patch"
git -C external/minigbm apply --check "$p"
git -C external/minigbm apply "$p"
test "$(git -C external/minigbm diff --name-only)" = msm.c
git -C external/minigbm diff --check
# Resolve the same release config that PixelOS breakfast would select.
# Use the normal lunch entry directly, avoiding the automatic roomservice lookup
# that reports unrelated bootstrap failures as a missing device repository.
source build/envsetup.sh
source vendor/lineage/vars/aosp_target_release
[[ "$aosp_target_release" =~ ^[a-zA-Z0-9_]+$ ]]
lunch "custom_flame-${aosp_target_release}-userdebug"
test "$TARGET_PRODUCT" = custom_flame
test "$(get_build_var TARGET_DEVICE)" = flame
test "$(get_build_var TARGET_ARCH)" = arm64
test "$(get_build_var TARGET_2ND_ARCH)" = arm
printf '=== GRAPH VALIDATION ===\n'
m -j2 nothing
printf '=== GRAPHICS MODULE BUILD ===\n'
m -j2 android.hardware.graphics.allocator-service.minigbm mapper.minigbm com.android.hardware.graphics.composer.drm_hwcomposer
printf 'Component build completed; no vendor image, product-level verification or device validation was performed.\n'
