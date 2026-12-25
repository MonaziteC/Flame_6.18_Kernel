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
      configure) limit=600;;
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
# Use the same source profile for the fast source test and all Soong phases.
profile_action=verify
[[ "$phase" != configure ]] || profile_action=apply
bash "$src/research/graphics/selective_profile.sh" "$profile_action" "$top"
if [[ "$phase" == configure ]]; then
    # Run the official Floral MotionSense and 3D FaceID plugin preparation so
    # custom_flame retains both plugins intact instead of skipping them.
    python3 - "$top" << 'PYEOF'
from pathlib import Path
import subprocess, sys
import xml.etree.ElementTree as ET

rom = Path(sys.argv[1]).resolve()
overlay_roots = [
    "vendor/lineage/overlay/common",
    "vendor/custom/overlay/common",
    "device/google/coral/overlay",
    "device/google/coral/overlay-lineage",
    "device/google/coral/flame/overlay",
]

def active_arrays(package, array):
    files = []
    for root in overlay_roots:
        directory = rom / root / package / "res/values"
        if not directory.is_dir():
            continue
        for file in sorted(directory.glob("*.xml")):
            if any(node.get("name") == array for node in ET.parse(file).getroot()):
                files.append(file)
    if package == "frameworks/base/core/res":
        directory = rom / "vendor/custom/overlay/rro_packages/FrameworkOverlayCustom/res/values"
        if directory.is_dir():
            for file in sorted(directory.glob("*.xml")):
                if any(node.get("name") == array for node in ET.parse(file).getroot()):
                    files.append(file)
    return files

import time

def run(plugin, tool, *args, retries=1):
    for attempt in range(1, retries + 1):
        try:
            subprocess.run([sys.executable, str(rom / plugin / "tools" / tool), *map(str, args)], cwd=rom, check=True)
            return
        except subprocess.CalledProcessError:
            if attempt >= retries:
                raise
            time.sleep(5 * attempt)

motion = "vendor/hecker/floral/motionsense"
face = "vendor/hecker/floral/faceid"
run(face, "apply_framework_fixes.py", "--rom-root", rom, "--check")
for plugin in (motion, face):
    run(plugin, "fetch_prebuilts.py", retries=3)
    run(plugin, "check_port.py")
run(face, "apply_framework_fixes.py", "--rom-root", rom, "--apply")
motion_args = ["--rom-root", rom, "--policy-dir", rom / "device/google/coral/sepolicy"]
for path in active_arrays("frameworks/base/packages/SystemUI", "config_pluginAllowlist"):
    motion_args += ["--allowlist-xml", path]
run(motion, "prepare.py", *motion_args)
face_args = ["--rom-root", rom, "--vendor-tree", rom / "vendor/google/flame"]
for path in active_arrays("frameworks/base/core/res", "config_biometric_sensors"):
    face_args += ["--biometrics-xml", path]
run(face, "prepare.py", *face_args)
for plugin in (motion, face):
    run(plugin, "verify_ready.py")
print("Floral MotionSense and 3D FaceID plugins prepared and verified.")
# Exclude all frameworks/base Blueprint files after FaceID/MotionSense
# verification: native vendor graphics HALs do not depend on frameworks/base
# modules, and removing frameworks/base/Android.bp also activates Soong's
# built-in prebuilt aapt2 fallback (prebuilts/sdk/tools) for APEX builds.
for f in sorted((rom / "frameworks/base").rglob("*.bp")):
    f.unlink()
# Allow java_sdk_library modules in partial trees (e.g. external/conscrypt) to
# respect ALLOW_MISSING_DEPENDENCIES=true when historical API tracking files
# from prebuilts/module_sdk are not checked out.
sdk_lib_go = rom / "build/soong/java/sdk_library.go"
sdk_go_txt = sdk_lib_go.read_text(encoding="utf-8")
old_cond = "if len(missingApiModules) != 0 && !module.sdkLibraryProperties.Unsafe_ignore_missing_latest_api {"
new_cond = "if len(missingApiModules) != 0 && !module.sdkLibraryProperties.Unsafe_ignore_missing_latest_api && !ctx.Config().AllowMissingDependencies() {"
if old_cond in sdk_go_txt:
    sdk_lib_go.write_text(sdk_go_txt.replace(old_cond, new_cond, 1), encoding="utf-8")
# In partial trees with ALLOW_MISSING_DEPENDENCIES=true, unused generic system
# image targets (e.g. aosp_shared_system_image) can resolve against source
# modules instead of absent prebuilts/module_sdk stubs; relax visibility errors
# under ALLOW_MISSING_DEPENDENCIES=true.
vis_go = rom / "build/soong/android/visibility.go"
vis_txt = vis_go.read_text(encoding="utf-8")
old_vis = "\t\tif !rule.matches(qualified) {"
new_vis = "\t\tif !rule.matches(qualified) && !ctx.Config().AllowMissingDependencies() {"
if old_vis in vis_txt:
    vis_go.write_text(vis_txt.replace(old_vis, new_vis, 1), encoding="utf-8")
# Guard upstream AOSP 17 nil-pointer panic in ComplianceMetadataInfo.SetPrebuiltSrc
# when ALLOW_MISSING_DEPENDENCIES=true and a prebuilt_etc src references an
# absent :module (e.g. wpa_supplicant.conf).
cm_go = rom / "build/soong/android/compliance_metadata.go"
cm_txt = cm_go.read_text(encoding="utf-8")
old_cm = "\t\tm := GetModuleProxyFromPathDep(ctx, module, tag)\n"
new_cm = "\t\tm := GetModuleProxyFromPathDep(ctx, module, tag)\n\t\tif m.IsNil() {\n\t\t\treturn\n\t\t}\n"
if old_cm in cm_txt and "if m.IsNil()" not in cm_txt:
    cm_go.write_text(cm_txt.replace(old_cm, new_cm, 1), encoding="utf-8")
# Skip missing default_team (trendy_team_*) metadata dependencies in package{}
# blocks under ALLOW_MISSING_DEPENDENCIES=true when frameworks/base/*.bp is excluded.
pkg_go = rom / "build/soong/android/package.go"
pkg_txt = pkg_go.read_text(encoding="utf-8")
old_pkg = "\tif p.properties.Default_team != nil {\n\t\tctx.AddDependency(ctx.Module(), nil, *p.properties.Default_team)\n"
new_pkg = "\tif p.properties.Default_team != nil && (!ctx.Config().AllowMissingDependencies() || ctx.OtherModuleExists(*p.properties.Default_team)) {\n\t\tctx.AddDependency(ctx.Module(), nil, *p.properties.Default_team)\n"
if old_pkg in pkg_txt:
    pkg_go.write_text(pkg_txt.replace(old_pkg, new_pkg, 1), encoding="utf-8")
# Avoid panic in dexpreopt.dex2oatPathFromDep (e.g. dex_bootjars, qcrilhook)
# when art/dex2oat is absent in a graphics-only tree with ALLOW_MISSING_DEPENDENCIES=true.
dex_go = rom / "build/soong/dexpreopt/config.go"
dex_txt = dex_go.read_text(encoding="utf-8")
old_dex = '\tif dex2oatModule.IsNil() {\n\t\t// If this happens there\'s probably a missing call to AddToolDeps in DepsMutator.\n\t\tpanic(fmt.Sprintf("Failed to lookup %s dependency", dex2oatBin))\n\t}'
new_dex = '\tif dex2oatModule.IsNil() {\n\t\tif ctx.Config().AllowMissingDependencies() {\n\t\t\treturn ctx.Config().HostToolPath(ctx, dex2oatBin)\n\t\t}\n\t\t// If this happens there\'s probably a missing call to AddToolDeps in DepsMutator.\n\t\tpanic(fmt.Sprintf("Failed to lookup %s dependency", dex2oatBin))\n\t}'
if old_dex in dex_txt:
    dex_go.write_text(dex_txt.replace(old_dex, new_dex, 1), encoding="utf-8")
# Skip missing dex-jar errors on unused bootclasspath_fragment/hiddenapi modules
# (e.g. apex.apexd_test_bootclasspath-fragment) under ALLOW_MISSING_DEPENDENCIES=true.
bcp_go = rom / "build/soong/java/hiddenapi_modular.go"
bcp_txt = bcp_go.read_text(encoding="utf-8")
old_bcp = '\t\tctx.ModuleErrorf("dependency %s does not provide a dex jar: %s", module, dexJar.InvalidReason())'
new_bcp = '\t\tif !ctx.Config().AllowMissingDependencies() {\n\t\t\tctx.ModuleErrorf("dependency %s does not provide a dex jar: %s", module, dexJar.InvalidReason())\n\t\t}'
if old_bcp in bcp_txt:
    bcp_go.write_text(bcp_txt.replace(old_bcp, new_bcp, 1), encoding="utf-8")
# Skip frozen AIDL import drift checks on unrelated audio/soundtrigger
# interfaces when imported types are absent under ALLOW_MISSING_DEPENDENCIES=true.
aidl_go = rom / "system/tools/aidl/build/aidl_api.go"
aidl_txt = aidl_go.read_text(encoding="utf-8")
old_aidl = '\t\tif !reflect.DeepEqual(current_imports, last_frozen_imports) {\n\t\t\tif m.isFrozen() {'
new_aidl = '\t\tif !reflect.DeepEqual(current_imports, last_frozen_imports) {\n\t\t\tif m.isFrozen() && !ctx.Config().AllowMissingDependencies() {'
if old_aidl in aidl_txt:
    aidl_go.write_text(aidl_txt.replace(old_aidl, new_aidl, 1), encoding="utf-8")
# Exclude unused mainline APEX blueprints (e.g. external/conscrypt/apex)
# whose defaults live in absent packages/modules/common, and guard
# checkUpdatable in apex.go under ALLOW_MISSING_DEPENDENCIES=true
# (our target drm_hwcomposer vendor APEX has updatable: false).
conscrypt_apex_dir = rom / "external/conscrypt/apex"
if conscrypt_apex_dir.is_dir():
    for f in sorted(conscrypt_apex_dir.rglob("*.bp")):
        f.unlink()
apex_go = rom / "build/soong/apex/apex.go"
apex_txt = apex_go.read_text(encoding="utf-8")
old_apex = 'func (a *apexBundle) checkUpdatable(ctx android.ModuleContext) {\n\tif a.Updatable() {'
new_apex = 'func (a *apexBundle) checkUpdatable(ctx android.ModuleContext) {\n\tif a.Updatable() && !ctx.Config().AllowMissingDependencies() {'
if old_apex in apex_txt:
    apex_go.write_text(apex_txt.replace(old_apex, new_apex, 1), encoding="utf-8")
PYEOF
fi
# Every normal build invocation reuses this tree and its existing out/.
# The selected release is sourced from PixelOS, never guessed or overridden.
export ALLOW_MISSING_DEPENDENCIES=true
export WITH_DEXPREOPT=false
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
