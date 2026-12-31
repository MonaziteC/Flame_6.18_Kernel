# Flame SM8150 rear-camera physical CSI/VFE frame-sync trial (source only)

This is a real stock-hardware frame-sync experiment, **disabled by default**:
`qcom_camss.flame_csid_frame_sync=1` is a built-in Linux boot-only bool
parameter, mode 0400. Never write it at runtime, unbind/reload, or silently
change the locked boot image/loader. A matched checked AGC libcamera core is
required before enabling: the old library automatically detects a supported
FRAME_SYNC event but incorrectly uses request sequence for delayed controls.
A normal/default-N boot can still prove real processed Camera2 preview.

Exact base is R9 CAMSS overlay 4361beb4dc06fb123f5b961fd7fa930c87f3c419e495147af7fbe2d414101d84 (already integrated in R11).
Actual rear route from prior optical RAW10 qualification:
IMX363 -> CSIPHY3 -> CSID0 RDI0 -> VFE0 RDI0 -> video0. Strict actual model,
compatible, CAMSS8150/full CSID0, one VC, no test generator, actual sensor and
enabled media route. Corals' 6.17 reference uses libcamera SoftISP but that
does not prove Android HAL or RAW metadata.

Stock original kernel source pinned aosp-mirror/kernel_msm commit
6ef255005ceaae118d35fba8585de7ba1d4d5efb:
drivers/media/platform/msm/camera/cam_isp/isp_hw_mgr/isp_hw/ife_csid_hw/
cam_ife_csid_core.h blob d7ca4ed4cce2f05e99cc52779286c972bf3df45e explicitly
defines CSID_PATH_INFO_INPUT_SOF BIT(12); cam_ife_csid_core.c
blob 5fa8a1b1c2d15571946af73687e5b495e87b8e32 enables this exact bit in
the real RDI mask and counts actual IRQs. Existing R9 QTimer timestamp
read-only implementation is based on stock CSID175 full current/previous
SOF/EOF register pairs at RDI CFG0+0x90.

Only this opted physical stream enables documented INPUT_SOF IRQ. Drain
pending IRQ before masking/arming, clear only bit12, preserve unrelated mask
bits, exact readback, stop/drain before power shutdown, existing spin lock
protects MMIO/ledger. At real input-SOF read stable current/previous latch,
reject discontinuity, duplicate, overflow, unknown and stale entries. Real
V4L2_EVENT_FRAME_SYNC contains actual ledger sequence (not a timer/fabricated
frame). VFE WM_DONE correlates exact current/previous QTimer SOF candidate to
the actual existing VFE buffer sequence; any mismatch/gap latches fault and
returns buffer ERROR. Initial warm-up frame loss is deliberately not guessed.
The existing VB2 EOF timestamp and VFE sequence writes are unchanged. This
is not the optical start of exposure of the first row, not sensor integration
timing/ISO/lens calibration, and never enables RAW metadata/capability.

`fixture.c` extracts the actual header ledger: 2000 exact sequences and
duplicate/gap/invalid/tick mismatch/sequence mismatch/ring overwrite/overflow
negatives passed ASan/UBSan (LSan unsupported under ptrace). Actual target
three ARM64 objects compile using complete staged CAMSS headers and actual
R11 ACK .cmd inputs, not mocks. All CAMSS object consumers must be rebuilt
for integrated kernel because structs change. `build-target.py` writes only
a new isolated output directory from exact frozen R9 overlay; supply
FLAME_ACK_WORKSPACE, FLAME_ACK_OUT, FLAME_CAMERA_OUT, FLAME_CAMSS_BASE and
the same pinned compiler PATH as original kernel. No full kernel/device
build here.

Runtime proof after stable sensors/native/Codec2: exact matched kernel/core
and mode Y with root-verified fresh isolated camss_flame/rdi_timing trace,
one real user-consented Camera2 YUV test, at least eight actual distinct
frame/result pairs over 500ms with texture+scene change and actual cleanup.
For the trace revision, require explicit framesync=1 + exact route, ordered
contiguous real seq/SOF/EOF, no fault/truncation; framesync 0 means not attempted,
2 means fault. Old trace-only latch pairing alone does not establish ledger
match. Default N reports processed proof only. No automatic activation or
retry, no RAW claim, no encoder creation, no protected media/firmware changes.
Independent trace revision SHA046dc821292f077aeeb91dc0ddde72c180814b7d1bed131bf50e8752d6e37342 actual target SHA csidf5a51608c401eb381722b84735bbe0f68378f216fced68579d404ae7ca348f30, gen294f1ebadef915703b1dff4c5eec9676e58bb8e0aa0f927a55868a03dabf5ec7f, VFE0630279df4b9b262918b82b32421bd0eecba7bf6b4ad513d57e1675c3eb34b89. This patch is an alternative based on the identical R9 source (not an additional patch on 645a). The currently locked build uses original; never overwrite locked source path.
