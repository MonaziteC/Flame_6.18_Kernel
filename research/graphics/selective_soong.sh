#!/usr/bin/env bash
# Standard graphics-only Soong module build; a single CI job retains its
# checked-out source and OUT_DIR between all phases.
set -eo pipefail
src=$(cd "$(dirname "$0")/../.." && pwd)
: "${RUNNER_TEMP:?}"
log="$RUNNER_TEMP/flame-selective-logs"
top="$RUNNER_TEMP/flame-selective-tree"
cache="$RUNNER_TEMP/flame-public-git-cache"
mkdir -p "$log"
if [[ ${1:-} != --inner ]]; then
    phase="${1:?Supply a phase}"
    case "$phase" in
      init) limit=300;;
      sync-bootstrap|bootstrap) limit=600;;
      sync-clang) limit=900;;
      sync-rust) limit=720;;
      sync-sdk|sync-host-tools) limit=600;;
      sync-device|sync-frameworks|sync-gms) limit=900;;
      sync-pixel-vendor) limit=600;;
      sync-platform) limit=1200;;
      configure) limit=300;;
      graph) limit=1200;;
      allocator-mapper|composer) limit=1800;;
      *) exit 2;;
    esac
    test -s "$log/job-start"
    job_start=$(cat "$log/job-start")
    now=$(date +%s)
    remaining=$((job_start+75*60-now))
    if (( remaining <= 0 )); then echo "Work budget exhausted before $phase" | tee -a "$log/resource.log"; exit 124; fi
    if (( remaining < limit )); then limit=$remaining; fi
    reserve=4096
    free=$(df -Pm "$RUNNER_TEMP" | awk 'END {print $4}')
    if (( free <= reserve )); then echo "Insufficient reserved disk before $phase: $free MiB" | tee -a "$log/resource.log"; exit 75; fi
    printf '=== %s started %s; budget %ss, free %s MiB ===\n' "$phase" "$(date -u +%FT%TZ)" "$limit" "$free" | tee -a "$log/resource.log"
    setsid bash -c 'set -o pipefail; bash "$1" --inner "$2" 2>&1 | tee "$3"' _ "$0" "$phase" "$log/$phase.log" &
    pid=$!
    deadline=$((now+limit))
    rc=0
    while kill -0 "$pid" 2>/dev/null; do
        free=$(df -Pm "$RUNNER_TEMP" | awk 'END {print $4}')
        now=$(date +%s)
        if (( free <= reserve )); then rc=75; elif (( now >= deadline )); then rc=124; else sleep 2; continue; fi
        echo "Stopping $phase: guard status=$rc, actual free=$free MiB" | tee -a "$log/resource.log"
        kill -TERM -- "-$pid" 2>/dev/null || true
        sleep 2
        kill -KILL -- "-$pid" 2>/dev/null || true
        wait "$pid" || true
        exit "$rc"
    done
    wait "$pid" || rc=$?
    printf '=== %s ended %s; status=%s ===\n' "$phase" "$(date -u +%FT%TZ)" "$rc" | tee -a "$log/resource.log"
    df -Pm "$RUNNER_TEMP" | tee -a "$log/resource.log"
    exit "$rc"
fi
phase="${2:?Missing inner phase}"
if [[ "$phase" == init ]]; then
    test ! -e "$top"
    mkdir "$top"
    mkdir -p "$cache"
    cd "$top"
    manifest=c16cfd0c95c5c3d7f5f2ef85b5b3140787db2035
    localmanifest=78114cf3aa3dc9d6f39a1174780fda8a22f1e784
    command -v repo
    git config --global user.name "Flame CI"
    git config --global user.email "ci@example.invalid"
    git lfs install
    repo init --reference="$cache" -u https://github.com/PixelOS-AOSP/android_manifest.git -b "$manifest" \
       --manifest-upstream-branch=refs/heads/seventeen --depth=1 --git-lfs
    test "$(git -C .repo/manifests rev-parse HEAD)" = "$manifest"
    mkdir -p .repo/local_manifests
    curl -fsSL --retry 3 "https://raw.githubusercontent.com/its-hecker/pixelos-flame-local-manifest/$localmanifest/floral.xml" >.repo/local_manifests/floral.xml
    cp "$src/research/graphics/selective-revisions.xml" .repo/local_manifests/selective-revisions.xml
    sha256sum .repo/local_manifests/floral.xml .repo/local_manifests/selective-revisions.xml
    repo manifest -o "$log/manifest.xml"
    repo list -a -p > "$log/manifest-paths.txt"
    printf 'project\trevision\tproject_MiB\tworkspace_free_MiB\n' > "$log/selected.tsv"
    exit 0
fi
cd "$top"
test -s "$log/manifest-paths.txt"
# The source pass is explicit. Small public projects sync with two workers;
# large toolchain/GMS projects never compete for disk in parallel.
phase_for() {
    case "$1" in
      build/make|build/blueprint|build/soong|build/pesto|build/release|prebuilts/go/linux-x86|external/golang-protobuf|external/starlark-go|external/pogreb|prebuilts/bazel/common|external/go-cmp) echo sync-bootstrap;;
      prebuilts/clang/host/linux-x86) echo sync-clang;;
      prebuilts/rust*|prebuilts/rust-toolchain/*) echo sync-rust;;
      prebuilts/sdk) echo sync-sdk;;
      prebuilts/*) echo sync-host-tools;;
      vendor/pixel/gms) echo sync-gms;;
      vendor/pixel/*) echo sync-pixel-vendor;;
      device/*|hardware/*|vendor/google/flame|vendor/hecker/*|vendor/lunaris/*|vendor/qcom/*) echo sync-device;;
      frameworks/*) echo sync-frameworks;;
      *) echo sync-platform;;
    esac
}
if [[ "$phase" == sync-* ]]; then
    projects=()
    while IFS= read -r p; do
        case "$p" in ''|\#*) continue;; esac
        grep -Fxq "$p" "$log/manifest-paths.txt"
        if [[ $(phase_for "$p") == "$phase" ]]; then projects+=("$p"); fi
    done < "$src/research/graphics/selective-projects.txt"
    (( ${#projects[@]} > 0 ))
    printf 'Selected %s projects for %s\n' "${#projects[@]}" "$phase"
    printf '%s\n' "${projects[@]}"
    case "$phase" in sync-clang|sync-rust|sync-sdk|sync-host-tools|sync-gms) workers=1;; *) workers=2;; esac
    rc=0
    repo sync --no-manifest-update --fail-fast --no-tags --no-clone-bundle -c -j"$workers" "${projects[@]}" || rc=$?
    for p in "${projects[@]}"; do
        # Even a failed batch records which actual public checkouts exist.
        [[ -e "$p/.git" ]] || continue
        rev=$(git -C "$p" rev-parse HEAD) || continue
        printf '%s\t%s\t%s\t%s\n' "$p" "$rev" "$(du -sm "$p" | cut -f1)" "$(df -Pm "$top" | awk 'END {print $4}')" | tee -a "$log/selected.tsv"
    done
    exit "$rc"
fi
if [[ "$phase" == bootstrap ]]; then
    export TOP="$top"
    source build/soong/scripts/microfactory.bash
    # Exact normal upstream soong_ui.bash native tools.
    soong_build_go soong_ui android/soong/cmd/soong_ui
    soong_build_go mk2rbc android/soong/mk2rbc/mk2rbc
    soong_build_go rbcrun rbcrun/rbcrun
    soong_build_go release-config android/soong/cmd/release_config/release_config
    exit 0
fi
if [[ "$phase" == configure ]]; then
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
else
    # Require the original graphics-only changes, never mutate the product
    # manifest, services or security policy to fix an ordinary dependency error.
    test "$(git -C device/google/coral diff --name-only | sort | tr '\n' ' ')" = "BoardConfig-common.mk device-common.mk "
    test "$(git -C external/minigbm diff --name-only)" = msm.c
fi
# Every normal build invocation reuses this tree and its existing out/.
# The selected release is sourced from PixelOS, never guessed or overridden.
source build/envsetup.sh
source vendor/lineage/vars/aosp_target_release
[[ "$aosp_target_release" =~ ^[a-zA-Z0-9_]+$ ]]
lunch "custom_flame-${aosp_target_release}-userdebug"
test "$TARGET_PRODUCT" = custom_flame
test "$(get_build_var TARGET_DEVICE)" = flame
test "$(get_build_var TARGET_ARCH)" = arm64
test "$(get_build_var TARGET_2ND_ARCH)" = arm
case "$phase" in
  configure) ;;
  graph) m -j2 nothing ;;
  allocator-mapper) m -j2 android.hardware.graphics.allocator-service.minigbm mapper.minigbm ;;
  composer) m -j2 com.android.hardware.graphics.composer.drm_hwcomposer
    echo 'Component targets built; no vendor image, integrated product or device validation is claimed.';;
  *) exit 2;;
esac
