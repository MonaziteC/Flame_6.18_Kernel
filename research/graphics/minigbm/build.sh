#!/usr/bin/env bash
# Lightweight NDK build of libminigbm_gralloc.so (arm64, DRV_MSM + Flame scanout patches)
# bundled with official AOSP Android 17 (17174557) prebuilt drm_hwcomposer APEX,
# allocator-service.minigbm, and mapper.minigbm.so. Zero Soong required.
set -euo pipefail
trap 'echo "failed at line $LINENO"' ERR

REPO_ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
WORK="${1:?Supply work directory}"
mkdir -p "$WORK"
cd "$WORK"

AOSP_BID="17174557"
AOSP_TARGET="aosp_cf_arm64_only_phone-userdebug"
AOSP_BASE="https://ci.android.com/builds/submitted/${AOSP_BID}/${AOSP_TARGET}/latest/raw"

echo "=== 1. Extract official AOSP Android 17 (${AOSP_BID}) graphics prebuilts via HTTP Range ==="
python3 - "$WORK/aosp_prebuilt" "$AOSP_BASE" "$AOSP_BID" << 'PYEOF'
import urllib.request, struct, zlib, zipfile, subprocess, sys
from pathlib import Path

out_dir = Path(sys.argv[1])
base = sys.argv[2]
bid = sys.argv[3]
out_dir.mkdir(parents=True, exist_ok=True)

tf_url = f"{base}/aosp_cf_arm64_only_phone-target_files-{bid}.zip"
req = urllib.request.Request(tf_url, headers={"Range": "bytes=0-15"})
with urllib.request.urlopen(req, timeout=30) as r:
    final_url = r.geturl()
    total_size = int(r.headers.get("Content-Range", "").split("/")[-1])

def fetch_range(start, end):
    req = urllib.request.Request(final_url, headers={"Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

tail_len = min(65557, total_size)
tail = fetch_range(total_size - tail_len, total_size - 1)
eocd_pos = tail.rfind(b"PK\x05\x06")
_, _, _, _, cd_size, cd_offset, _ = struct.unpack_from("<HHHHIIH", tail, eocd_pos + 4)
if cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
    z64_loc = tail.rfind(b"PK\x06\x07", 0, eocd_pos)
    z64_off = struct.unpack_from("<Q", tail, z64_loc + 8)[0]
    z64 = fetch_range(z64_off, z64_off + 55)
    cd_size, cd_offset = struct.unpack_from("<QQ", z64, 40)

cd = fetch_range(cd_offset, cd_offset + cd_size - 1)
wanted = {
    "VENDOR/apex/com.android.hardware.graphics.composer.drm_hwcomposer.apex",
    "VENDOR/apex/com.google.cf.gralloc.apex",
    "VENDOR/lib64/hw/mapper.minigbm.so",
    "VENDOR/lib64/libdrm.so",
    "VENDOR/lib64/libgralloctypes.so",
    "VENDOR/lib64/android.hardware.graphics.allocator-V2-ndk.so",
    "VENDOR/etc/vintf/manifest/mapper.minigbm.xml",
    "SYSTEM/lib64/libsync.so",
}

pos = 0
found = {}
while pos < len(cd):
    if cd[pos:pos+4] != b"PK\x01\x02":
        break
    comp_method, _, _, _, comp_size, uncomp_size, name_len, extra_len, comment_len, _, _, _, local_off = struct.unpack_from("<HHHIIIHHHHHII", cd, pos + 10)
    name = cd[pos+46:pos+46+name_len].decode("utf-8", errors="replace")
    extra = cd[pos+46+name_len:pos+46+name_len+extra_len]
    if comp_size == 0xFFFFFFFF or uncomp_size == 0xFFFFFFFF or local_off == 0xFFFFFFFF:
        ep = 0
        while ep + 4 <= len(extra):
            hdr_id, hdr_sz = struct.unpack_from("<HH", extra, ep)
            if hdr_id == 0x0001:
                vals = extra[ep+4:ep+4+hdr_sz]
                vp = 0
                if uncomp_size == 0xFFFFFFFF:
                    uncomp_size = struct.unpack_from("<Q", vals, vp)[0]; vp += 8
                if comp_size == 0xFFFFFFFF:
                    comp_size = struct.unpack_from("<Q", vals, vp)[0]; vp += 8
                if local_off == 0xFFFFFFFF:
                    local_off = struct.unpack_from("<Q", vals, vp)[0]; vp += 8
            ep += 4 + hdr_sz
    if name in wanted:
        found[name] = (comp_method, comp_size, local_off)
    pos += 46 + name_len + extra_len + comment_len

assert len(found) == len(wanted), f"Missing files: {wanted - set(found)}"
for name, (comp_method, comp_size, local_off) in sorted(found.items()):
    lh = fetch_range(local_off, local_off + 29)
    ln_len, le_len = struct.unpack_from("<HH", lh, 26)
    data_start = local_off + 30 + ln_len + le_len
    raw = fetch_range(data_start, data_start + comp_size - 1)
    data = zlib.decompress(raw, -15) if comp_method == 8 else raw
    dest = out_dir / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    print(f"Extracted {name} ({len(data)} B)")

# Unpack com.google.cf.gralloc.apex payload to obtain standalone allocator-service.minigbm + AOSP link libs
gralloc_apex = out_dir / "VENDOR/apex/com.google.cf.gralloc.apex"
unpack_dir = out_dir / "gralloc_apex_unpacked"
unpack_dir.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(gralloc_apex) as zf:
    zf.extract("apex_payload.img", unpack_dir)
payload = unpack_dir / "apex_payload.img"

extract_map = {
    "/bin/hw/android.hardware.graphics.allocator-service.minigbm": unpack_dir / "bin/hw/android.hardware.graphics.allocator-service.minigbm",
    "/etc/vintf/allocator.minigbm.xml": unpack_dir / "etc/vintf/allocator.minigbm.xml",
    "/lib64/android.hardware.graphics.allocator-V3-ndk.so": unpack_dir / "lib64/android.hardware.graphics.allocator-V3-ndk.so",
    "/lib64/libminigbm_gralloc4_utils.so": unpack_dir / "lib64/libminigbm_gralloc4_utils.so",
    "/lib64/libcutils.so": unpack_dir / "lib64/libcutils.so",
    "/lib64/libdmabufheap.so": unpack_dir / "lib64/libdmabufheap.so",
    "/lib64/libdrm.so": unpack_dir / "lib64/libdrm.so",
    "/lib64/libgralloctypes.so": unpack_dir / "lib64/libgralloctypes.so",
    "/lib64/libc++.so": unpack_dir / "lib64/libc++.so",
    "/lib64/libbase.so": unpack_dir / "lib64/libbase.so",
    "/lib64/libutils.so": unpack_dir / "lib64/libutils.so",
}
for src_p, dst_p in extract_map.items():
    dst_p.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(["debugfs", "-R", f"dump {src_p} {dst_p}", str(payload)], stderr=subprocess.DEVNULL)
    assert dst_p.stat().st_size > 0, f"Empty dump for {src_p}"
print("Unpacked standalone allocator-service.minigbm and AOSP link libraries successfully.")
PYEOF

echo "=== 2. Clone pinned Android 17 minigbm & header repos (shallow, no Soong) ==="
mkdir -p src
clone_aosp() {
    local repo_path="$1" dir="$2"
    git -c http.version=HTTP/1.1 clone -q --depth=1 -b android-17.0.0_r1 "https://android.googlesource.com/platform/${repo_path}" "src/${dir}"
}
clone_aosp external/minigbm minigbm
clone_aosp external/libdrm libdrm
clone_aosp system/core system_core
clone_aosp system/logging system_logging
clone_aosp system/libbase system_libbase
clone_aosp system/memory/libdmabufheap libdmabufheap
clone_aosp hardware/libhardware libhardware
clone_aosp hardware/interfaces hardware_interfaces
clone_aosp frameworks/native frameworks_native

test "$(git -C src/minigbm rev-parse HEAD)" = ce79bbee67b3e2ea7abb110e1415e9ceceaa6471
git -C src/minigbm apply --check "$REPO_ROOT/research/flame-integration/flame-scanout.patch" "$REPO_ROOT/research/graphics/android17-split/0002-minigbm-msm-strict-linear.patch"
git -C src/minigbm apply "$REPO_ROOT/research/flame-integration/flame-scanout.patch" "$REPO_ROOT/research/graphics/android17-split/0002-minigbm-msm-strict-linear.patch"
echo "Applied Flame MSM scanout and strict-linear patches cleanly."

echo "=== 3. Generate Android 17 graphics.common AIDL NDK headers ==="
NDK=$(find "$ANDROID_HOME/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)
NDK_BIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
AIDL=$(find "$ANDROID_HOME/build-tools" -name aidl -type f | sort -V | tail -1)
echo "Using NDK=$NDK AIDL=$AIDL"

AIDL_SRC="src/hardware_interfaces/graphics/common/aidl"
GEN_INC="$WORK/gen_inc"
GEN_OUT="$WORK/gen_out"
mkdir -p "$GEN_INC" "$GEN_OUT"
for f in BlendMode.aidl Cta861_3.aidl Dataspace.aidl ExtendableType.aidl Smpte2086.aidl XyColor.aidl; do
    "$AIDL" --lang=ndk --structured --stability=vintf --min_sdk_version=35 -I "$AIDL_SRC" -h "$GEN_INC" -o "$GEN_OUT" "$AIDL_SRC/android/hardware/graphics/common/$f"
done

echo "=== 4. Prepare AOSP-compatible libc++ (__1 ABI namespace) headers ==="
CXX_INC="$WORK/aosp_cxx_inc"
rm -rf "$CXX_INC"
cp -a "$NDK/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/include/c++/v1" "$CXX_INC"
python3 - "$CXX_INC" << 'PYEOF'
from pathlib import Path
import sys
root = Path(sys.argv[1])
for name in ("__config", "__config_site"):
    p = root / name
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="replace")
        p.write_text(txt.replace("__ndk1", "__1"), encoding="utf-8")
PYEOF

echo "=== 5. Compile libminigbm_gralloc.so (arm64, DRV_MSM) ==="
CC="$NDK_BIN/aarch64-linux-android35-clang"
CXX="$NDK_BIN/aarch64-linux-android35-clang++"
if [[ ! -x "$CC" ]]; then
    CC="$NDK_BIN/aarch64-linux-android34-clang"
    CXX="$NDK_BIN/aarch64-linux-android34-clang++"
fi

AOSP_LIBS="$WORK/aosp_prebuilt/gralloc_apex_unpacked/lib64"
OBJ_DIR="$WORK/obj"
mkdir -p "$OBJ_DIR"

COMMON_INC=(
    -I"$WORK/src/minigbm"
    -I"$WORK/src/minigbm/cros_gralloc"
    -I"$WORK/src/libdrm"
    -I"$WORK/src/libdrm/include/drm"
    -I"$WORK/src/libdrm/android"
    -I"$WORK/src/system_core/libcutils/include"
    -I"$WORK/src/system_core/libsystem/include"
    -I"$WORK/src/system_core/include"
    -I"$WORK/src/system_core/libsync/include"
    -I"$WORK/src/system_logging/liblog/include"
    -I"$WORK/src/system_libbase/include"
    -I"$WORK/src/libdmabufheap/include"
    -I"$WORK/src/libhardware/include"
    -I"$WORK/src/frameworks_native/libs/nativebase/include"
    -I"$WORK/src/frameworks_native/libs/nativewindow/include"
    -I"$WORK/src/frameworks_native/libs/arect/include"
    -I"$WORK/src/frameworks_native/libs/binder/ndk/include_cpp"
    -I"$WORK/src/frameworks_native/libs/binder/ndk/include_ndk"
    -I"$WORK/src/frameworks_native/libs/binder/ndk/include_platform"
    -I"$GEN_INC"
)

COMMON_DEFINES=(
    -D_FILE_OFFSET_BITS=64
    -D_GNU_SOURCE=1
    -DDRV_MSM
    -DHAS_DMABUF_SYSTEM_HEAP
    -DQCOM_DISABLE_COMPRESSED_NV12
    -DANDROID_API_LEVEL=37
)

C_SRCS=(
    amdgpu.c backend_mock.c dma_heap.c drv.c drv_array_helpers.c drv_helpers.c
    dumb_driver.c i915.c mediatek.c msm.c rockchip.c vc4.c
    virtgpu.c virtgpu_cross_domain.c virtgpu_virgl.c xe.c
)
CXX_SRCS=(
    cros_gralloc/cros_gralloc_buffer.cc
    cros_gralloc/cros_gralloc_driver.cc
    cros_gralloc/cros_gralloc_helpers.cc
)

OBJS=()
for s in "${C_SRCS[@]}"; do
    o="$OBJ_DIR/$(basename "$s" .c).o"
    "$CC" -fPIC -O2 -Wall -Wno-unused-parameter "${COMMON_DEFINES[@]}" "${COMMON_INC[@]}" -c "src/minigbm/$s" -o "$o"
    OBJS+=("$o")
done

for s in "${CXX_SRCS[@]}"; do
    o="$OBJ_DIR/$(basename "$s" .cc).o"
    "$CXX" -fPIC -O2 -std=c++20 -nostdinc++ -isystem "$CXX_INC" -Wall -Wno-unused-parameter \
        "${COMMON_DEFINES[@]}" "${COMMON_INC[@]}" -c "src/minigbm/$s" -o "$o"
    OBJS+=("$o")
done

# Compile generated AIDL NDK parcelable sources if any were emitted
for s in $(find "$GEN_OUT" -name '*.cpp' -type f | sort); do
    o="$OBJ_DIR/aidl_$(basename "$s" .cpp).o"
    "$CXX" -fPIC -O2 -std=c++20 -nostdinc++ -isystem "$CXX_INC" "${COMMON_INC[@]}" -c "$s" -o "$o"
    OBJS+=("$o")
done

OUT_SO="$WORK/libminigbm_gralloc.so"
"$CXX" -shared -nostdlib++ -Wl,-soname,libminigbm_gralloc.so -Wl,--no-undefined \
    "${OBJS[@]}" \
    -L"$AOSP_LIBS" \
    -Wl,--allow-shlib-undefined \
    "$AOSP_LIBS/libcutils.so" \
    "$AOSP_LIBS/libdmabufheap.so" \
    "$AOSP_LIBS/libdrm.so" \
    "$AOSP_LIBS/libgralloctypes.so" \
    "$AOSP_LIBS/libbase.so" \
    "$AOSP_LIBS/libc++.so" \
    "$WORK/aosp_prebuilt/SYSTEM/lib64/libsync.so" \
    -lbinder_ndk -llog -lnativewindow -lm -ldl \
    -o "$OUT_SO"

echo "=== 6. Verify DRV_MSM presence and 100% ABI symbol closure ==="
python3 - "$OUT_SO" "$WORK/aosp_prebuilt/gralloc_apex_unpacked/lib64/libminigbm_gralloc4_utils.so" "$WORK/aosp_prebuilt/VENDOR/lib64/hw/mapper.minigbm.so" "$WORK/aosp_prebuilt/gralloc_apex_unpacked/bin/hw/android.hardware.graphics.allocator-service.minigbm" << 'PYEOF'
import subprocess, sys

so_strings = subprocess.check_output(["strings", sys.argv[1]], text=True)
msm_hits = [l for l in so_strings.splitlines() if "backend_msm" in l or "msm_bo_create" in l]
print("MSM symbols/strings:", msm_hits[:10])
assert any("backend_msm" in l for l in msm_hits), "backend_msm not found in libminigbm_gralloc.so"

def dyn_defined(path):
    out = subprocess.check_output(["nm", "-D", "--defined-only", path], text=True)
    return {line.split()[-1] for line in out.splitlines() if len(line.split()) >= 3}

def dyn_undef_minigbm(path):
    out = subprocess.check_output(["nm", "-D", "-u", path], text=True)
    return {line.split()[-1] for line in out.splitlines() if line.strip() and any(k in line for k in ("cros_gralloc", "drv_", "gbm"))}

provided = dyn_defined(sys.argv[1]) | dyn_defined(sys.argv[2])
for client in sys.argv[3:]:
    needed = dyn_undef_minigbm(client)
    missing = sorted(needed - provided)
    print(f"ABI check {client}: needed={len(needed)} missing={len(missing)}")
    if missing:
        for m in missing:
            print("  MISSING:", m)
        sys.exit(1)
print("ALL_MINIGBM_ABI_SYMBOLS_MATCH=OK")
PYEOF

echo "=== 7. Stage complete Flame graphics HAL bundle ==="
STAGE="$WORK/staged/vendor"
mkdir -p "$STAGE/apex" "$STAGE/bin/hw" "$STAGE/etc/init" "$STAGE/etc/vintf/manifest" "$STAGE/lib64/hw"

cp "$WORK/aosp_prebuilt/VENDOR/apex/com.android.hardware.graphics.composer.drm_hwcomposer.apex" "$STAGE/apex/"
cp "$WORK/aosp_prebuilt/gralloc_apex_unpacked/bin/hw/android.hardware.graphics.allocator-service.minigbm" "$STAGE/bin/hw/"
chmod 0755 "$STAGE/bin/hw/android.hardware.graphics.allocator-service.minigbm"
cp "$WORK/aosp_prebuilt/gralloc_apex_unpacked/etc/vintf/allocator.minigbm.xml" "$STAGE/etc/vintf/manifest/"
cp "$WORK/aosp_prebuilt/VENDOR/etc/vintf/manifest/mapper.minigbm.xml" "$STAGE/etc/vintf/manifest/"
cp "$WORK/aosp_prebuilt/VENDOR/lib64/hw/mapper.minigbm.so" "$STAGE/lib64/hw/"
cp "$OUT_SO" "$STAGE/lib64/libminigbm_gralloc.so"
cp "$WORK/aosp_prebuilt/gralloc_apex_unpacked/lib64/libminigbm_gralloc4_utils.so" "$STAGE/lib64/"
cp "$WORK/aosp_prebuilt/gralloc_apex_unpacked/lib64/android.hardware.graphics.allocator-V3-ndk.so" "$STAGE/lib64/"
cp "$WORK/aosp_prebuilt/VENDOR/lib64/android.hardware.graphics.allocator-V2-ndk.so" "$STAGE/lib64/"
cp "$WORK/aosp_prebuilt/VENDOR/lib64/libdrm.so" "$STAGE/lib64/"

cat > "$STAGE/etc/init/allocator.minigbm.rc" << 'RC'
service vendor.graphics.allocator /vendor/bin/hw/android.hardware.graphics.allocator-service.minigbm
    class hal animation
    user system
    group graphics drmrpc
    capabilities SYS_NICE
    onrestart restart surfaceflinger
    task_profiles ServiceCapacityLow
RC

(
    cd "$WORK/staged"
    find vendor -type f | LC_ALL=C sort > file-list.txt
    find vendor -type f | LC_ALL=C sort | xargs sha256sum > SHA256SUMS
    cat SHA256SUMS
)
