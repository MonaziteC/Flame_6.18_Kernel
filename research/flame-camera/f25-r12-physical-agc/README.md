# Flame libcamera checked physical-frame AGC association (source only)

Old version is official libcamera v0.5.2, upstream immutable tag commit
aa0a91c48ddb38c302390d5c4899cb9e093ddd24
(https://github.com/libcamera-org/libcamera/commit/aa0a91c48ddb38c302390d5c4899cb9e093ddd24);
original codeload tar SHA256
cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1.
Use exact existing Flame 0001..0007 and R9 raw-core/raw-sensor-properties
source chain. Actual Meson generated version.cpp identifies v0.5.2. This is
not a newer upstream version or a new signed IPA. Actual previous R9/R12
libcamera.so SHA 78a3875103361d03bf6ae0d3d89846a609d350c7d658703f17b2148ce14392b0
was first reproduced byte-identically from original complete object closure.
Only three changed ARM64 TUs compiled and replaced in the same link command.
No system image, metadata advertisement, firmware, signed IPA or HAL changes.

Current SimplePipeline uses SoftISP IPA request sequence for stats key,
while DelayedControls requires the physical V4L2 frame sequence. With
no supported FRAME_SYNC event old path writes controls directly; prior
source already warns direct writes may target wrong frame and affect AGC.
The checked candidate is active only when actual exact rear imx363/CSID0
frame-sync event is supported (kernel default false), and maps each actual
successfully captured buffer's physical V4L2 sequence to its own request
key. It bounds the 16-entry scheduled control ring, rejects missing/gapped/
reordered start events, unsupported priority writes, partial ioctl failures,
clamped values, invalid controls and evicted entries; sticky failure until
stream restart. Valid control values are **scheduled estimates** under the
existing IMX363 proposed 2-frame control delays, not proof of actual optical
latching or applied exposure/gain. Missing association goes to the actual
unchanged existing Flame IPA missing-controls branch (AE/AWB Searching,
no new control write, no invented exposure/gain metadata). Generic
no-emitter path unchanged. Empty nonblocking V4L2 DQEVENT ENOENT/EAGAIN
normal drains no longer disable future events.

Patch SHA 1291e3190769a070637544af0cd845b2d178ff0ce9cda2cbce528f7ffe206b2e.
Actual target objects (existing API35 NDK r28c flags, no mock):
* delayed_controls.cpp.o 2951092d680d5d400c0be39510ae58bee4c4a547479d0e1b8aa229d9b17d26ef
* simple.cpp.o 8773a30f1614905cf7b89687ceed0204218cea86869a23686adecbc8e97e2bc1
* v4l2_device.cpp.o 6e5df8f6fb115e15b2bf8a7e8ffc54e287efc12e06ae71090177e0ec5a323eaa

`fixture.py` extracts actual checked methods and original push and
runs host-only ASan/UBSan with mock V4L2 ioctl boundary: partial/clamped
failures, gaps, ring expiry/overflow, missing values, 212400 exhaustive
history cases. No optical sensor or target behavior demonstrated.
`build-target.py` reuses exact prior Meson compile_commands.json with
candidate header paths; `link-target.py` reproduces original binary first,
then re-links only three pinned objects, existing Meson RPATH cleanup and
NDK strip. No existing build tree writes; supply environment variables
described in scripts. Complete actual candidate link SHA
aa68808681fd3faea2f22423925bf0647bb219c323a45a076a0411c4b1792f58,
1398560 bytes (old 1388312). Same five ordered NEEDED, no RPATH, RELRO/
NOW/NX, Android35 AArch64. `audit-abi.py` validated existing 2702 dynamic
names/types/bindings/visibility/object sizes retained, 18 new internal
symbols, exact unchanged import set; original actual diagnostic HAL
94 and signed IPA36 core imports retained. Actual old dependency imports:
libcamera-base68/libcrypto10/libc++_shared116 unchanged. Both cores
contain same original public DER exactly once; openssl validates actual
unchanged original signed IPA. No private IPA key touched. Existing actual
R12 vendor old core/HAL/IPA/sign/base/crypto/cxx all matched pinned originals.

Only optional matched kernel physical sync trial may activate new checked
path; boot-only parameter defaults false. Never enable it with old core,
write at runtime, reload driver, disable a hardware codec, or change RAW
capability. Real Camera2 processed proof can establish actual frames
without GCam, and actual CSI/VFE sequence proof is independent of optical
SOE and unit calibration. GCam first hardware encoder filter still needs
real tested AVC/HEVC encoder capabilities and true RAW path; native AVC
decode cannot solve that predicate. No physical frame or camera pass claimed
from compilation or host tests.
