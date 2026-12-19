#!/usr/bin/env bash
# Build an uninstalled vendor staging tree. Requires a separate engineering product
# without QTI display HALs and with matching vendor policy and EGL drivers.
set -euo pipefail
v=evidence/stage/vendor
install -Dm755 evidence/flame-allocator "$v/bin/hw/flame-allocator"
install -Dm755 evidence/flame-composer "$v/bin/hw/flame-composer"
install -Dm644 evidence/mapper.flame-test.so "$v/lib64/hw/mapper.flame-test.so"
mkdir -p "$v/etc/init" "$v/etc/vintf/manifest"
cat > "$v/etc/init/flame-display.rc" <<'RC'
service vendor.flame-allocator /vendor/bin/hw/flame-allocator
    class hal animation
    user system
    group graphics
    interface aidl android.hardware.graphics.allocator.IAllocator/default

service vendor.flame-composer /vendor/bin/hw/flame-composer
    class hal animation
    user system
    group graphics
    interface aidl android.hardware.graphics.composer3.IComposer/default

on early-boot
    start vendor.flame-allocator
    start vendor.flame-composer
RC
cat > "$v/etc/vintf/manifest/flame-display.xml" <<'XML'
<manifest version="1.0" type="device">
    <hal format="aidl">
        <name>android.hardware.graphics.allocator</name>
        <version>3</version>
        <fqname>IAllocator/default</fqname>
    </hal>
    <hal format="aidl">
        <name>android.hardware.graphics.composer3</name>
        <version>5</version>
        <fqname>IComposer/default</fqname>
    </hal>
</manifest>
XML
cat > evidence/stage/file_contexts <<'FC'
/vendor/bin/hw/flame-allocator u:object_r:hal_graphics_allocator_default_exec:s0
/vendor/bin/hw/flame-composer u:object_r:hal_graphics_composer_default_exec:s0
/vendor/lib64/hw/mapper\.flame-test\.so u:object_r:same_process_hal_file:s0
FC
cat > evidence/stage/product.properties <<'PROP'
vendor.minigbm.debug=nocompression
ro.hardware.egl=mesa
ro.hardware.vulkan=freedreno
debug.hwui.renderer=skiagl
PROP
(cd evidence && find stage -type f -print0 | sort -z | xargs -0 sha256sum >> SHA256SUMS)
