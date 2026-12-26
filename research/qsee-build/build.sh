#!/usr/bin/env bash
set -euo pipefail
root=$PWD
k=$root/kernel/artifacts
(cd "$k" && sha256sum -c SHA256SUMS)
rev=$(cat "$k/ACK_SHA")
test "$rev" = 3dd93d5f1d922d5aa97103f2322c46b724c62e17
mkdir -p evidence
python3 research/qsee-build/ownership.py "$k" |tee evidence/ownership.json
if [[ ! -d common/.git ]]; then
git init -q common
git -C common fetch --depth=1 https://android.googlesource.com/kernel/common "$rev"
git -C common checkout --detach FETCH_HEAD
fi
test "$(git -C common rev-parse HEAD)" = "$rev"
panel_patch="$root/patches/drivers/0001-drm-panel-lg-nt37280.patch"
if ! git -C common apply --reverse --check "$panel_patch" >/dev/null 2>&1; then
    git -C common apply --check "$panel_patch"
    git -C common apply "$panel_patch"
fi
mkdir -p out tiny/dev mod
cp "$k/flame.config" out/.config
build() { make -C common ARCH=arm64 LLVM=1 O="$root/out" -j4 "$@"; }
build olddefconfig
diff -u "$k/flame.config" out/.config
build modules_prepare
cp "$k/Module.symvers" out/

grep -qx CONFIG_COMPAT=y out/.config
cd mod
module=https://raw.githubusercontent.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8850/4c03af1d6d462b9573a7a9f85b983c6bae49497a/vendor/qcom/opensource/securemsm-kernel
headers=https://raw.githubusercontent.com/OnePlusOSS/android_kernel_oneplus_sm8850/d56830f69fa7cdda22716d65c8a7c89848938cf2/include
for f in qseecom/{ice.h,qseecom.c,qseecom_32bit_impl.c} linux/misc/{qseecom_kernel,qseecom_priv,qseecomi}.h include/uapi/linux/{qseecom,qseecom_api,qseecom_32bit_impl}.h config/sec-kernel_defconfig_qseecom.h; do
  curl -fsSL --retry 3 --create-dirs "$module/$f" -o "$f"
done
for f in linux/{qseecom_kernel,qtee_shmbridge,mem-buf}.h linux/gunyah/{gh_common,gh_rm_drv}.h soc/qcom/{secure_buffer,qseecom_scm}.h uapi/linux/{mem-buf,msm_ion,msm_ion_ids}.h; do
  curl -fsSL --retry 3 --create-dirs "$headers/$f" -o "vendor/$f"
done
echo '7455127983307c4ab4a6081347634a6ea13422460a4773098dbda416a251e03c  qseecom/qseecom.c' | sha256sum -c -
find . -type f |sort|xargs sha256sum > ../evidence/sources.sha256
sed -i 's/\bdel_timer_sync(/timer_delete_sync(/g' qseecom/qseecom.c
cat > Makefile <<'EOF'
obj-m := qseecom_dlkm.o
qseecom_dlkm-y := qseecom/qseecom.o qseecom/qseecom_32bit_impl.o
ccflags-y := -I$(src)/linux -I$(src)/include/uapi -I$(src)/include/uapi/linux -I$(src)/vendor -I$(src)/vendor/uapi -include $(src)/config/sec-kernel_defconfig_qseecom.h
EOF
cd ..
unset KBUILD_MODPOST_WARN
build M="$root/mod" qseecom_dlkm.o 2>&1 |tee evidence/compile.log
cp mod/qseecom_dlkm.o mod/qseecom/*.o evidence/
llvm-readelf -h mod/qseecom_dlkm.o |grep AArch64
llvm-nm -u mod/qseecom_dlkm.o |awk '{print $NF}' |sort -u >evidence/imports
comm -23 evidence/imports <(awk '{print $2}' out/Module.symvers|sort -u) |tee evidence/missing
mkdir -p evidence/baseline
mv evidence/{imports,missing,*.o,compile.log} evidence/baseline/
cp research/flame-dmabuf/stage.[ch] mod/
patch -d mod -p1 < research/qsee-build/tzmem.patch
grep -qx CONFIG_QCOM_TZMEM_MODE_GENERIC=y out/.config
python3 research/qsee-build/coherent.py |tee evidence/coherent.log
echo 'qseecom_dlkm-y += stage.o' >>mod/Makefile
echo 'ccflags-y += -I$(src)' >>mod/Makefile
build M="$root/mod" qseecom_dlkm.o 2>&1 |tee evidence/compile.log
cp mod/qseecom_dlkm.o mod/qseecom/*.o mod/stage.o evidence/
llvm-readelf -h mod/qseecom_dlkm.o |grep AArch64
llvm-nm -u mod/qseecom_dlkm.o |awk '{print $NF}' |sort -u >evidence/imports
comm -23 evidence/imports <(awk '{print $2}' out/Module.symvers|sort -u) |tee evidence/missing
comm -23 evidence/baseline/missing evidence/missing >evidence/removed
grep -qx qtee_shmbridge_allocate_shm evidence/removed
grep -qx qtee_shmbridge_free_shm evidence/removed
grep -qx qtee_shmbridge_flush_shm_buf evidence/removed
llvm-objdump -d mod/qseecom/qseecom.o > evidence/arm64.txt
grep -Eq 'dsb[[:space:]]+st' evidence/arm64.txt
grep -Eq 'dsb[[:space:]]+ld' evidence/arm64.txt
grep -qx qcom_tzmem_alloc evidence/imports
grep -qx qcom_tzmem_free evidence/imports
mkdir -p evidence/vendor-bridge
mv evidence/{imports,missing,*.o,compile.log,arm64.txt,removed} evidence/vendor-bridge/
python3 research/qsee-build/b2-ordinary.py
build M="$root/mod" qseecom_dlkm.o 2>&1 |tee evidence/compile.log
cp mod/qseecom_dlkm.o mod/qseecom/*.o mod/stage.o evidence/
llvm-readelf -h mod/qseecom_dlkm.o |grep AArch64
llvm-nm -u mod/qseecom_dlkm.o |awk '{print $NF}' |sort -u >evidence/imports
comm -23 evidence/imports <(awk '{print $2}' out/Module.symvers|sort -u) |tee evidence/missing
comm -23 evidence/vendor-bridge/missing evidence/missing >evidence/removed
for sym in dma_buf_attach dma_buf_detach dma_buf_map_attachment_unlocked dma_buf_unmap_attachment_unlocked qcom_scm_qseecom_call; do
    grep -qx "$sym" evidence/imports
done
echo 'Compile-only ordinary memory comparison. No protected heap support or phone binding.' >evidence/README.txt
mkdir -p scm-check
cp common/drivers/firmware/qcom/{qcom_scm.c,qcom_scm-smc.c,qcom_scm.h,qcom_tzmem.h} scm-check/
cp mod/vendor/soc/qcom/qseecom_scm.h scm-check/
curl -fsSL --retry 3 "${headers%/include}/drivers/firmware/qcom/qcom_scm.c" -o scm-check/downstream.c
echo '91a45793c72dbc39c0c3eaf95ab375e6b30a49c4353d61675c80df19432c9ff8  scm-check/downstream.c' |sha256sum -c -
grep -qx '# CONFIG_QCOM_QSEECOM is not set' out/.config
python3 research/qsee-build/scm-check.py
# Compile SCM as built-in, like the pinned ACK, without changing tracked files.
echo 'obj-y := qcom_scm.o qcom_scm-smc.o' > scm-check/Makefile
mkdir common/flame_scm_check
cp scm-check/* common/flame_scm_check/
build flame_scm_check/qcom_scm.o flame_scm_check/qcom_scm-smc.o 2>&1 |tee evidence/scm-build.log
cp out/flame_scm_check/*.o scm-check/
# Require both the downstream ABI and no-retry implementation to resolve.
# This relocatable link is not a rebuilt kernel or a loadable module.
ld.lld -r scm-check/{qcom_scm,qcom_scm-smc}.o mod/qseecom_dlkm.o -o scm-check/combined.o
llvm-nm scm-check/combined.o > evidence/scm-symbols.txt
for sym in qcom_scm_qseecom_call flame_call_once __scm_smc_call; do
    grep -E " T $sym$" evidence/scm-symbols.txt
done
# Preserve the original negative control independently from the built-in test.
if build M="$root/mod" modules >evidence/modpost.log 2>&1; then
    echo "Unexpected change to stock exports"; exit 1
fi
grep -F 'ERROR: modpost: "qcom_scm_qseecom_call"' evidence/modpost.log
test "$(grep -c 'ERROR:' evidence/modpost.log)" = 1
test "$(grep -vx __this_module evidence/missing)" = qcom_scm_qseecom_call
bash research/qsee-build/phone.sh
bash research/qsee-build/virt.sh
