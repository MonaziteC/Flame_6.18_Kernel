#!/usr/bin/env bash
set -euo pipefail
D="$PWD/graphics-deps"
mkdir -p "$D"
cd "$D"
digest=45ba9983b51c896406a3d654de81d313b953b76e6391e2797073d543c5f617d5
verify() { echo "$digest  drm.tar.xz" | sha256sum -c -; }
if ! verify 2>/dev/null; then
    for host in https://dri.freedesktop.org/libdrm https://sources.buildroot.net/libdrm; do
        curl --connect-timeout 8 --max-time 40 -fsSL "$host/libdrm-2.4.131.tar.xz" -o drm.tar.xz && verify && break
    done
fi
verify
tar xf drm.tar.xz

cat >cross.ini <<'EOF'
[binaries]
c = 'aarch64-linux-gnu-gcc'
ar = 'aarch64-linux-gnu-ar'
strip = 'aarch64-linux-gnu-strip'
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
EOF
meson setup --cross-file cross.ini --prefix "$D/prefix" --libdir lib --default-library static --auto-features disabled -Dtests=false drm-out libdrm-2.4.131
meson install -C drm-out
fetch() {
    git init -q "$D/$1"
    for attempt in 1 2 3; do
        git -C "$D/$1" -c http.version=HTTP/1.1 fetch -q --depth=1 "https://android.googlesource.com/platform/$2" "$3" && break
        sleep 2
    done
    git -C "$D/$1" checkout -q --detach "$3"
}
fetch gbm external/minigbm ce79bbee67b3e2ea7abb110e1415e9ceceaa6471

# Register the existing linear dumb-buffer backend on the QEMU VGEM node only.
sed -i '/^INIT_DUMB_DRIVER(vkms)/a INIT_DUMB_DRIVER(vgem)' gbm/dumb_driver.c
sed -i '/^extern const struct backend backend_vkms;/a extern const struct backend backend_vgem;
s/\&backend_vkms,/\&backend_vgem, \&backend_vkms,/' gbm/drv.c
for src in drv drv_array_helpers drv_helpers backend_mock dma_heap dumb_driver gbm gbm_helpers minigbm_helpers virtgpu virtgpu_cross_domain virtgpu_virgl; do
  aarch64-linux-gnu-gcc -D_GNU_SOURCE -std=gnu11 -O2 -Igbm -Iprefix/include -Iprefix/include/libdrm -c "gbm/$src.c" -o "$src.o"
done
aarch64-linux-gnu-ar rcs libminigbm.a *.o
