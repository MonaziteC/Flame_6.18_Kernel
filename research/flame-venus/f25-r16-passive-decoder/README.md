# R16 passive decoder registration continuity — source-only

Apply the single patch to the exact R15 passive public Codec2 source
checkpoint. This is a decoder-only, vendor-only qualification candidate.
Do not use the source default as a production or automatic-boot gate.

* Keep the R15 HIDL 1.0 flame_venus instance and the exact historical
  constrained-baseline Level 3 AVC 320x192 8fps profile. It was actually
  measured in a prior kernel generation; it is not current R16 proof.
* The public default lock remains disabled. A private generated lock
  keeps historical receipts separate from current candidate kernel,
  notes, gate/core/decoder and signed firmware identity. Actual native
  before/after releases and private C2 before/after releases are checked
  against the prior release, and the new image banner, actual ELF notes
  and module audit against the new candidate. No private evidence, device
  logs, hardware identities, generated lock, or binaries belong here.
* The real device remains inaccessible until the independent reviewed
  host stages hardware once under current boot/Android epoch/live SSC/
  PM checks and kernel exclusion interlock. The same service PID/start
  token, explicit enable/ready protocol, deadline, live V4L2 narrow
  query and terminal failure logic remain unchanged. A separate startup
  log explicitly reports historical metadata and current runtime not
  qualified. Actual ordinary Android app pixel/PTS/EOS/firmware END is
  still required for new-runtime qualification; optional if the device
  test prioritizes native encoder or other work.
* The stock QTI services, rank, vendor registry/policy, framework and
  narrow existing RC/XML/VINTF remain unchanged. Preserve seccomp policy
  and the real vendor HIDL library ABI. No encoder may be advertised
  before separate native and ordinary app physical proof.

Build using the existing R15 exact compiler/source/libs/archives inputs
and the updated make_evidence_lock.py. The generated private manifest
has scope passive-awake-public-avc-historical-only, current_runtime_tested
false, prior_evidence_release and kernel_release fields. It contains the
previous native/private C2 evidence inputs plus actual native_before_kernel,
native_after_kernel, kernel_image, vmlinux, kernel_notes_receipt, and
kernel_module_audit input files. Each input is pinned by SHA256, using
the same path/hash structure as the R15 generator. Never publish that
manifest or generated private lock. The prior C2 receipt contains the
pinned per-run kernel captures and is verified, not inferred from the
archive filename. The builder only compiles the actual 24 service TUs;
the historical future auto guard and observer are not installed or linked.

Offline verification: the prior exact synthetic 24-AU parser plus malformed
inputs and 1,000 terminal-state races, actual PID/starttime token test, and
new disabled-default vs historical-only lock host test. The actual target
AArch64 service must be linked using audited real target libraries.
None of these offline checks is hardware or Android runtime qualification.
