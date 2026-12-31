# Flame R7: exact R5 libdrm app-only fallback

This patch **does not rebuild or replace the original libdrm implementation with
another toolchain's library**. It changes four AArch64 call instructions and
268 bytes of previously verified zero padding in the original executable LOAD,
plus that segment's two length fields and a new build ID. File length remains
133,736 bytes; exactly 250 bytes differ from the original.

R6 actual device log confirmed that Google Camera's regular-app process could
open the existing /sys/class/drm index after EACCES on /dev/dri. Both existing
libdrm public enumeration paths must honor that mechanism. The R7 local patch
keeps every pre-existing DRM probe, open/ioctl permission, platform
identification, symbol and relocation unchanged. No SELinux permission or label,
node, metadata, property, Android system component, kernel or audio changes.

Scope: only EACCES/EPERM and regular Android application appId 10000..19999
(uid % 100000), including the observed Google Camera UID 10187. Non-app,
root/system/HAL, SDK sandbox and isolated ranges do not try a second index.
A normal successful original opendir follows original process_device with the
same arguments. After a fallback, only numeric card/renderD names are forwarded
into original process_device, whose actual stat, character-device, DRM
membership and bus/uevent checks are preserved. No nonexistent node or fake
result is accepted. If the second index fails, its errno is returned.

The four call sites are inside original public functions that both save and
restore x28 and otherwise never use it. The new hidden open helper uses x28
as its private per-call marker; the process helper reads it and tail branches
to the original function, which also saves/restores x28. Every return path
still reaches the exact original caller epilogue. No public convention is
changed. The patch introduces no external symbols or relocations. The normal
path has a small additional call/return and flag test but its device operations
and results are unchanged.

## Rebuild

Use the exact original R5 `/vendor/lib64/libdrm.so`, SHA256
`ec7c62f2d631e20e31075468a1a80e2206feba2fe281b14ccf2195dd6c8a6290`.
Do not obtain or copy another binary under the same name. This source package
does **not** contain the base binary. Pin Android NDK r28c 28.2.13676358; the
tiny AArch64 assembler stub uses fixed original offsets, link-time PC relative
branches and no libc or external object at build time. The builder refuses an
unrecognized original digest, instruction, program header, or padding.

    ANDROID_NDK_ROOT=/absolute/path/to/android-ndk-r28c \
        bash build.sh /absolute/path/to/original-R5/libdrm.so
    python3 -m pip install -r requirements.txt
    python3 emulate.py /absolute/path/to/original-R5/libdrm.so out/libdrm.so
    python3 static-audit.py /absolute/path/to/original-R5/libdrm.so out/libdrm.so
    python3 abi-audit.py /absolute/path/to/original-R5/libdrm.so out/libdrm.so \
        out/fallback.bin R5/lib64/egl/libEGL_mesa.so R5/lib64/libgallium_dri.so

The output SHA256 is
`cd5d62d01d540ee51181ca6ba951b2b1796ff26bde07478ce43a615494c1e1f8`.
The patched ELF must retain the original file mode/uid/gid and
`u:object_r:same_process_hal_file:s0`. No installer is part of this source
package.

## Verification and limitations

Two clean builds compare byte for byte. ELF identity check verifies the header,
all section records, all program records except one fixed RX extent, 4K/16K
page boundaries, the 212 symbol exports and all imports/versions, dynamic
dependencies/flags, APS2/RELR/PLT relocations, PAD and original unwind records.
New deterministic build ID identifies the modified original ELF. The original
has no BTI/PAC GNU property and this does not add one. New hidden helper is
leaf-like in scope but calls PLT functions; it supplies a normal frame-pointer
chain, not an additional DWARF FDE, so a fault inside helper could truncate
unwinding on some unwinders. No additional code runs in other libdrm APIs.

Unicorn executes actual original and patched AArch64 instructions at two ASLR
bases, with normal GCam/root/HWC traces, exact original getdevices count/list
and getdevice-by-fd paths, original process_device/merge/free logic, valid/invalid
DRM nodes, all relevant errors, app ID boundaries and public argument checks.
Every public return verifies original callee-saved register restoration
including x28 and stack pointer. Synthetic kernel/libc operations and sysfs
uevent-reader responses are fixture boundaries. This is not on-device EGL or
cold boot testing. Retain R6's demonstrated EGL result on the phone as the
functional baseline; confirm R7's repeated cold boots and actual app startup
before claiming this repair solved the intermittent boot delay.
